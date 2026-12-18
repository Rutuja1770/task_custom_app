import csv
import io
from datetime import timedelta

import frappe
from frappe.utils import flt, getdate, strip_html, today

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
        WHERE {' AND '.join(base_conditions)}
        """,
        {
            **base_params,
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
