
import json
from html import escape
import frappe
from frappe.utils import cint, today


def on_task_save(doc, method=None):
    """Record who completed the task.

    ERPNext clears Task._assign on completion (close_all_assignments),
    so the dashboard needs completed_by to keep showing the task in
    the completer's Completed KPI.
    """
    if doc.status != "Completed":
        return

    previous = doc.get_db_value("status")

    if previous == "Completed":
        return

    if not doc.completed_by:
        doc.completed_by = frappe.session.user

    if not doc.completed_on:
        doc.completed_on = today()


def on_task_created(doc, method=None):
    """Notify after a new Task is committed.

    Notifies the Project Manager, the reporting manager of the Task
    owner, and the creator. Assignees are notified separately through
    the ToDo after_insert hook (assignment happens after insert).
    """
    _enqueue_notification(doc.name, include_assignees=False)


def on_todo_created(doc, method=None):
    """Notify when a user is assigned to a Task via ToDo."""
    if getattr(doc, "reference_type", None) != "Task":
        return

    if not getattr(doc, "reference_name", None):
        return

    if getattr(doc, "status", None) == "Closed":
        return

    _enqueue_notification(doc.reference_name, include_assignees=True)


def _enqueue_notification(task_name, include_assignees):
    frappe.enqueue(
        "task_custom_app.integrations.task_notification.process_task_notification",
        queue="short",
        enqueue_after_commit=True,
        task_name=task_name,
        include_assignees=include_assignees,
    )


def process_task_notification(task_name, include_assignees=True):
    """Notify Project Manager, reporting managers and assigned users."""
    try:
        task = frappe.get_doc("Task", task_name)

        if not task.project:
            return

        project = frappe.get_doc("Project", task.project)

        if project.status != "Open":
            return

        _send_outlook_email(task, project)

        recipients = set()

        if include_assignees:
            for user in get_assigned_users(task):
                add_enabled_user(recipients, user)
                _add_reporting_manager(recipients, user)

        project_manager = get_project_manager_user(project)
        add_enabled_user(recipients, project_manager)

        owner = getattr(task, "owner", None)
        add_enabled_user(recipients, owner)

        if not recipients:
            return

        already_notified = _already_notified_users(task.name, recipients)
        recipients -= already_notified

        if not recipients:
            return

        subject = f"New Task Created: {task.name}"
        message = build_email_message(task, project)

        for user in recipients:
            try:
                frappe.get_doc(
                    {
                        "doctype": "Notification Log",
                        "subject": subject,
                        "email_content": message,
                        "for_user": user,
                        "type": "Alert",
                        "document_type": "Task",
                        "document_name": task.name,
                    }
                ).insert(ignore_permissions=True)

            except Exception:
                frappe.log_error(
                    title=f"Task notification failed: {task.name}",
                    message=frappe.get_traceback(),
                )

    except Exception:
        frappe.log_error(
            title=f"Task notification processing failed: {task_name}",
            message=frappe.get_traceback(),
        )


def _already_notified_users(task_name, users):
    """Return users who already have a notification for this task."""
    if not users:
        return set()

    rows = frappe.get_all(
        "Notification Log",
        filters={
            "document_type": "Task",
            "document_name": task_name,
            "for_user": ["in", list(users)],
        },
        pluck="for_user",
    )

    return set(rows)


def _add_reporting_manager(recipients, user):
    """Add the reporting manager of an assigned user, if any."""
    employee_name = frappe.db.get_value(
        "Employee",
        {"user_id": user, "status": "Active"},
        "name",
    )

    if not employee_name:
        return

    reports_to = frappe.db.get_value(
        "Employee",
        employee_name,
        "reports_to",
    )

    if not reports_to:
        return

    manager_user = frappe.db.get_value(
        "Employee",
        reports_to,
        "user_id",
    )

    add_enabled_user(recipients, manager_user)


def get_assigned_users(task):
    """Read assigned users from Task._assign."""
    assigned = task.get("_assign")

    if isinstance(assigned, str):
        try:
            assigned = json.loads(assigned)
        except (TypeError, ValueError):
            assigned = []

    if not isinstance(assigned, list):
        assigned = []

    return {
        user.strip()
        for user in assigned
        if isinstance(user, str) and user.strip()
    }


def add_enabled_user(recipients, user):
    """Add an enabled ERPNext user to the recipient set."""
    if not user or not isinstance(user, str):
        return

    enabled = frappe.db.get_value("User", user, "enabled")

    if cint(enabled):
        recipients.add(user)


def _send_outlook_email(task, project):
    """Email the Project Lead and the reporting managers of assignees.

    This runs in addition to the in-system Notification Log. Recipients
    are the Project's custom_project_lead and, for every assigned user,
    the Employee.reports_to reporting manager.
    """
    recipients = {}

    _add_email_recipient(recipients, project.get("custom_project_lead"))

    for user in get_assigned_users(task):
        _add_reporting_manager_email(recipients, user)

    if not recipients:
        return

    already_emailed = _already_emailed_addresses(
        task.name, set(recipients.values())
    )

    email_addresses = {
        email
        for email in recipients.values()
        if email not in already_emailed
    }

    if not email_addresses:
        return

    subject = f"New Task Created: {task.name}"
    message = build_email_message(task, project)

    for email in email_addresses:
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
                title=f"Task email notification failed: {task.name}",
                message=frappe.get_traceback(),
            )


def _add_email_recipient(recipients, user):
    """Add an enabled user's email address to the recipient map."""
    if not user or not isinstance(user, str):
        return

    email = frappe.db.get_value(
        "User",
        {"name": user, "enabled": 1},
        "email",
    )

    if not email:
        return

    recipients[user] = email.strip().lower()


def _add_reporting_manager_email(recipients, user):
    """Add the reporting manager (Employee.reports_to) of a user."""
    employee_name = frappe.db.get_value(
        "Employee",
        {"user_id": user, "status": "Active"},
        "name",
    )

    if not employee_name:
        return

    reports_to = frappe.db.get_value(
        "Employee",
        employee_name,
        "reports_to",
    )

    if not reports_to:
        return

    manager_user = frappe.db.get_value(
        "Employee",
        reports_to,
        "user_id",
    )

    _add_email_recipient(recipients, manager_user)


def _already_emailed_addresses(task_name, emails):
    """Return emails that already have a queued email for this Task."""
    if not emails:
        return set()

    queues = frappe.get_all(
        "Email Queue",
        filters={
            "reference_doctype": "Task",
            "reference_name": task_name,
        },
        pluck="name",
    )

    if not queues:
        return set()

    rows = frappe.get_all(
        "Email Queue Recipient",
        filters={
            "parenttype": "Email Queue",
            "parent": ["in", queues],
            "recipient": ["in", list(emails)],
        },
        pluck="recipient",
    )

    return {email.strip().lower() for email in rows if email}


def get_project_manager_user(project):
    """Resolve a Project Manager field to an ERPNext User."""
    meta = frappe.get_meta("Project")

    for fieldname in _project_manager_fields(meta):
        field = meta.get_field(fieldname)

        if not field:
            continue

        value = project.get(fieldname)

        if not value:
            continue

        if field.options == "User":
            return value

        if field.options == "Employee":
            return frappe.db.get_value("Employee", value, "user_id")

        user_exists = frappe.db.exists("User", value)
        if user_exists:
            return value

        employee_user = frappe.db.get_value(
            "Employee",
            value,
            "user_id",
        )

        if employee_user:
            return employee_user

    return None


def _project_manager_fields(meta):
    """Candidate Project fields that may hold the Project Manager."""
    fields = (
        "custom_project_lead",
        "project_manager",
        "custom_project_manager",
        "project_lead",
        "custom_hr_user",
    )

    return [f for f in fields if meta.get_field(f)]


def build_email_message(task, project):
    """Build a professional HTML email with a direct Task link."""

    task_url = get_task_url(task)

    task_name = escape(str(task.name or "-"))
    task_subject = escape(str(task.subject or "-"))
    project_name = escape(str(project.name or "-"))
    project_status = escape(str(project.status or "-"))
    task_status = escape(str(task.status or "-"))
    priority = escape(str(task.get("priority") or "-"))

    expected_end_date = task.get("exp_end_date") or "-"
    expected_end_date = escape(str(expected_end_date))

    rows = [
        ("Task ID", task_name),
        ("Task Name", task_subject),
        ("Project", project_name),
        ("Project Status", project_status),
        ("Task Status", task_status),
        ("Priority", priority),
        ("Expected End Date", expected_end_date),
    ]

    table_rows = "".join(
        f"""
        <tr>
            <td style="padding:10px; border:1px solid #dddddd;
                       background-color:#f7f9fc; font-weight:bold;">
                {label}
            </td>
            <td style="padding:10px; border:1px solid #dddddd;">
                {value}
            </td>
        </tr>
        """
        for label, value in rows
    )

    safe_url = escape(task_url, quote=True)

    return f"""
    <div style="font-family:Arial,Helvetica,sans-serif;
                color:#333333; font-size:14px; line-height:1.6;">

        <p>Dear Project Lead,</p>

        <p>
            A new task has been created in ERPNext.
            Please find the task details below.
        </p>

        <h3 style="color:#24476b;">Task Details</h3>

        <table style="border-collapse:collapse;
                      width:100%; max-width:650px;">
            {table_rows}
        </table>

        <p style="margin-top:25px;">
            <a href="{safe_url}"
               style="background-color:#2490ef;
                      color:#ffffff;
                      padding:11px 22px;
                      text-decoration:none;
                      border-radius:5px;
                      display:inline-block;
                      font-weight:bold;">
                View Task in ERPNext
            </a>
        </p>

        <p>
            If the button does not work, use the following link:
            <br>
            <a href="{safe_url}">{safe_url}</a>
        </p>

        <p>Please review the task details.</p>

        <p>
            Regards,<br>
            <strong>Task Management System</strong><br>
            <span style="color:#777777;">
                Powered by ERPNext
            </span>
        </p>

    </div>
    """
def get_task_url(task):
    """Generate the direct ERPNext Task form URL."""
    return frappe.utils.get_url_to_form("Task", task.name)