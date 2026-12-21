import hashlib
import json
from html import escape

import frappe
from frappe.utils import cint, format_datetime, get_url_to_form

STATUS_STYLES = {
    "open": ("#dcfce7", "#166534"),
    "working": ("#dbeafe", "#1d4ed8"),
    "pending review": ("#fef3c7", "#92400e"),
    "overdue": ("#fee2e2", "#b91c1c"),
    "template": ("#f3f4f6", "#4b5563"),
    "completed": ("#d1fae5", "#047857"),
    "cancelled": ("#fee2e2", "#991b1b"),
}

DEFAULT_STATUS_STYLE = ("#f3f4f6", "#374151")


def on_task_status_update(doc, method=None):
    """Queue an email when the standard Task status field actually changes."""
    if not doc.has_value_changed("status"):
        return

    previous_status = doc.get_value_before_save("status")
    current_status = doc.get("status")

    if previous_status == current_status:
        return

    frappe.enqueue(
        "task_custom_app.integrations.task_status_notification"
        ".process_task_status_notification",
        queue="short",
        enqueue_after_commit=True,
        task_name=doc.name,
        previous_status=previous_status,
        current_status=current_status,
        changed_by=doc.modified_by or frappe.session.user,
        changed_on=str(doc.modified or frappe.utils.now_datetime()),
        assigned_users=sorted(_parse_assign(doc.get("_assign"))),
    )


def process_task_status_notification(
    task_name,
    previous_status,
    current_status,
    changed_by=None,
    changed_on=None,
    assigned_users=None,
):
    """Email the Project Lead and reporting manager(s) about a status change."""
    try:
        if previous_status == current_status:
            return

        task = frappe.get_doc("Task", task_name)

        if not task.project:
            return

        project = frappe.db.get_value(
            "Project",
            task.project,
            ["name", "project_name", "custom_project_lead"],
            as_dict=True,
        )

        if not project:
            return

        assigned = _clean_users(assigned_users) or get_assigned_users(task)
        recipients = _collect_recipient_emails(project, assigned)

        if not recipients:
            return

        changed_on = changed_on or task.get("modified")
        subject = f"Task Status Update Notification \u2013 {task.name}"
        key = _notification_key(
            task.name, previous_status, current_status, changed_on
        )
        marker = f"<!-- status-notification-key:{key} -->"

        already_sent = _already_notified_emails(
            task.name,
            marker,
            set(recipients.values()),
            since=changed_on,
        )

        pending = {
            email
            for email in recipients.values()
            if email not in already_sent
        }

        if not pending:
            return

        message = build_status_email_message(
            task=task,
            project=project,
            assigned_users=assigned,
            previous_status=previous_status,
            current_status=current_status,
            changed_by=changed_by or task.get("modified_by"),
            changed_on=changed_on,
            marker=marker,
        )

        for email in sorted(pending):
            try:
                frappe.sendmail(
                    recipients=[email],
                    subject=subject,
                    message=message,
                    reference_doctype="Task",
                    reference_name=task.name,
                    now=False,
                )

            except Exception:
                frappe.log_error(
                    title=f"Task status email failed: {task.name}",
                    message=frappe.get_traceback(),
                )

    except Exception:
        frappe.log_error(
            title=f"Task status notification processing failed: {task_name}",
            message=frappe.get_traceback(),
        )


def get_assigned_users(task):
    """Return the assigned users from Task._assign, with ToDo fallback."""
    assigned = _parse_assign(task.get("_assign"))

    if assigned:
        return sorted(assigned)

    rows = frappe.get_all(
        "ToDo",
        filters={
            "reference_type": "Task",
            "reference_name": task.name,
            "allocated_to": ["is", "set"],
        },
        pluck="allocated_to",
        order_by="modified desc",
        limit_page_length=0,
    )

    return sorted({user.strip() for user in rows if user and user.strip()})


def _parse_assign(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (TypeError, ValueError):
            value = []

    if not isinstance(value, (list, tuple, set)):
        return set()

    return {
        user.strip()
        for user in value
        if isinstance(user, str) and user.strip()
    }


def _clean_users(users):
    if isinstance(users, str):
        users = [users]

    if not isinstance(users, (list, tuple, set)):
        return []

    return sorted(
        {user.strip() for user in users if isinstance(user, str) and user.strip()}
    )


def _collect_recipient_emails(project, assigned_users):
    """Return a mapping of recipient email to resolved user/employee."""
    recipients = {}

    lead_email = _get_user_email(
        _resolve_user(project.get("custom_project_lead"))
    )
    _add_recipient(recipients, lead_email, project.get("custom_project_lead"))

    for user in assigned_users:
        for manager in _get_reporting_managers(user):
            email = _get_user_email(manager.get("user_id")) or _get_employee_email(
                manager
            )
            if email:
                _add_recipient(recipients, email, manager.get("name"))

    return recipients


def _add_recipient(recipients, email, source=None):
    if not email:
        return

    email = email.strip().lower()

    if email and email not in recipients:
        recipients[email] = email


def _resolve_user(value):
    if not value or not isinstance(value, str):
        return None

    value = value.strip()

    if not value:
        return None

    if frappe.db.exists("User", value):
        return value

    if frappe.db.exists("Employee", value):
        return frappe.db.get_value("Employee", value, "user_id")

    return None


def _get_user_email(user):
    if not user or not isinstance(user, str):
        return None

    row = frappe.db.get_value(
        "User",
        user,
        ["email", "enabled"],
        as_dict=True,
    )

    if not row or not cint(row.get("enabled")):
        return None

    email = (row.get("email") or "").strip().lower()
    return email or None


def _get_reporting_managers(user):
    """Return Employee rows for the reporting manager(s) of an assigned user."""
    if not user:
        return []

    employee = frappe.db.get_value(
        "Employee",
        {"user_id": user, "status": "Active"},
        ["name", "reports_to"],
        as_dict=True,
    )

    if not employee:
        employee = frappe.db.get_value(
            "Employee",
            {"user_id": user},
            ["name", "reports_to"],
            as_dict=True,
        )

    if not employee or not employee.get("reports_to"):
        return []

    manager = frappe.db.get_value(
        "Employee",
        employee["reports_to"],
        [
            "name",
            "user_id",
            "employee_name",
            "company_email",
            "personal_email",
        ],
        as_dict=True,
    )

    return [manager] if manager else []


def _get_employee_email(employee):
    if not employee:
        return None

    for fieldname in ("company_email", "personal_email"):
        email = (employee.get(fieldname) or "").strip().lower()

        if email:
            return email

    return None


def _notification_key(task_name, previous_status, current_status, changed_on):
    raw = "|".join(
        [
            str(task_name or ""),
            str(previous_status or ""),
            str(current_status or ""),
            str(changed_on or ""),
        ]
    )
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def _already_notified_emails(task_name, marker, emails, since=None):
    """Return recipient emails already queued for this exact status change."""
    if not emails:
        return set()

    queue_filters = {
        "reference_doctype": "Task",
        "reference_name": task_name,
    }

    if since:
        queue_filters["creation"] = [">=", since]

    queues = frappe.get_all(
        "Email Queue",
        filters=queue_filters,
        fields=["name", "message"],
        limit_page_length=0,
    )

    matching = [
        queue.get("name")
        for queue in queues
        if marker in (queue.get("message") or "")
    ]

    if not matching:
        return set()

    rows = frappe.get_all(
        "Email Queue Recipient",
        filters={
            "parenttype": "Email Queue",
            "parent": ["in", matching],
            "recipient": ["in", list(emails)],
        },
        pluck="recipient",
        limit_page_length=0,
    )

    return {email.strip().lower() for email in rows if email}


def _get_full_name(user):
    if not user:
        return "-"

    full_name = frappe.db.get_value("User", user, "full_name")
    return full_name or user


def _get_assigned_display(assigned_users):
    if not assigned_users:
        return "-"

    names = []

    for user in assigned_users:
        employee_name = frappe.db.get_value(
            "Employee",
            {"user_id": user},
            "employee_name",
        )
        full_name = frappe.db.get_value("User", user, "full_name")

        names.append(employee_name or full_name or user)

    return ", ".join(names)


def _status_badge(status):
    label = escape(str(status or "-"))
    background, color = STATUS_STYLES.get(
        str(status or "").strip().lower(),
        DEFAULT_STATUS_STYLE,
    )

    return (
        '<span style="display:inline-block;padding:4px 12px;'
        "border-radius:14px;"
        f"background-color:{background};color:{color};"
        'font-weight:600;font-size:12px;white-space:nowrap;">'
        f"{label}</span>"
    )


def _format_timestamp(value):
    if not value:
        return "-"

    try:
        return escape(str(format_datetime(value, "dd-MM-yyyy HH:mm:ss")))
    except Exception:
        return escape(str(value))


def build_status_email_message(
    task,
    project,
    assigned_users=None,
    previous_status=None,
    current_status=None,
    changed_by=None,
    changed_on=None,
    marker="",
):
    """Build the Outlook-compatible HTML status change notification."""
    project_id = project.get("name") or task.get("project") or "-"
    project_name = project.get("project_name") or project_id
    task_subject = task.get("subject") or task.name
    assigned_display = _get_assigned_display(assigned_users or [])
    changed_by_display = _get_full_name(changed_by)
    changed_on_display = _format_timestamp(changed_on or task.get("modified"))
    task_url = escape(
        str(get_url_to_form("Task", task.name)),
        quote=True,
    )

    cell_style = (
        "border:1px solid #d9dee7;padding:10px 12px;"
        "vertical-align:middle;white-space:nowrap;"
    )
    header_style = (
        "border:1px solid #d9dee7;padding:10px 12px;text-align:left;"
        "font-weight:600;color:#1e293b;white-space:nowrap;"
    )

    previous_badge = _status_badge(previous_status)
    current_badge = _status_badge(current_status)

    return f"""
    {marker}
    <div style="font-family:Arial,Helvetica,sans-serif;color:#111827;
                font-size:14px;line-height:1.6;">

        <p>Dear Recipient,</p>

        <p>
            This is to inform you that the status of the following task
            has been updated in the Task Management System.
        </p>

        <p style="font-weight:700;font-size:15px;color:#111827;
                  margin:18px 0 10px 0;">
            Task Status Update Details
        </p>

        <div style="overflow-x:auto;width:100%;">
            <table style="border-collapse:collapse;width:100%;
                          min-width:1100px;
                          font-family:Arial,Helvetica,sans-serif;
                          font-size:12px;color:#111827;">
                <thead>
                    <tr style="background-color:#eef2f9;">
                        <th style="{header_style}">Task ID</th>
                        <th style="{header_style}">Task Subject</th>
                        <th style="{header_style}">Project ID</th>
                        <th style="{header_style}">Project Name</th>
                        <th style="{header_style}">Assigned To</th>
                        <th style="{header_style}">Previous Status</th>
                        <th style="{header_style}">Updated Status</th>
                        <th style="{header_style}">Changed By</th>
                        <th style="{header_style}">Change Date &amp; Time</th>
                    </tr>
                </thead>
                <tbody>
                    <tr>
                        <td style="{cell_style}">
                            <a href="{task_url}"
                               style="color:#2563eb;text-decoration:underline;">
                                {escape(str(task.name))}
                            </a>
                        </td>
                        <td style="{cell_style}">
                            {escape(str(task_subject or "-"))}
                        </td>
                        <td style="{cell_style}">
                            {escape(str(project_id or "-"))}
                        </td>
                        <td style="{cell_style}">
                            {escape(str(project_name or "-"))}
                        </td>
                        <td style="{cell_style}">
                            {escape(str(assigned_display or "-"))}
                        </td>
                        <td style="{cell_style}">
                            {previous_badge}
                        </td>
                        <td style="{cell_style}">
                            {current_badge}
                        </td>
                        <td style="{cell_style}">
                            {escape(str(changed_by_display or "-"))}
                        </td>
                        <td style="{cell_style}">
                            {changed_on_display}
                        </td>
                    </tr>
                </tbody>
            </table>
        </div>

        <p style="font-weight:700;margin:18px 0 12px 0;">
            Status Update: {previous_badge} &rarr; {current_badge}
        </p>

        <p>
            Please review the updated task status and take any necessary
            action to ensure smooth project coordination and progress
            tracking.
        </p>

        <p>
            This notification is automatically generated by the Task
            Management System to keep you informed about task progress
            and status changes.
        </p>

        <p>
            Regards,<br>
            <strong>Task Management System</strong><br>
            <em>Automated Notification</em>
        </p>

    </div>
    """
