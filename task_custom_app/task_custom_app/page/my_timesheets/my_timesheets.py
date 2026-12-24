import base64
import csv
import io
from datetime import timedelta

import frappe
from frappe.utils import flt, get_datetime, getdate, now_datetime, strip_html, today
from frappe.utils.pdf import get_pdf

from task_custom_app.integrations.timesheet_permission import (
    get_managed_projects,
    get_visible_employee_names,
    is_level_1,
)


def _get_employee(user=None):
    """Return the Employee linked to a User (current user by default)."""
    user = user or frappe.session.user
    return frappe.db.get_value(
        "Employee",
        {"user_id": user, "status": "Active"},
        "name",
    )


def _can_view_all(user=None):
    """Level 1 users and Administrator can see every timesheet."""
    return is_level_1(user)


def _status_label(docstatus):
    return {0: "Draft", 1: "Submitted", 2: "Cancelled"}.get(
        int(docstatus or 0), "Draft"
    )


def _base_filters(user, employee):
    """Restrict to the given user's timesheets (all for Level 1 / Admin)."""
    conditions = [
        "tsd.parenttype = 'Timesheet'",
        "ts.docstatus < 2",
    ]
    params = {}

    if _can_view_all(user):
        return conditions, params

    params["user"] = user

    owner_conditions = [
        "ts.owner = %(user)s",
        "ts.user = %(user)s",
    ]

    if employee:
        owner_conditions.append("ts.employee = %(employee)s")
        params["employee"] = employee

    reporting_employees = get_visible_employee_names(user)

    if reporting_employees:
        placeholders = []

        for index, report_employee in enumerate(reporting_employees):
            key = f"reporting_employee_{index}"
            params[key] = report_employee
            placeholders.append(f"%({key})s")

        owner_conditions.append(
            f"ts.employee IN ({', '.join(placeholders)})"
        )

    managed_projects = get_managed_projects(user)

    if managed_projects:
        placeholders = []

        for index, project in enumerate(managed_projects):
            key = f"managed_project_{index}"
            params[key] = project
            placeholders.append(f"%({key})s")

        projects_sql = ", ".join(placeholders)
        owner_conditions.append(f"tsd.project IN ({projects_sql})")
        owner_conditions.append(f"ts.parent_project IN ({projects_sql})")

    conditions.append("(" + " OR ".join(owner_conditions) + ")")
    return conditions, params


def _employee_filter_options(
    user, base_conditions, base_params, from_sql
):
    if _can_view_all(user):
        return frappe.get_all(
            "Employee",
            fields=["name", "employee_name"],
            order_by="employee_name asc",
            limit_page_length=0,
        )

    employee_names = set(get_visible_employee_names(user))

    timesheet_employees = frappe.db.sql(
        f"""
        SELECT DISTINCT ts.employee AS name
        {from_sql}
        WHERE {' AND '.join(base_conditions)}
          AND ts.employee IS NOT NULL
          AND ts.employee != ''
        """,
        base_params,
        as_dict=True,
    )

    employee_names.update(
        row.name for row in timesheet_employees if row.name
    )

    if not employee_names:
        return []

    return frappe.get_all(
        "Employee",
        filters={"name": ["in", list(employee_names)]},
        fields=["name", "employee_name"],
        order_by="employee_name asc",
        limit_page_length=0,
    )


def _entry_filter_conditions(
    base_conditions,
    base_params,
    from_date=None,
    to_date=None,
    project=None,
    status=None,
    employee=None,
    search=None,
):
    """Apply the toolbar filters on top of the scope conditions."""
    conditions = list(base_conditions)
    params = dict(base_params)

    if from_date:
        conditions.append(
            "DATE(COALESCE(tsd.from_time, tsd.creation)) >= %(from_date)s"
        )
        params["from_date"] = getdate(from_date)

    if to_date:
        conditions.append(
            "DATE(COALESCE(tsd.from_time, tsd.creation)) <= %(to_date)s"
        )
        params["to_date"] = getdate(to_date)

    if project:
        conditions.append("tsd.project = %(project)s")
        params["project"] = project

    if status in ("Draft", "Submitted"):
        conditions.append("ts.docstatus = %(docstatus)s")
        params["docstatus"] = 1 if status == "Submitted" else 0

    if employee:
        conditions.append("ts.employee = %(employee_filter)s")
        params["employee_filter"] = employee

    if search:
        conditions.append(
            "("
            "tsd.task LIKE %(search)s OR "
            "t.subject LIKE %(search)s OR "
            "tsd.project LIKE %(search)s OR "
            "p.project_name LIKE %(search)s OR "
            "tsd.activity_type LIKE %(search)s OR "
            "tsd.description LIKE %(search)s OR "
            "tsd.custom_progress_status LIKE %(search)s"
            ")"
        )
        params["search"] = "%" + search + "%"

    return conditions, params


@frappe.whitelist()
def get_my_timesheets(
    from_date=None,
    to_date=None,
    project=None,
    status=None,
    employee=None,
    search=None,
    limit=50,
    offset=0,
):
    """Return the current user's timesheet entries plus summary metrics."""
    user = frappe.session.user
    own_employee = _get_employee(user)

    base_conditions, base_params = _base_filters(user, own_employee)

    conditions, params = _entry_filter_conditions(
        base_conditions,
        base_params,
        from_date=from_date,
        to_date=to_date,
        project=project,
        status=status,
        employee=employee,
        search=search,
    )

    limit = max(1, min(int(limit or 50), 200))
    offset = max(0, int(offset or 0))

    from_sql = """
        FROM `tabTimesheet Detail` tsd
        INNER JOIN `tabTimesheet` ts ON ts.name = tsd.parent
        LEFT JOIN `tabTask` t ON t.name = tsd.task
        LEFT JOIN `tabProject` p ON p.name = tsd.project
    """

    rows = frappe.db.sql(
        f"""
        SELECT
            tsd.name AS entry,
            tsd.parent AS timesheet,
            tsd.task,
            COALESCE(t.subject, tsd.task) AS task_subject,
            tsd.project,
            COALESCE(p.project_name, tsd.project) AS project_name,
            tsd.activity_type,
            tsd.hours,
            tsd.from_time,
            tsd.to_time,
            tsd.completed,
            tsd.description,
            tsd.custom_progress_status AS progress_status,
            ts.docstatus,
            ts.employee,
            ts.employee_name,
            ts.owner,
            ts.creation AS timesheet_created
        {from_sql}
        WHERE {' AND '.join(conditions)}
        ORDER BY COALESCE(tsd.from_time, tsd.creation) DESC,
                 tsd.creation DESC
        LIMIT %(limit)s OFFSET %(offset)s
        """,
        {**params, "limit": limit, "offset": offset},
        as_dict=True,
    )

    totals = frappe.db.sql(
        f"""
        SELECT
            COUNT(*) AS total_count,
            COALESCE(SUM(tsd.hours), 0) AS total_hours
        {from_sql}
        WHERE {' AND '.join(conditions)}
        """,
        params,
        as_dict=True,
    )[0]

    start = getdate(today())
    week_start = start - timedelta(days=start.weekday())
    month_start = start.replace(day=1)

    summary = frappe.db.sql(
        f"""
        SELECT
            COALESCE(SUM(
                CASE
                    WHEN DATE(COALESCE(tsd.from_time, tsd.creation))
                        >= %(week_start)s
                    THEN tsd.hours ELSE 0
                END
            ), 0) AS week_hours,
            COALESCE(SUM(
                CASE
                    WHEN DATE(COALESCE(tsd.from_time, tsd.creation))
                        >= %(month_start)s
                    THEN tsd.hours ELSE 0
                END
            ), 0) AS month_hours,
            COUNT(*) AS total_entries,
            COUNT(DISTINCT NULLIF(tsd.project, '')) AS projects
        {from_sql}
        WHERE {' AND '.join(conditions)}
        """,
        {
            **params,
            "week_start": week_start,
            "month_start": month_start,
        },
        as_dict=True,
    )[0]

    projects = frappe.db.sql(
        f"""
        SELECT DISTINCT
            tsd.project AS name,
            COALESCE(p.project_name, tsd.project) AS project_name
        {from_sql}
        WHERE {' AND '.join(base_conditions)}
          AND tsd.project IS NOT NULL
          AND tsd.project != ''
        ORDER BY project_name ASC
        """,
        base_params,
        as_dict=True,
    )

    employees = _employee_filter_options(
        user, base_conditions, base_params, from_sql
    )

    for row in rows:
        row["hours"] = flt(row.get("hours"))
        row["status"] = _status_label(row.get("docstatus"))
        row["description"] = strip_html(row.get("description") or "")
        row["from_time"] = str(row.get("from_time") or "")
        row["to_time"] = str(row.get("to_time") or "")

    return {
        "entries": rows,
        "summary": {
            "week_hours": flt(summary.get("week_hours")),
            "month_hours": flt(summary.get("month_hours")),
            "total_entries": int(summary.get("total_entries") or 0),
            "projects": int(summary.get("projects") or 0),
        },
        "projects": projects,
        "employees": employees,
        "total_count": int(totals.get("total_count") or 0),
        "total_hours": flt(totals.get("total_hours")),
        "employee": own_employee,
        "user": user,
        "can_view_all": _can_view_all(user),
    }


@frappe.whitelist()
def export_timesheets(
    from_date=None,
    to_date=None,
    project=None,
    status=None,
    employee=None,
    search=None,
):
    """Return timesheet entries matching the current filters as CSV."""
    user = frappe.session.user
    own_employee = _get_employee(user)

    base_conditions, base_params = _base_filters(user, own_employee)

    conditions, params = _entry_filter_conditions(
        base_conditions,
        base_params,
        from_date=from_date,
        to_date=to_date,
        project=project,
        status=status,
        employee=employee,
        search=search,
    )

    from_sql = """
        FROM `tabTimesheet Detail` tsd
        INNER JOIN `tabTimesheet` ts ON ts.name = tsd.parent
        LEFT JOIN `tabTask` t ON t.name = tsd.task
        LEFT JOIN `tabProject` p ON p.name = tsd.project
    """

    rows = frappe.db.sql(
        f"""
        SELECT
            tsd.name AS entry,
            tsd.parent AS timesheet,
            tsd.task,
            COALESCE(t.subject, tsd.task) AS task_subject,
            tsd.project,
            COALESCE(p.project_name, tsd.project) AS project_name,
            tsd.activity_type,
            tsd.hours,
            tsd.from_time,
            tsd.to_time,
            tsd.description,
            tsd.custom_progress_status AS progress_status,
            ts.docstatus,
            ts.creation AS timesheet_created
        {from_sql}
        WHERE {' AND '.join(conditions)}
        ORDER BY COALESCE(tsd.from_time, tsd.creation) DESC,
                 tsd.creation DESC
        """,
        params,
        as_dict=True,
    )

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(
        [
            "Date",
            "From",
            "To",
            "Task",
            "Project",
            "Activity",
            "Hours",
            "Progress",
            "Work Description",
            "Timesheet",
            "Status",
        ]
    )

    for row in rows:
        from_value = row.get("from_time")
        to_value = row.get("to_time")
        date_value = from_value

        if not date_value or isinstance(date_value, timedelta):
            date_value = row.get("timesheet_created")

        writer.writerow(
            [
                str(date_value or "")[:10],
                str(from_value or ""),
                str(to_value or ""),
                row.get("task_subject") or row.get("task") or "",
                row.get("project_name") or row.get("project") or "",
                row.get("activity_type") or "",
                flt(row.get("hours")),
                row.get("progress_status") or "",
                strip_html(row.get("description") or ""),
                row.get("timesheet") or "",
                _status_label(row.get("docstatus")),
            ]
        )

    return {
        "filename": f"timesheets-{today()}.csv",
        "content": "\ufeff" + output.getvalue(),
        "count": len(rows),
    }


def _format_report_hours(value):
    value = flt(value)

    if value % 1 == 0:
        return str(int(value))

    return f"{value:.2f}".rstrip("0").rstrip(".")


def _format_report_day(value):
    if not value:
        return "—"

    try:
        return getdate(value).strftime("%d %b %Y")
    except Exception:
        return str(value)


def _format_report_datetime(value, fallback_date=None):
    if not value:
        return "—"

    if isinstance(value, timedelta):
        total_seconds = int(value.total_seconds())
        hours, remainder = divmod(total_seconds, 3600)
        minutes = remainder // 60
        time_part = f"{hours:02d}:{minutes:02d}"

        if fallback_date:
            return f"{_format_report_day(fallback_date)} {time_part}"

        return time_part

    try:
        return get_datetime(value).strftime("%d %b %Y %H:%M")
    except Exception:
        return str(value)


def _format_report_period(from_date, to_date, rows):
    start = getdate(from_date) if from_date else None
    end = getdate(to_date) if to_date else None

    if not start or not end:
        dates = []

        for row in rows:
            raw = row.get("from_time")

            if not raw or isinstance(raw, timedelta):
                raw = row.get("timesheet_created")

            if not raw:
                continue

            try:
                dates.append(getdate(raw))
            except Exception:
                continue

        if dates:
            start = start or min(dates)
            end = end or max(dates)

    if not start and not end:
        return "All Dates"

    if not start:
        start = end

    if not end:
        end = start

    if start == end:
        return start.strftime("%d %B %Y").lstrip("0")

    if start.year == end.year and start.month == end.month:
        return f"{start.day}–{end.day} {end.strftime('%B %Y')}"

    if start.year == end.year:
        return (
            f"{start.day} {start.strftime('%B')} – "
            f"{end.day} {end.strftime('%B %Y')}"
        )

    return (
        f"{start.day} {start.strftime('%B %Y')} – "
        f"{end.day} {end.strftime('%B %Y')}"
    )


def _resolve_report_employee(employee_filter, rows, own_employee):
    if employee_filter:
        name = frappe.db.get_value(
            "Employee", employee_filter, "employee_name"
        )

        if name:
            return name

    names = []

    for row in rows:
        name = row.get("employee_name") or row.get("employee")

        if name and name not in names:
            names.append(name)

    if len(names) == 1:
        return names[0]

    if len(names) > 1:
        return "All Employees"

    if own_employee:
        return (
            frappe.db.get_value(
                "Employee", own_employee, "employee_name"
            )
            or own_employee
        )

    return frappe.session.user


def _progress_tone(status):
    value = str(status or "").strip().lower()

    if not value:
        return "neutral"

    if "document" in value:
        return "green"

    if "closed" in value or "cancel" in value:
        return "neutral"

    if (
        "complet" in value
        or "test" in value
        or "review" in value
        or "progress" in value
    ):
        return "blue"

    if "pending" in value or "hold" in value or "delay" in value:
        return "amber"

    return "neutral"


def _status_tone(status):
    if status == "Submitted":
        return "green"

    if status == "Cancelled":
        return "red"

    return "amber"


def _get_timesheet_report_context(
    from_date=None,
    to_date=None,
    project=None,
    status=None,
    employee=None,
    search=None,
):
    """Build the shared filtered report context for PDF and Excel exports."""
    user = frappe.session.user
    own_employee = _get_employee(user)

    base_conditions, base_params = _base_filters(user, own_employee)

    conditions, params = _entry_filter_conditions(
        base_conditions,
        base_params,
        from_date=from_date,
        to_date=to_date,
        project=project,
        status=status,
        employee=employee,
        search=search,
    )

    from_sql = """
        FROM `tabTimesheet Detail` tsd
        INNER JOIN `tabTimesheet` ts ON ts.name = tsd.parent
        LEFT JOIN `tabTask` t ON t.name = tsd.task
        LEFT JOIN `tabProject` p ON p.name = tsd.project
    """

    raw_rows = frappe.db.sql(
        f"""
        SELECT
            tsd.name AS entry,
            tsd.parent AS timesheet,
            tsd.task,
            COALESCE(t.subject, tsd.task) AS task_subject,
            tsd.project,
            COALESCE(p.project_name, tsd.project) AS project_name,
            tsd.activity_type,
            tsd.hours,
            tsd.from_time,
            tsd.to_time,
            tsd.description,
            tsd.custom_progress_status AS progress_status,
            ts.docstatus,
            ts.employee,
            ts.employee_name,
            ts.creation AS timesheet_created
        {from_sql}
        WHERE {' AND '.join(conditions)}
        ORDER BY COALESCE(tsd.from_time, tsd.creation) ASC,
                 tsd.creation ASC
        """,
        params,
        as_dict=True,
    )

    rows = []
    total_hours = 0.0

    for index, raw_row in enumerate(raw_rows):
        from_time = raw_row.get("from_time")
        to_time = raw_row.get("to_time")
        date_source = from_time

        if not date_source or isinstance(date_source, timedelta):
            date_source = raw_row.get("timesheet_created")

        hours = flt(raw_row.get("hours"))
        docstatus = int(raw_row.get("docstatus") or 0)
        status_label = _status_label(docstatus)
        progress = raw_row.get("progress_status") or ""

        total_hours += hours

        rows.append(
            {
                "index": f"{index + 1:02d}",
                "alt": index % 2 == 1,
                "date": _format_report_day(date_source),
                "from_display": _format_report_datetime(from_time, date_source),
                "to_display": _format_report_datetime(to_time, date_source),
                "task_id": raw_row.get("task") or "—",
                "task_description": raw_row.get("task_subject")
                or raw_row.get("task")
                or "—",
                "project": raw_row.get("project_name")
                or raw_row.get("project")
                or "—",
                "activity": raw_row.get("activity_type") or "—",
                "hours": _format_report_hours(hours),
                "hours_value": hours,
                "progress": progress,
                "progress_tone": _progress_tone(progress),
                "description": strip_html(raw_row.get("description") or ""),
                "timesheet": raw_row.get("timesheet") or "—",
                "status": status_label,
                "status_tone": _status_tone(status_label),
            }
        )

    generated = now_datetime()
    period_label = _format_report_period(from_date, to_date, raw_rows)

    context = {
        "employee_name": _resolve_report_employee(
            employee, raw_rows, own_employee
        ),
        "period_label": period_label,
        "rows": rows,
        "record_count": len(rows),
        "total_hours_value": total_hours,
        "total_hours": _format_report_hours(total_hours),
        "generated_on": generated.strftime("%d %b %Y at %H:%M").lstrip("0"),
    }

    return context


@frappe.whitelist()
def export_timesheets_pdf(
    from_date=None,
    to_date=None,
    project=None,
    status=None,
    employee=None,
    search=None,
):
    """Return filtered timesheet entries as a styled PDF report."""
    context = _get_timesheet_report_context(
        from_date=from_date,
        to_date=to_date,
        project=project,
        status=status,
        employee=employee,
        search=search,
    )

    html = frappe.render_template(
        "task_custom_app/templates/timesheet_export.html", context
    )

    pdf_content = get_pdf(
        html,
        options={
            "page-size": "A4",
            "orientation": "Landscape",
            "margin-top": "0mm",
            "margin-right": "0mm",
            "margin-bottom": "0mm",
            "margin-left": "0mm",
            "encoding": "UTF-8",
        },
    )

    return {
        "filename": f"timesheet-report-{today()}.pdf",
        "content": base64.b64encode(pdf_content).decode("ascii"),
        "count": context["record_count"],
    }


@frappe.whitelist()
def export_timesheets_excel(
    from_date=None,
    to_date=None,
    project=None,
    status=None,
    employee=None,
    search=None,
):
    """Return filtered timesheet entries as a formatted Excel report."""
    from openpyxl import Workbook
    from openpyxl.drawing.image import Image as ExcelImage
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from PIL import Image, ImageDraw

    context = _get_timesheet_report_context(
        from_date=from_date,
        to_date=to_date,
        project=project,
        status=status,
        employee=employee,
        search=search,
    )

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Timesheet Report"
    worksheet.sheet_view.showGridLines = False

    column_widths = [6, 14, 12, 15, 22, 14, 28, 9, 20, 15, 13]
    for column, width in enumerate(column_widths, start=1):
        letter = worksheet.cell(row=1, column=column).column_letter
        worksheet.column_dimensions[letter].width = width

    purple = "3822F5"
    navy = "18345F"
    dark_text = "1D2D44"
    muted_text = "68778B"
    border_color = "DDE3EB"
    light_row = "F8FAFD"
    total_fill = "F5F7FA"

    border_side = Side(style="thin", color="D9E2EC")
    thin_border = Border(
        left=border_side, right=border_side, top=border_side, bottom=border_side
    )
    worksheet.merge_cells("A1:A3")
    logo_size = 512
    logo_image = Image.new("RGB", (logo_size, logo_size), f"#{purple}")
    logo_draw = ImageDraw.Draw(logo_image)
    logo_points = [
        (round(x * logo_size / 800), round(y * logo_size / 800))
        for x, y in (
            (164, 604),
            (350, 196),
            (449, 196),
            (635, 604),
            (556, 604),
            (435, 454),
            (485, 342),
            (419, 342),
            (298, 604),
        )
    ]
    logo_draw.polygon(logo_points, fill="#FFFFFF")
    logo_buffer = io.BytesIO()
    logo_image.save(logo_buffer, format="PNG")
    logo_buffer.seek(0)
    excel_logo = ExcelImage(logo_buffer)
    excel_logo.width = 64
    excel_logo.height = 64
    worksheet.add_image(excel_logo, "A1")

    worksheet.merge_cells("B1:C3")
    brand = worksheet["B1"]
    brand.value = "Assimilate"
    brand.font = Font(name="Arial", size=19, bold=True, color=purple)
    brand.alignment = Alignment(vertical="center", indent=1)

    worksheet.merge_cells("D1:F3")
    report_title = worksheet["D1"]
    report_title.value = "Timesheet Report"
    report_title.font = Font(name="Arial", size=18, bold=True, color=dark_text)
    report_title.alignment = Alignment(vertical="center")

    for label_range, label in (
        ("G1:I1", "EMPLOYEE"),
        ("J1:K1", "REPORTING PERIOD"),
    ):
        worksheet.merge_cells(label_range)
        cell = worksheet[label_range.split(":")[0]]
        cell.value = label
        cell.font = Font(name="Arial", size=8, bold=True, color=muted_text)
        cell.alignment = Alignment(vertical="center")

    for value_range, value in (
        ("G2:I3", context["employee_name"]),
        ("J2:K3", context["period_label"]),
    ):
        worksheet.merge_cells(value_range)
        cell = worksheet[value_range.split(":")[0]]
        cell.value = value
        cell.data_type = "s"
        cell.font = Font(name="Arial", size=12, bold=True, color=dark_text)
        cell.alignment = Alignment(vertical="center", wrap_text=True, indent=1)

    header_border = Side(style="thin", color=border_color)
    header_top = Side(style="medium", color=purple)
    for row_number in range(1, 4):
        for column in range(1, 12):
            cell = worksheet.cell(row=row_number, column=column)
            cell.border = Border(
                left=header_border if column == 1 else cell.border.left,
                right=(
                    header_border
                    if column in (3, 6, 9, 11)
                    else cell.border.right
                ),
                top=header_top if row_number == 1 else cell.border.top,
                bottom=(
                    header_border
                    if row_number == 3
                    else cell.border.bottom
                ),
            )

    worksheet.row_dimensions[1].height = 18
    worksheet.row_dimensions[2].height = 18
    worksheet.row_dimensions[3].height = 18
    worksheet.row_dimensions[4].height = 10

    worksheet.merge_cells("A5:F5")
    details_title = worksheet["A5"]
    details_title.value = "Timesheet Entry Details"
    details_title.font = Font(name="Arial", size=12, bold=True, color=dark_text)
    details_title.alignment = Alignment(vertical="center")
    worksheet.merge_cells("G5:K5")
    record_count = worksheet["G5"]
    record_count.value = f"{context['record_count']} RECORDS"
    record_count.font = Font(name="Arial", size=8, bold=True, color=muted_text)
    record_count.alignment = Alignment(horizontal="right", vertical="center")
    worksheet.row_dimensions[5].height = 25

    headers = [
        "Sr No",
        "Project",
        "Date",
        "Task ID",
        "Task Name",
        "Activity Type",
        "Work Description",
        "Hours Spend",
        "Progress Status",
        "Timesheet ID",
        "Timesheet Status",
    ]
    header_fill = PatternFill("solid", fgColor=navy)
    header_border = Border(
        left=Side(style="thin", color=navy),
        right=Side(style="thin", color=navy),
        top=Side(style="thin", color=navy),
        bottom=Side(style="thin", color=navy),
    )
    for column, value in enumerate(headers, start=1):
        cell = worksheet.cell(row=6, column=column, value=value)
        cell.fill = header_fill
        cell.font = Font(name="Arial", size=9, bold=True, color="FFFFFF")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = header_border
    worksheet.row_dimensions[6].height = 30

    tone_colors = {
        "neutral": ("EEF1F5", "5B6878"),
        "blue": ("EAF1FF", "365EA8"),
        "green": ("E9F5EC", "34734B"),
        "amber": ("FFF3DD", "9A6715"),
        "red": ("FDECEC", "B42318"),
    }

    for row_number, row in enumerate(context["rows"], start=7):
        description = row["description"] or "—"
        values = [
            row["index"],
            row["project"],
            row["date"],
            row["task_id"],
            row["task_description"],
            row["activity"],
            description,
            row["hours_value"],
            row["progress"] or "—",
            row["timesheet"],
            row["status"],
        ]
        row_fill = PatternFill(
            "solid", fgColor=light_row if row["alt"] else "FFFFFF"
        )

        for column, value in enumerate(values, start=1):
            cell = worksheet.cell(row=row_number, column=column)
            if isinstance(value, str):
                cell.value = value
                cell.data_type = "s"
            else:
                cell.value = value
            cell.fill = row_fill
            cell.border = thin_border
            cell.font = Font(
                name="Arial",
                size=9,
                bold=column in (3, 4, 8),
                color=dark_text if column in (3, 4, 8) else "26364B",
            )
            cell.alignment = Alignment(
                horizontal=(
                    "right"
                    if column == 8
                    else "center"
                    if column in (1, 3, 10)
                    else "left"
                ),
                vertical="center",
                wrap_text=column in (2, 5, 6, 7, 9),
            )

            if column == 8:
                cell.number_format = "General"
            elif column in (9, 11):
                tone = row["progress_tone"] if column == 9 else row["status_tone"]
                fill_color, font_color = tone_colors.get(
                    tone, tone_colors["neutral"]
                )
                cell.fill = PatternFill("solid", fgColor=fill_color)
                cell.font = Font(name="Arial", size=9, bold=True, color=font_color)
                cell.alignment = Alignment(
                    horizontal="center", vertical="center", wrap_text=True
                )

        wrapped_columns = (
            (row["project"], 14),
            (row["task_description"], 22),
            (row["activity"], 14),
            (description, 28),
            (row["progress"] or "—", 20),
        )
        row_lines = max(
            sum(
                max(1, (len(line) + width - 1) // width)
                for line in str(value or "").splitlines() or [""]
            )
            for value, width in wrapped_columns
        )
        worksheet.row_dimensions[row_number].height = max(
            26, row_lines * 13 + 9
        )

    total_row = 7 + len(context["rows"])
    worksheet.merge_cells(
        start_row=total_row,
        start_column=1,
        end_row=total_row,
        end_column=7,
    )
    total_label = worksheet.cell(row=total_row, column=1, value="TOTAL")
    total_label.fill = PatternFill("solid", fgColor=total_fill)
    total_label.font = Font(name="Arial", size=9, bold=True, color="34445A")
    total_label.alignment = Alignment(horizontal="right", vertical="center")
    total_hours = worksheet.cell(
        row=total_row,
        column=8,
        value=f"{context['total_hours']} hrs",
    )
    total_hours.fill = PatternFill("solid", fgColor=total_fill)
    total_hours.font = Font(name="Arial", size=11, bold=True, color=dark_text)
    total_hours.alignment = Alignment(horizontal="center", vertical="center")
    for column in range(9, 12):
        cell = worksheet.cell(row=total_row, column=column)
        cell.fill = PatternFill("solid", fgColor=total_fill)
    worksheet.row_dimensions[total_row].height = 28

    footer_row = total_row + 2
    worksheet.merge_cells(
        start_row=footer_row,
        start_column=1,
        end_row=footer_row,
        end_column=6,
    )
    generated = worksheet.cell(
        row=footer_row,
        column=1,
        value=f"Generated on {context['generated_on']}",
    )
    generated.data_type = "s"
    generated.font = Font(name="Arial", size=9, color=muted_text)
    generated.alignment = Alignment(vertical="center")
    worksheet.merge_cells(
        start_row=footer_row,
        start_column=7,
        end_row=footer_row,
        end_column=11,
    )
    footer_brand = worksheet.cell(
        row=footer_row, column=7, value="Assimilate Technologies"
    )
    footer_brand.font = Font(name="Arial", size=9, bold=True, color=purple)
    footer_brand.alignment = Alignment(horizontal="right", vertical="center")
    worksheet.row_dimensions[footer_row].height = 22

    worksheet.freeze_panes = "A7"
    worksheet.sheet_properties.pageSetUpPr.fitToPage = True
    worksheet.page_setup.orientation = "landscape"
    worksheet.page_setup.paperSize = worksheet.PAPERSIZE_A4
    worksheet.page_setup.fitToWidth = 1
    worksheet.page_setup.fitToHeight = 0
    worksheet.page_margins.left = 0.25
    worksheet.page_margins.right = 0.25
    worksheet.page_margins.top = 0.4
    worksheet.page_margins.bottom = 0.4
    worksheet.print_title_rows = "1:6"
    worksheet.print_area = f"A1:K{footer_row}"
    workbook.properties.creator = "Assimilate"

    output = io.BytesIO()
    workbook.save(output)

    return {
        "filename": f"timesheet-report-{today()}.xlsx",
        "content": base64.b64encode(output.getvalue()).decode("ascii"),
        "count": context["record_count"],
    }
