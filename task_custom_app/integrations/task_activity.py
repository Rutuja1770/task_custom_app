# Copyright (c) 2026, Assimilate and contributors
# For license information, please see license.txt

"""Work log for a Task.

Shows the actual work logged against a task from its Timesheet entries:
who worked on it, when, for how long, the activity type and progress
status, and the work description they entered.

Read-only; nothing here writes data.
"""

import frappe
from frappe import _
from frappe.utils import flt, strip_html


@frappe.whitelist()
def get_activity_log(task):
    task_doc = frappe.get_doc("Task", task)
    frappe.has_permission("Task", ptype="read", doc=task_doc, throw=True)

    rows = frappe.db.sql(
        """
        SELECT
            tsd.parent AS timesheet,
            tsd.activity_type,
            tsd.hours,
            tsd.completed,
            tsd.description,
            tsd.custom_work_description,
            tsd.from_time,
            tsd.to_time,
            tsd.creation AS row_creation,
            tsd.owner AS row_owner,
            tsd.custom_progress_status AS progress_status,
            ts.employee,
            ts.user,
            ts.owner AS ts_owner,
            ts.creation AS ts_creation
        FROM `tabTimesheet Detail` tsd
        INNER JOIN `tabTimesheet` ts ON ts.name = tsd.parent
        WHERE tsd.task = %(task)s AND tsd.parenttype = 'Timesheet'
        ORDER BY tsd.creation DESC
        """,
        {"task": task_doc.name},
        as_dict=True,
    )

    employee_cache = {}
    user_cache = {}
    entries = []
    workers = set()
    total_hours = 0.0

    for row in rows:
        worker = _resolve_worker(
            row.employee, row.row_owner or row.user or row.ts_owner,
            employee_cache, user_cache,
        )

        hours = flt(row.hours)
        total_hours += hours
        workers.add(worker["value"])

        description_html = (
            row.custom_work_description or row.description or ""
        )

        entries.append(
            {
                "user": worker["label"],
                "user_id": worker["value"],
                "employee": row.employee,
                "date": str(row.from_time or row.to_time or row.row_creation),
                "from_time": str(row.from_time) if row.from_time else None,
                "to_time": str(row.to_time) if row.to_time else None,
                "hours": hours,
                "activity_type": row.activity_type,
                "status": row.progress_status,
                "description": strip_html(description_html).strip(),
                "description_html": description_html,
                "completed": bool(row.completed),
                "timesheet": row.timesheet,
            }
        )

    return {
        "created": {
            "user": _user_fullname(task_doc.owner),
            "user_id": task_doc.owner,
            "date": str(task_doc.creation),
        },
        "entries": entries,
        "summary": {
            "total_hours": total_hours,
            "workers": len(workers),
            "entries": len(entries),
        },
    }


def _user_fullname(user):
    if not user:
        return _("System")
    return frappe.db.get_value("User", user, "full_name") or user


def _resolve_worker(employee, user, employee_cache, user_cache):
    if employee:
        if employee not in employee_cache:
            employee_cache[employee] = (
                frappe.db.get_value("Employee", employee, "employee_name")
                or employee
            )
        return {"value": employee, "label": employee_cache[employee]}

    if not user:
        return {"value": "", "label": _("System")}

    if user not in user_cache:
        user_cache[user] = (
            frappe.db.get_value("User", user, "full_name") or user
        )

    return {"value": user, "label": user_cache[user]}
