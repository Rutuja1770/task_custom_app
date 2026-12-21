
import json
from html import escape
import frappe
from frappe.utils import cint, formatdate, today

ACTIVE_TODO = ["not in", ["Cancelled", "Closed"]]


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

    _enqueue_notification(
        doc.reference_name,
        include_assignees=True,
        assigned_user=doc.allocated_to,
        assigned_on=doc.creation,
    )


def _enqueue_notification(
    task_name,
    include_assignees,
    assigned_user=None,
    assigned_on=None,
):
    frappe.enqueue(
        "task_custom_app.integrations.task_notification.process_task_notification",
        queue="short",
        enqueue_after_commit=True,
        task_name=task_name,
        include_assignees=include_assignees,
        assigned_user=assigned_user,
        assigned_on=assigned_on,
    )


def process_task_notification(
    task_name,
    include_assignees=True,
    assigned_user=None,
    assigned_on=None,
):
    """Notify Project Manager, reporting managers and assigned users."""
    try:
        task = frappe.get_doc("Task", task_name)

        if not task.project:
            return

        project = frappe.get_doc("Project", task.project)

        if project.status != "Open":
            return

        _send_outlook_email(
            task,
            project,
            include_assignees=include_assignees,
            assigned_user=assigned_user,
            assigned_on=assigned_on,
        )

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


def _send_outlook_email(
    task,
    project,
    include_assignees=False,
    assigned_user=None,
    assigned_on=None,
):
    """Email the Project Lead and the reporting managers of assignees.

    This runs in addition to the in-system Notification Log. Recipients
    are the Project's custom_project_lead and, for every assigned user,
    the Employee.reports_to reporting manager.
    """
    recipients = {}
    lead_user = project.get("custom_project_lead")
    assigned_users = get_assigned_users(task)

    _add_email_recipient(recipients, lead_user)

    for user in assigned_users:
        _add_reporting_manager_email(recipients, user)

    if not recipients:
        return

    already_emailed = _already_emailed_addresses(
        task.name,
        set(recipients.values()),
        since=task.get("creation"),
    )

    email_addresses = {
        email
        for email in recipients.values()
        if email not in already_emailed
    }

    if include_assignees:
        latest_assignment = assigned_on or _get_latest_assignment_time(
            task.name
        )

        if latest_assignment:
            _add_assignment_recipient(
                task.name,
                recipients,
                lead_user,
                latest_assignment,
                email_addresses,
            )

            manager_user = (
                _get_reporting_manager_user(assigned_user)
                if assigned_user
                else None
            )

            _add_assignment_recipient(
                task.name,
                recipients,
                manager_user,
                latest_assignment,
                email_addresses,
            )

    if not email_addresses:
        return

    recipient_contexts = _get_recipient_contexts(
        recipients, lead_user, assigned_users
    )

    subject = f"New Task Created: {task.name}"
    assigned_by_name = _get_full_name(task.get("owner"))

    for email in email_addresses:
        try:
            context = recipient_contexts.get(email, {})
            roles = []

            if context.get("project_lead"):
                roles.append(("project_lead", set(assigned_users)))

            manager_users = set(context.get("employees") or ())

            if manager_users:
                roles.append(("reporting_manager", manager_users))

            if not roles:
                roles.append(("reporting_manager", set()))

            for recipient_role, employee_users in roles:
                existing_tasks = _get_existing_tasks(
                    employee_users,
                    task,
                    same_project=recipient_role == "project_lead",
                )

                employee_name, employee_email = _get_employee_details(
                    employee_users,
                    fallback_user=task.get("owner"),
                )

                message = build_email_message(
                    task,
                    project,
                    existing_tasks=existing_tasks,
                    recipient_role=recipient_role,
                    assigned_by=assigned_by_name,
                    employee_name=employee_name,
                    employee_email=employee_email,
                )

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


def _get_recipient_contexts(recipients, lead_user, assigned_users):
    """Map each recipient email to their role and related employees."""
    contexts = {}

    if lead_user and lead_user in recipients:
        email = recipients[lead_user]
        contexts.setdefault(
            email, {"project_lead": False, "employees": set()}
        )["project_lead"] = True

    for user in assigned_users:
        manager_user = _get_reporting_manager_user(user)

        if not manager_user or manager_user not in recipients:
            continue

        email = recipients[manager_user]
        context = contexts.setdefault(
            email, {"project_lead": False, "employees": set()}
        )
        context["employees"].add(user)

    return contexts


def _get_reporting_manager_user(user):
    """Resolve the reporting manager's User for an assigned user."""
    employee_name = frappe.db.get_value(
        "Employee",
        {"user_id": user, "status": "Active"},
        "name",
    )

    if not employee_name:
        return None

    reports_to = frappe.db.get_value(
        "Employee",
        employee_name,
        "reports_to",
    )

    if not reports_to:
        return None

    return frappe.db.get_value(
        "Employee",
        reports_to,
        "user_id",
    )


def _get_full_name(user):
    if not user:
        return ""

    return frappe.db.get_value("User", user, "full_name") or user


def _get_employee_details(users, fallback_user=None):
    """Return formatted employee name(s) and email(s) for email content."""
    users = sorted({user for user in (users or ()) if user})

    if not users and fallback_user:
        users = [fallback_user]

    names = []
    emails = []

    for user in users:
        employee_name = frappe.db.get_value(
            "Employee",
            {"user_id": user},
            "employee_name",
        )
        user_row = (
            frappe.db.get_value(
                "User",
                user,
                ["full_name", "email"],
                as_dict=True,
            )
            or {}
        )

        names.append(employee_name or user_row.get("full_name") or user)
        emails.append(user_row.get("email") or user)

    return ", ".join(names), ", ".join(emails)


def _get_project_names(projects):
    """Return a mapping of Project ID to Project Name."""
    projects = {project for project in projects if project}

    if not projects:
        return {}

    rows = frappe.get_all(
        "Project",
        filters={"name": ["in", list(projects)]},
        fields=["name", "project_name"],
        limit_page_length=0,
    )

    return {
        row.get("name"): row.get("project_name") or row.get("name")
        for row in rows
        if row.get("name")
    }


def _get_existing_tasks(users, new_task, same_project=False):
    """Return the employee's other active, incomplete Tasks."""
    users = {user for user in users if user}

    if not users:
        return []

    todo_rows = frappe.get_all(
        "ToDo",
        filters={
            "allocated_to": ["in", list(users)],
            "reference_type": "Task",
            "status": ACTIVE_TODO,
            "reference_name": ["!=", new_task.name],
        },
        fields=["reference_name", "allocated_to", "assigned_by"],
        limit_page_length=0,
    )

    assigned_by_map = {}
    task_users = {}

    for todo in todo_rows:
        task_name = todo.get("reference_name")

        if not task_name:
            continue

        assigned_by_map.setdefault(task_name, todo.get("assigned_by"))
        task_users.setdefault(task_name, set()).add(todo.get("allocated_to"))

    if not assigned_by_map:
        return []

    filters = [
        ["name", "in", list(assigned_by_map)],
        ["project", "is", "set"],
        ["status", "!=", "Completed"],
    ]

    if same_project:
        filters.append(["project", "=", new_task.project])

    tasks = frappe.get_all(
        "Task",
        filters=filters,
        fields=[
            "name",
            "project",
            "status",
            "subject",
            "exp_start_date",
            "exp_end_date",
            "act_start_date",
            "act_end_date",
            "owner",
        ],
        order_by="modified desc",
        limit_page_length=0,
    )

    _enrich_task_rows(tasks, assigned_by_map, task_users)

    return tasks


def _enrich_task_rows(tasks, assigned_by_map, task_users):
    """Add project names, assignee and timesheet actual dates."""
    if not tasks:
        return

    project_names = _get_project_names(
        {row.get("project") for row in tasks if row.get("project")}
    )

    all_users = set()
    for users in task_users.values():
        all_users.update(users)

    timesheet_dates = _get_timesheet_dates(
        {row.get("name") for row in tasks if row.get("name")},
        all_users,
    )

    for row in tasks:
        task_name = row.get("name")
        project = row.get("project")
        dates = timesheet_dates.get(task_name, {})

        row["project_name"] = project_names.get(project) or project or "-"
        row["assign_by"] = _get_full_name(
            assigned_by_map.get(task_name) or row.get("owner")
        )
        row["actual_start_date"] = (
            dates.get("actual_start_date") or row.get("act_start_date")
        )
        row["actual_end_date"] = (
            row.get("act_end_date") or dates.get("actual_end_date")
        )


def _get_timesheet_dates(task_names, users):
    """Return actual start/end times logged by users in Timesheets."""
    if not task_names or not users:
        return {}

    rows = frappe.db.sql(
        """
        SELECT
            tsd.task,
            MIN(COALESCE(tsd.from_time, tsd.creation)) AS actual_start_date,
            MAX(
                COALESCE(tsd.to_time, tsd.from_time, tsd.creation)
            ) AS actual_end_date
        FROM `tabTimesheet Detail` tsd
        INNER JOIN `tabTimesheet` ts ON ts.name = tsd.parent
        WHERE tsd.task IN %(tasks)s
          AND tsd.parenttype = 'Timesheet'
          AND ts.docstatus < 2
          AND (
              ts.user IN %(users)s
              OR ts.owner IN %(users)s
              OR ts.employee IN (
                  SELECT name
                  FROM `tabEmployee`
                  WHERE user_id IN %(users)s
              )
          )
        GROUP BY tsd.task
        """,
        {"tasks": tuple(task_names), "users": tuple(users)},
        as_dict=True,
    )

    return {
        row.get("task"): {
            "actual_start_date": row.get("actual_start_date"),
            "actual_end_date": row.get("actual_end_date"),
        }
        for row in rows
        if row.get("task")
    }


def _format_date(value):
    """Format a date/datetime for the notification table."""
    if not value:
        return "-"

    try:
        return escape(str(formatdate(value, "dd-MM-yyyy")))
    except Exception:
        return escape(str(value))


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


def _add_assignment_recipient(
    task_name,
    recipients,
    user,
    since,
    email_addresses,
):
    """Re-add a lead/manager for a new assignment if not already emailed."""
    if not user or user not in recipients:
        return

    email = recipients[user]

    if email in email_addresses:
        return

    if not _already_emailed_addresses(task_name, {email}, since=since):
        email_addresses.add(email)


def _get_latest_assignment_time(task_name):
    """Return the creation time of the latest active Task assignment."""
    rows = frappe.get_all(
        "ToDo",
        filters={
            "reference_type": "Task",
            "reference_name": task_name,
            "allocated_to": ["is", "set"],
            "status": ACTIVE_TODO,
        },
        fields=["creation"],
        order_by="creation desc",
        limit_page_length=1,
    )

    return rows[0].get("creation") if rows else None


def _already_emailed_addresses(task_name, emails, since=None):
    """Return emails that already have a queued email for this Task."""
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


def _build_task_table(tasks, include_actual_dates=True, empty_message=None):
    """Build the HTML table containing Task details."""
    rows = ""

    for row in tasks or []:
        task_name = escape(str(row.get("name") or "-"))
        project_id = escape(str(row.get("project") or "-"))
        project_name = escape(
            str(row.get("project_name") or row.get("project") or "-")
        )
        task_subject = escape(
            str(row.get("subject") or row.get("name") or "-")
        )
        status = escape(str(row.get("status") or "-"))
        expected_start = _format_date(row.get("exp_start_date"))
        expected_end = _format_date(row.get("exp_end_date"))
        actual_start = _format_date(row.get("actual_start_date"))
        actual_end = _format_date(row.get("actual_end_date"))
        assign_by = escape(str(row.get("assign_by") or "-"))

        task_url = escape(
            str(frappe.utils.get_url_to_form("Task", row.get("name"))),
            quote=True,
        )

        actual_cells = ""

        if include_actual_dates:
            actual_cells = f"""
                <td style="border:1px solid #d9dee7;padding:8px 10px;white-space:nowrap;">
                    {actual_start}
                </td>
                <td style="border:1px solid #d9dee7;padding:8px 10px;white-space:nowrap;">
                    {actual_end}
                </td>
            """

        rows += f"""
            <tr>
                <td style="border:1px solid #d9dee7;padding:8px 10px;white-space:nowrap;">
                    <a href="{task_url}"
                       style="color:#2563eb;text-decoration:underline;">
                        {task_name}
                    </a>
                </td>
                <td style="border:1px solid #d9dee7;padding:8px 10px;white-space:nowrap;">
                    {project_id}
                </td>
                <td style="border:1px solid #d9dee7;padding:8px 10px;">
                    {project_name}
                </td>
                <td style="border:1px solid #d9dee7;padding:8px 10px;">
                    {task_subject}
                </td>
                <td style="border:1px solid #d9dee7;padding:8px 10px;white-space:nowrap;">
                    <span style="display:inline-block;padding:3px 10px;
                                 border-radius:12px;background-color:#dcfce7;
                                 color:#166534;font-weight:600;">
                        {status}
                    </span>
                </td>
                <td style="border:1px solid #d9dee7;padding:8px 10px;white-space:nowrap;">
                    {expected_start}
                </td>
                <td style="border:1px solid #d9dee7;padding:8px 10px;white-space:nowrap;">
                    {expected_end}
                </td>
                {actual_cells}
                <td style="border:1px solid #d9dee7;padding:8px 10px;white-space:nowrap;">
                    {assign_by}
                </td>
            </tr>
        """

    if not tasks:
        colspan = 10 if include_actual_dates else 8
        rows = f"""
            <tr>
                <td colspan="{colspan}"
                    style="border:1px solid #d9dee7;padding:10px;
                           color:#6b7280;">
                    {escape(str(empty_message or "-"))}
                </td>
            </tr>
        """

    actual_headers = ""

    if include_actual_dates:
        actual_headers = """
            <th style="border:1px solid #d9dee7;padding:8px 10px;
                       text-align:left;white-space:nowrap;">
                Actual<br>Start Date
            </th>
            <th style="border:1px solid #d9dee7;padding:8px 10px;
                       text-align:left;white-space:nowrap;">
                Actual<br>End Date
            </th>
        """

    return f"""
        <table style="
            width:100%;
            border-collapse:collapse;
            margin:10px 0 20px 0;
            font-family:Arial,Helvetica,sans-serif;
            font-size:12px;
            color:#111827;
        ">
            <thead>
                <tr style="background-color:#eef2f9;">
                    <th style="border:1px solid #d9dee7;padding:8px 10px;
                               text-align:left;white-space:nowrap;">
                        Task ID
                    </th>
                    <th style="border:1px solid #d9dee7;padding:8px 10px;
                               text-align:left;white-space:nowrap;">
                        Project ID
                    </th>
                    <th style="border:1px solid #d9dee7;padding:8px 10px;
                               text-align:left;">
                        Project Name
                    </th>
                    <th style="border:1px solid #d9dee7;padding:8px 10px;
                               text-align:left;">
                        Task Name
                    </th>
                    <th style="border:1px solid #d9dee7;padding:8px 10px;
                               text-align:left;">
                        Status
                    </th>
                    <th style="border:1px solid #d9dee7;padding:8px 10px;
                               text-align:left;white-space:nowrap;">
                        Expected<br>Start Date
                    </th>
                    <th style="border:1px solid #d9dee7;padding:8px 10px;
                               text-align:left;white-space:nowrap;">
                        Expected<br>End Date
                    </th>
                    {actual_headers}
                    <th style="border:1px solid #d9dee7;padding:8px 10px;
                               text-align:left;white-space:nowrap;">
                        Assigned By
                    </th>
                </tr>
            </thead>
            <tbody>
                {rows}
            </tbody>
        </table>
    """


def _section_heading(number, title):
    """Build a numbered section heading for the notification email."""
    return f"""
        <div style="margin:18px 0 10px 0;font-size:16px;font-weight:700;
                    color:#111827;">
            <span style="display:inline-block;width:24px;height:24px;
                         line-height:24px;border-radius:50%;
                         background-color:#1d6fe2;color:#ffffff;
                         text-align:center;font-size:13px;margin-right:8px;">
                {number}
            </span>
            {title}
        </div>
    """


def build_email_message(
    task,
    project,
    existing_tasks=None,
    recipient_role="project_lead",
    assigned_by=None,
    employee_name=None,
    employee_email=None,
):
    """Build a professional HTML notification email with Task tables."""
    if not employee_name and not employee_email:
        employee_name, employee_email = _get_employee_details(
            [],
            fallback_user=task.get("owner"),
        )

    employee_name = escape(str(employee_name or "-"))
    employee_email = escape(str(employee_email or "-"))

    if recipient_role == "reporting_manager":
        greeting = "Dear Reporting Manager,"
        intro = f"""
        <p>
            A new task has been assigned to
            <b>{employee_name} ({employee_email})</b>.
        </p>

        <p>
            For your reference, below is an overview of the
            employee's existing incomplete tasks across all projects,
            along with the newly assigned task.
        </p>
        """
        existing_intro = (
            "The following tasks are currently assigned to the employee:"
        )
    else:
        greeting = "Dear Project Lead,"
        intro = f"""
        <p>
            A new task has been assigned to
            <b>{employee_name} ({employee_email})</b>
            under your project.
        </p>

        <p>
            Please find below the employee's existing incomplete tasks
            and the details of the newly assigned task.
        </p>
        """
        existing_intro = (
            "The following tasks are currently assigned to the employee "
            "under your project:"
        )

    new_task_row = frappe._dict(
        name=task.name,
        project=task.project,
        project_name=project.get("project_name") or project.name or task.project,
        subject=task.get("subject") or task.name,
        status=task.get("status"),
        exp_start_date=task.get("exp_start_date"),
        exp_end_date=task.get("exp_end_date"),
        assign_by=assigned_by or _get_full_name(task.get("owner")),
    )

    existing_table = _build_task_table(
        existing_tasks or [],
        include_actual_dates=True,
        empty_message="No existing incomplete tasks.",
    )
    new_task_table = _build_task_table(
        [new_task_row],
        include_actual_dates=False,
    )

    return f"""
    <div style="font-family:Arial,Helvetica,sans-serif;
                color:#333333; font-size:14px; line-height:1.6;">

        <p>{greeting}</p>

        {intro}

        {_section_heading("1", "Existing Task Details")}

        <p>{existing_intro}</p>

        {existing_table}

        {_section_heading("2", "New Task Assignment Details")}

        <p>
            The employee has also been assigned the following task:
        </p>

        {new_task_table}

        <p>
            Each Task ID provides direct access to its respective task
            in ERPNext.
        </p>

        <p>
            This notification is intended to provide visibility into the
            employee's workload across projects and support effective
            workload planning.
        </p>

        <p>Please review the assignments as necessary.</p>

        <p>
            Regards,<br>
            <strong>Task Management System</strong><br>
            <em>Automated Notification</em>
        </p>

    </div>
    """


def get_task_url(task):
    """Generate the direct ERPNext Task form URL."""
    return frappe.utils.get_url_to_form("Task", task.name)