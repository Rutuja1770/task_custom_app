# Copyright (c) 2026, Assimilate and contributors
# For license information, please see license.txt

"""Task progress updates backed by ERPNext Timesheets.

This module lets a user log and edit progress updates directly from a Task. It:
  * reads the time logs (Activity Type / From / To / Hrs) of the Draft
    Timesheet child table ``time_logs`` (doctype: Timesheet Detail),
  * saves the Task's progress status (``custom_task_status``),
  * creates a Draft Timesheet when needed and updates / appends / removes its
    rows in place for the current user.

No core ERPNext/Frappe file is modified. Everything is added by this app.
"""

import json

import frappe
from frappe import _
from frappe.utils import flt, get_datetime, time_diff_in_hours

TASK_ACTION_BY_PRIORITY = {
    "Completed": "Bravo!!",
    "Important-Urgent": "Do it First",
    "Important-Not Urgent": "Schedule it",
    "Not Important-Urgent": "Delegate it",
    "Not Important-Not Urgent": "Hold/Delete",
}


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _get_employee(user=None):
    """Return the Employee linked to a User (current user by default)."""
    user = user or frappe.session.user
    return frappe.db.get_value(
        "Employee",
        {"user_id": user, "status": "Active"},
        "name",
    )


def _get_project_name(project):
    if not project:
        return ""
    return frappe.db.get_value("Project", project, "project_name") or ""


def _parse_time_logs(time_logs):
    if isinstance(time_logs, str):
        try:
            time_logs = json.loads(time_logs or "[]")
        except (TypeError, ValueError):
            time_logs = []
    return time_logs or []


def _as_bool(value):
    if isinstance(value, str):
        return value in ("1", "true", "True", "on")
    return bool(value)


def _validate_row(idx, row):
    if not row.get("activity_type"):
        frappe.throw(_("Row {0}: Activity Type is required.").format(idx))

    if not row.get("from_time"):
        frappe.throw(_("Row {0}: From Time is required.").format(idx))

    if not row.get("to_time") and not flt(row.get("hours")):
        frappe.throw(_("Row {0}: Enter a To Time or Hours value.").format(idx))


def _computed_hours(row):
    from_time = row.get("from_time")
    to_time = row.get("to_time")
    hours = flt(row.get("hours"))

    if from_time and to_time:
        calculated = time_diff_in_hours(
            get_datetime(to_time), get_datetime(from_time)
        )
        if calculated < 0:
            frappe.throw(_("To Time cannot be before From Time."))
        hours = calculated
    elif hours < 0:
        frappe.throw(_("Hours cannot be negative."))

    return hours


def _build_row(
    task_doc, project_name, row, progress_status=None, work_description=None
):
    description = row.get("description") or ""

    return {
        "doctype": "Timesheet Detail",
        "activity_type": row.get("activity_type"),
        "from_time": row.get("from_time"),
        "to_time": row.get("to_time"),
        "hours": _computed_hours(row),
        "completed": 1 if _as_bool(row.get("completed")) else 0,
        "description": description,
        "custom_work_description": description or (work_description or ""),
        "custom_progress_status": progress_status or "",
        "project": task_doc.project,
        "task": task_doc.name,
        "project_name": project_name,
    }


def _find_timesheet(task, employee=None, project=None):
    """Find the latest Draft Timesheet for this task + current user."""
    user = frappe.session.user

    conditions = [
        "ts.docstatus = 0",
        "tsd.parenttype = 'Timesheet'",
        "tsd.task = %(task)s",
    ]
    params = {"task": task, "user": user, "employee": employee, "project": project}

    if employee:
        conditions.append("ts.employee = %(employee)s")
    else:
        conditions.append("ts.user = %(user)s")

    if project:
        conditions.append(
            "(ts.parent_project = %(project)s OR "
            "ts.parent_project IS NULL OR ts.parent_project = '')"
        )

    rows = frappe.db.sql(
        "SELECT ts.name "
        "FROM `tabTimesheet` ts "
        "INNER JOIN `tabTimesheet Detail` tsd ON tsd.parent = ts.name "
        "WHERE " + " AND ".join(conditions) + " "
        "ORDER BY ts.creation DESC LIMIT 1",
        params,
        as_dict=True,
    )

    return rows[0].name if rows else None


# ---------------------------------------------------------------------------
# whitelisted API
# ---------------------------------------------------------------------------


@frappe.whitelist()
def get_progress_context(task):
    """Return task/project info, current progress status and existing rows."""
    task_doc = frappe.get_doc("Task", task)
    frappe.has_permission("Task", ptype="write", doc=task_doc, throw=True)

    employee = _get_employee()
    project_name = _get_project_name(task_doc.project)
    timesheet_name = _find_timesheet(task_doc.name, employee, task_doc.project)

    time_logs = []
    if timesheet_name:
        rows = frappe.db.sql(
            """
            SELECT
                tsd.name,
                tsd.activity_type,
                tsd.from_time,
                tsd.to_time,
                tsd.hours,
                tsd.completed,
                tsd.description,
                tsd.custom_work_description,
                tsd.custom_progress_status AS progress_status
            FROM `tabTimesheet Detail` tsd
            WHERE tsd.parent = %(timesheet)s
              AND tsd.task = %(task)s
              AND tsd.parenttype = 'Timesheet'
            ORDER BY tsd.idx ASC, tsd.creation ASC
            """,
            {"task": task_doc.name, "timesheet": timesheet_name},
            as_dict=True,
        )
        time_logs = [
            {
                "name": row.name,
                "timesheet": timesheet_name,
                "activity_type": row.activity_type,
                "from_time": str(row.from_time or ""),
                "to_time": str(row.to_time or ""),
                "hours": flt(row.hours),
                "completed": 1 if row.completed else 0,
                "description": row.custom_work_description
                or row.description
                or "",
                "progress_status": row.progress_status or "",
            }
            for row in rows
        ]

    work_description = task_doc.get("custom_work_description") or ""
    if not work_description:
        # Fall back to the work description stored on the Timesheet rows so the
        # dialog and the Task form stay in sync for older entries.
        work_description = next(
            (row["description"] for row in time_logs if row.get("description")),
            "",
        )

    return {
        "task": {
            "name": task_doc.name,
            "subject": task_doc.subject,
            "project": task_doc.project,
            "project_name": project_name,
        },
        "progress_status": task_doc.get("custom_task_status"),
        "work_description": work_description,
        "employee": employee,
        "timesheet": timesheet_name,
        "time_logs": time_logs,
        "activity_types": frappe.get_all(
            "Activity Type", pluck="name", order_by="name asc"
        ),
        "statuses": frappe.get_all("Status", pluck="name", order_by="name asc"),
    }


@frappe.whitelist()
def create_master(doctype, value):
    """Create a Status / Activity Type on the fly (used by the inline
    "+ New" buttons in the Add Progress Update dialog)."""
    allowed = {
        "Status": "status",
        "Activity Type": "activity_type",
    }

    if doctype not in allowed:
        frappe.throw(_("Creation of {0} is not allowed here.").format(doctype))

    value = (value or "").strip()
    if not value:
        frappe.throw(_("Value is required."))

    fieldname = allowed[doctype]

    existing = frappe.db.get_value(doctype, {fieldname: value}, "name")
    if existing:
        return existing

    doc = frappe.get_doc({"doctype": doctype, fieldname: value})
    doc.insert(ignore_permissions=True)

    return doc.name


@frappe.whitelist()
def save_progress_update(
    task,
    progress_status=None,
    time_logs=None,
    note=None,
    work_description=None,
):
    """Save a progress update and create/append the matching Timesheet."""
    task_doc = frappe.get_doc("Task", task)
    frappe.has_permission("Task", ptype="write", doc=task_doc, throw=True)

    rows = [
        row
        for row in _parse_time_logs(time_logs)
        if row.get("activity_type") or row.get("from_time") or row.get("to_time")
    ]

    if not rows and not progress_status:
        frappe.throw(_("Please add at least one progress update row."))

    # An explicit, empty grid means the user removed every entry.
    delete_all = time_logs is not None and not rows

    for idx, row in enumerate(rows, start=1):
        _validate_row(idx, row)

    # 1) Update the progress status on the Task.
    if progress_status:
        task_doc.custom_task_status = progress_status

        if (progress_status or "").strip().lower() == "closed":
            task_doc.custom_task_priority = "Completed"
            task_doc.custom_action = TASK_ACTION_BY_PRIORITY[
                task_doc.custom_task_priority
            ]

            # "Closed" progress status completes the task and runs the normal
            # completion hooks (completed_by/on, assignments, progress = 100).
            if task_doc.status != "Completed":
                task_doc.status = "Completed"
                task_doc.save()
            else:
                frappe.db.set_value(
                    "Task",
                    task_doc.name,
                    {
                        "custom_task_status": progress_status,
                        "custom_task_priority": task_doc.custom_task_priority,
                        "custom_action": task_doc.custom_action,
                    },
                )
        else:
            frappe.db.set_value(
                "Task", task_doc.name, "custom_task_status", progress_status
            )

    # Keep the Task Work Description (read-only on the form) in sync with the
    # Work Description captured in the "+ Add Progress Update" dialog.
    if work_description is not None:
        task_doc.custom_work_description = work_description
        frappe.db.set_value(
            "Task", task_doc.name, "custom_work_description", work_description
        )

    employee = _get_employee()
    project_name = _get_project_name(task_doc.project)
    timesheet_name = _find_timesheet(task_doc.name, employee, task_doc.project)

    if not rows:
        if delete_all and timesheet_name:
            timesheet = frappe.get_doc("Timesheet", timesheet_name)
            remaining = [
                child
                for child in timesheet.get("time_logs", [])
                if child.task != task_doc.name
            ]

            if not remaining:
                frappe.throw(
                    _(
                        "A Timesheet must have at least one entry. "
                        "Add a row or delete the Draft Timesheet manually."
                    )
                )

            for child in list(timesheet.get("time_logs", [])):
                if child.task == task_doc.name:
                    timesheet.remove(child)

            timesheet.save(ignore_permissions=True)
            return {
                "timesheet": timesheet.name,
                "total_hours": flt(timesheet.total_hours),
                "progress_status": task_doc.get("custom_task_status"),
            }

        return {
            "timesheet": timesheet_name,
            "total_hours": 0,
            "progress_status": task_doc.get("custom_task_status"),
        }

    # 2) Load or create the Draft Timesheet for this task/user.
    if timesheet_name:
        timesheet = frappe.get_doc("Timesheet", timesheet_name)
    else:
        timesheet = frappe.new_doc("Timesheet")
        timesheet.naming_series = "TS-.YYYY.-"
        timesheet.company = (
            task_doc.get("company")
            or frappe.defaults.get_user_default("Company")
            or frappe.defaults.get_global_default("company")
        )
        timesheet.employee = employee
        timesheet.user = frappe.session.user
        timesheet.parent_project = task_doc.project
        timesheet.title = task_doc.subject

    if note:
        timesheet.note = note

    # 3) Update rows that already belong to this Draft Timesheet, append the
    #    new ones and drop rows the user removed from the grid.
    existing = {
        child.name: child
        for child in timesheet.get("time_logs", [])
        if child.name and child.task == task_doc.name
    }
    kept = set()

    for row in rows:
        child = existing.get(row.get("name"))
        if not child:
            timesheet.append(
                "time_logs",
                _build_row(
                    task_doc,
                    project_name,
                    row,
                    progress_status,
                    work_description,
                ),
            )
            continue

        child.activity_type = row.get("activity_type")
        child.from_time = row.get("from_time")
        child.to_time = row.get("to_time")
        child.hours = _computed_hours(row)
        child.project = task_doc.project
        child.task = task_doc.name
        child.project_name = project_name

        if "description" in row:
            description = row.get("description") or ""
            child.description = description

            if description:
                child.custom_work_description = description
            elif work_description:
                child.custom_work_description = work_description

        kept.add(child.name)

    for child in list(timesheet.get("time_logs", [])):
        if child.name and child.task == task_doc.name and child.name not in kept:
            timesheet.remove(child)

    timesheet.save(ignore_permissions=True)

    return {
        "timesheet": timesheet.name,
        "total_hours": flt(timesheet.total_hours),
        "progress_status": task_doc.get("custom_task_status"),
    }
