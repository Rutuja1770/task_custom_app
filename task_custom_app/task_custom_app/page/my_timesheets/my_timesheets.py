from datetime import timedelta

import frappe
from frappe.utils import flt, getdate, strip_html, today


def _get_employee(user=None):
    """Return the Employee linked to a User (current user by default)."""
    user = user or frappe.session.user
    return frappe.db.get_value(
        "Employee",
        {"user_id": user, "status": "Active"},
        "name",
    )


def _status_label(docstatus):
    return {0: "Draft", 1: "Submitted", 2: "Cancelled"}.get(
        int(docstatus or 0), "Draft"
    )


def _base_filters(user, employee):
    """Restrict to timesheets that belong to the given user."""
    conditions = [
        "tsd.parenttype = 'Timesheet'",
        "ts.docstatus < 2",
    ]
    params = {"user": user}

    owner_conditions = [
        "ts.owner = %(user)s",
        "ts.user = %(user)s",
    ]

    if employee:
        owner_conditions.append("ts.employee = %(employee)s")
        params["employee"] = employee

    conditions.append("(" + " OR ".join(owner_conditions) + ")")
    return conditions, params


@frappe.whitelist()
def get_my_timesheets(
    from_date=None,
    to_date=None,
    project=None,
    status=None,
    search=None,
    limit=50,
    offset=0,
):
    """Return the current user's timesheet entries plus summary metrics."""
    user = frappe.session.user
    employee = _get_employee(user)

    base_conditions, base_params = _base_filters(user, employee)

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
        "total_count": int(totals.get("total_count") or 0),
        "total_hours": flt(totals.get("total_hours")),
        "employee": employee,
        "user": user,
    }
