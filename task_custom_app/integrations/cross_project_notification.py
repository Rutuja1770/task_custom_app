
"""Cross-Project Task Assignment Notification.

When a Frappe User is assigned a new Task, notify the Project Leads of
every other project where that same user still has an incomplete Task.

Identity is the Frappe User ID (allocated_to on the ToDo).
Project Leads come from Project.custom_project_lead.
"""

import frappe
from frappe.utils import cint, escape_html, formatdate

ACTIVE_TODO = ["not in", ["Cancelled", "Closed"]]


def on_todo_created(doc, method=None):
    """Queue the cross-project check for a new Task assignment."""

    if getattr(doc, "reference_type", None) != "Task":
        return

    if not getattr(doc, "reference_name", None):
        return

    assigned_user = getattr(doc, "allocated_to", None)

    if not assigned_user:
        return

    if getattr(doc, "status", None) in ("Cancelled", "Closed"):
        return

    frappe.enqueue(
        "task_custom_app.integrations.cross_project_notification"
        ".process_cross_project_notification",
        queue="short",
        enqueue_after_commit=True,
        task_name=doc.reference_name,
        assigned_user=assigned_user,
        assigned_by=getattr(doc, "assigned_by", None),
    )


def process_cross_project_notification(
    task_name, assigned_user, assigned_by=None
):
    """Email each unique Project Lead of the user's other active projects."""

    try:
        task = frappe.get_doc("Task", task_name)
    except frappe.DoesNotExistError:
        return

    if not task.project:
        return

    existing_tasks = _get_existing_tasks(assigned_user, task)

    if not existing_tasks:
        return

    user_details = _get_user_details(assigned_user)

    if not user_details:
        return

    recipients = _get_lead_recipients(existing_tasks)

    if not recipients:
        return

    assigned_by_name = _get_full_name(assigned_by or task.owner)
    user_full_name = user_details.get("full_name") or assigned_user

    subject = (
        "Cross-Project Task Assignment Notification – "
        f"{user_full_name}"
    )

    for lead in recipients.values():
        try:
            frappe.sendmail(
                recipients=[lead.email],
                subject=subject,
                message=_build_message(
                    task=task,
                    assigned_user=assigned_user,
                    user_details=user_details,
                    existing_tasks=lead.tasks,
                    assigned_by=assigned_by_name,
                ),
                reference_doctype="Task",
                reference_name=task.name,
                now=False,
            )

        except Exception:
            frappe.log_error(
                title=f"Cross-project notification failed: {task.name}",
                message=frappe.get_traceback(),
            )


def _get_existing_tasks(assigned_user, new_task):
    """Return the user's other active, incomplete Tasks."""

    todo_rows = frappe.get_all(
        "ToDo",
        filters={
            "allocated_to": assigned_user,
            "reference_type": "Task",
            "status": ACTIVE_TODO,
            "reference_name": ["!=", new_task.name],
        },
        fields=["reference_name", "assigned_by"],
    )

    assigned_by_map = {}

    for todo in todo_rows:
        task_name = todo.get("reference_name")

        if task_name:
            assigned_by_map.setdefault(task_name, todo.get("assigned_by"))

    task_names = set(assigned_by_map)

    if not task_names:
        return []

    tasks = frappe.get_all(
        "Task",
        filters=[
            ["name", "in", list(task_names)],
            ["project", "is", "set"],
            ["project", "!=", new_task.project],
            ["status", "!=", "Completed"],
        ],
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
    )

    _enrich_task_rows(tasks, assigned_by_map, assigned_user)

    return tasks


def _enrich_task_rows(tasks, assigned_by_map, assigned_user):
    """Add project names, assignee and timesheet actual dates."""

    if not tasks:
        return

    project_names = _get_project_names(
        {row.get("project") for row in tasks if row.get("project")}
    )
    timesheet_dates = _get_timesheet_dates(
        {row.get("name") for row in tasks if row.get("name")},
        assigned_user,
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


def _get_timesheet_dates(task_names, assigned_user):
    """Return actual start/end times logged by the user in Timesheets."""

    if not task_names or not assigned_user:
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
              ts.user = %(user)s
              OR ts.owner = %(user)s
              OR ts.employee IN (
                  SELECT name
                  FROM `tabEmployee`
                  WHERE user_id = %(user)s
              )
          )
        GROUP BY tsd.task
        """,
        {"tasks": tuple(task_names), "user": assigned_user},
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
        return escape_html(str(formatdate(value, "dd-MM-yyyy")))
    except Exception:
        return escape_html(str(value))


def _get_lead_recipients(existing_tasks):
    """Group existing Tasks by unique Project Lead email."""

    recipients = {}

    for row in existing_tasks:
        project = row.get("project")

        if not project:
            continue

        lead_user = frappe.db.get_value(
            "Project", project, "custom_project_lead"
        )

        if not lead_user:
            frappe.log_error(
                title=f"Cross-project notification skipped: {project}",
                message=(
                    f"Project {project} has no custom_project_lead configured."
                ),
            )
            continue

        lead = _get_user_details(lead_user)

        if not lead:
            frappe.log_error(
                title=f"Cross-project notification skipped: {project}",
                message=(
                    f"Project Lead {lead_user} for {project} has no "
                    "enabled user with an email address."
                ),
            )
            continue

        key = lead.email.strip().lower()

        if key not in recipients:
            recipients[key] = frappe._dict(
                email=lead.email,
                full_name=lead.full_name,
                tasks=[],
            )

        recipients[key].tasks.append(row)

    return recipients


def _get_user_details(user):
    """Return enabled User details with a non-empty email."""

    if not user:
        return None

    details = frappe.db.get_value(
        "User",
        user,
        ["email", "enabled", "full_name"],
        as_dict=True,
    )

    if not details or not cint(details.get("enabled")):
        return None

    if not details.get("email"):
        return None

    return details


def _get_full_name(user):
    if not user:
        return ""

    return frappe.db.get_value("User", user, "full_name") or user


def _build_message(
    task,
    assigned_user,
    user_details,
    existing_tasks,
    assigned_by,
):
    """Build the professional cross-project Outlook email."""

    user_name = escape_html(
        user_details.get("full_name") or assigned_user
    )

    user_email = escape_html(user_details.get("email") or "")
    assigned_by_raw = assigned_by or "System"
    assigned_by = escape_html(assigned_by_raw)

    def build_table(tasks, include_actual_dates=True):
        """Generate an HTML table containing Task details."""

        rows = ""

        for row in tasks:
            task_name = escape_html(str(row.get("name") or "-"))
            project_id = escape_html(str(row.get("project") or "-"))
            project_name = escape_html(
                str(row.get("project_name") or row.get("project") or "-")
            )
            task_subject = escape_html(
                str(row.get("subject") or row.get("name") or "-")
            )
            status = escape_html(str(row.get("status") or "-"))
            expected_start = _format_date(row.get("exp_start_date"))
            expected_end = _format_date(row.get("exp_end_date"))
            actual_start = _format_date(row.get("actual_start_date"))
            actual_end = _format_date(row.get("actual_end_date"))
            assign_by = escape_html(str(row.get("assign_by") or "-"))

            task_url = escape_html(
                frappe.utils.get_url_to_form("Task", row.get("name"))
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

    existing_table = build_table(existing_tasks, include_actual_dates=True)

    project_name = _get_project_names({task.project}).get(
        task.project
    ) or task.project

    new_task_table = build_table(
        [
            frappe._dict(
                name=task.name,
                project=task.project,
                project_name=project_name,
                subject=task.subject or task.name,
                status=task.status,
                exp_start_date=task.get("exp_start_date"),
                exp_end_date=task.get("exp_end_date"),
                actual_start_date=None,
                actual_end_date=None,
                assign_by=assigned_by_raw,
            )
        ],
        include_actual_dates=False,
    )

    section_heading = """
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

    return f"""
        <div style="
            font-family:Arial,Helvetica,sans-serif;
            font-size:14px;
            color:#333333;
            line-height:1.6;
        ">

            <p>Dear Project Lead,</p>

            <p>
                This is to notify you that
                <b>{user_name} (
                    <a href="mailto:{user_email}">{user_email}</a>
                )</b>, currently assigned to your project,
                has been assigned an additional task under another
                project while their existing task(s) remain incomplete.
            </p>

            {section_heading.format(
                number="1", title="Existing Task Details"
            )}

            <p>
                The following tasks are currently assigned to the
                employee under your project:
            </p>

            {existing_table}

            {section_heading.format(
                number="2", title="New Task Assignment Details"
            )}

            <p>
                The employee has also been assigned the following task
                under another project:
            </p>

            {new_task_table}

            <p>
                Each Task ID above provides direct access to its
                respective task in the Task Management System.
            </p>

            <p>
                This notification is intended to provide visibility into
                cross-project task assignments and help monitor employee
                workload across projects.
            </p>

            <p>
                Please review the assignments and take any necessary action.
            </p>

            <p>
                Regards,<br>
                <b>Task Management System</b><br>
                <i>Automated Notification</i>
            </p>

        </div>
    """

# """Cross-Project Task Assignment Notification.

# When a Frappe User is assigned a new Task, notify the Project Leads of
# every *other* project where that same user still has an incomplete Task.

# Identity is the Frappe User ID (allocated_to on the ToDo); the Employee
# doctype is never used. Project Leads come from Project.custom_project_lead.
# """

# import frappe
# from frappe.utils import cint, escape_html

# ACTIVE_TODO = ["not in", ["Cancelled", "Closed"]]


# def on_todo_created(doc, method=None):
#     """Queue the cross-project check for a new Task assignment."""
#     if getattr(doc, "reference_type", None) != "Task":
#         return

#     if not getattr(doc, "reference_name", None):
#         return

#     assigned_user = getattr(doc, "allocated_to", None)

#     if not assigned_user:
#         return

#     if getattr(doc, "status", None) in ("Cancelled", "Closed"):
#         return

#     frappe.enqueue(
#         "task_custom_app.integrations.cross_project_notification"
#         ".process_cross_project_notification",
#         queue="short",
#         enqueue_after_commit=True,
#         task_name=doc.reference_name,
#         assigned_user=assigned_user,
#         assigned_by=getattr(doc, "assigned_by", None),
#     )


# def process_cross_project_notification(
#     task_name, assigned_user, assigned_by=None
# ):
#     """Email each unique Project Lead of the user's other active projects."""
#     try:
#         task = frappe.get_doc("Task", task_name)
#     except frappe.DoesNotExistError:
#         return

#     if not task.project:
#         return

#     existing_tasks = _get_existing_tasks(assigned_user, task)

#     if not existing_tasks:
#         return

#     user_details = _get_user_details(assigned_user)

#     if not user_details:
#         return

#     recipients = _get_lead_recipients(existing_tasks)

#     if not recipients:
#         return

#     assigned_by_name = _get_full_name(assigned_by or task.owner)
#     user_full_name = user_details.get("full_name") or assigned_user

#     subject = (
#         "Cross-Project Task Assignment Notification – "
#         f"{user_full_name}"
#     )

#     for lead in recipients.values():
#         try:
#             frappe.sendmail(
#                 recipients=[lead.email],
#                 subject=subject,
#                 message=_build_message(
#                     task=task,
#                     assigned_user=assigned_user,
#                     user_details=user_details,
#                     existing_project=lead.project,
#                     existing_status=lead.status,
#                     assigned_by=assigned_by_name,
#                 ),
#                 reference_doctype="Task",
#                 reference_name=task.name,
#                 now=False,
#             )
#         except Exception:
#             frappe.log_error(
#                 title=f"Cross-project notification failed: {task.name}",
#                 message=frappe.get_traceback(),
#             )


# def _get_existing_tasks(assigned_user, new_task):
#     """Return the user's other, not-Completed tasks (with their projects)."""
#     todo_names = frappe.get_all(
#         "ToDo",
#         filters={
#             "allocated_to": assigned_user,
#             "reference_type": "Task",
#             "status": ACTIVE_TODO,
#             "reference_name": ["!=", new_task.name],
#         },
#         pluck="reference_name",
#     )

#     task_names = {name for name in todo_names if name}

#     if not task_names:
#         return []

#     return frappe.get_all(
#         "Task",
#         filters=[
#             ["name", "in", list(task_names)],
#             ["project", "is", "set"],
#             ["project", "!=", new_task.project],
#             ["status", "!=", "Completed"],
#         ],
#         fields=["name", "project", "status", "subject"],
#         order_by="modified desc",
#     )


# def _get_lead_recipients(existing_tasks):
#     """Map each qualifying project to its Project Lead (one email per lead)."""
#     recipients = {}
#     seen_projects = set()

#     for row in existing_tasks:
#         project = row.get("project")

#         if not project or project in seen_projects:
#             continue

#         seen_projects.add(project)

#         lead_user = frappe.db.get_value(
#             "Project", project, "custom_project_lead"
#         )

#         if not lead_user:
#             frappe.log_error(
#                 title=f"Cross-project notification skipped: {project}",
#                 message=(
#                     f"Project {project} has no custom_project_lead configured."
#                 ),
#             )
#             continue

#         lead = _get_user_details(lead_user)

#         if not lead:
#             frappe.log_error(
#                 title=f"Cross-project notification skipped: {project}",
#                 message=(
#                     f"Project Lead {lead_user} for {project} has no "
#                     "enabled user with an email address."
#                 ),
#             )
#             continue

#         key = (lead.email or "").strip().lower()

#         if not key or key in recipients:
#             continue

#         recipients[key] = frappe._dict(
#             email=lead.email,
#             full_name=lead.full_name,
#             project=project,
#             status=row.get("status"),
#         )

#     return recipients


# def _get_user_details(user):
#     """Return enabled User details with a non-empty email, else None."""
#     if not user:
#         return None

#     details = frappe.db.get_value(
#         "User",
#         user,
#         ["email", "enabled", "full_name"],
#         as_dict=True,
#     )

#     if not details or not cint(details.get("enabled")):
#         return None

#     if not details.get("email"):
#         return None

#     return details


# def _get_full_name(user):
#     if not user:
#         return ""

#     return frappe.db.get_value("User", user, "full_name") or user



# def _build_message(
#     task,
#     assigned_user,
#     user_details,
#     existing_project,
#     existing_status,
#     assigned_by,
# ):
#     """Build the professional cross-project Outlook email."""

#     user_name = escape_html(
#         user_details.get("full_name") or assigned_user
#     )
#     user_email = escape_html(user_details.get("email") or "")
#     existing_project = escape_html(existing_project or "")
#     existing_status = escape_html(existing_status or "")
#     assigned_by = escape_html(assigned_by or "")
#     new_project = escape_html(task.project or "")
#     task_id = escape_html(task.name or "")
#     task_description = escape_html(task.subject or task.name or "")
#     task_status = escape_html(task.status or "")

#     return f"""
#     <div style="font-family:Arial,Helvetica,sans-serif;
#                 font-size:14px;color:#333333;line-height:1.6;">

#         <p>Dear Project Lead,</p>

#         <p>
#             This is to inform you that
#             <b>{user_name} ({user_email})</b>, who is currently
#             assigned to your project, has received an additional
#             task under another project while their existing task
#             remains incomplete.
#         </p>

#         <p>
#             Please find the assignment details below for your reference.
#         </p>

#         <p><b>1. Existing Task Details</b></p>

#         <p>
#             The following task is currently assigned to the user
#             under your project:
#         </p>

#         <table style="width:100%;border-collapse:collapse;margin-bottom:20px;">
#             <thead>
#                 <tr style="background-color:#eaf0f6;">
#                     <th style="border:1px solid #cccccc;padding:10px;">Task ID</th>
#                     <th style="border:1px solid #cccccc;padding:10px;">Project ID</th>
#                     <th style="border:1px solid #cccccc;padding:10px;">Task Description</th>
#                     <th style="border:1px solid #cccccc;padding:10px;">Task Status</th>
#                 </tr>
#             </thead>
#             <tbody>
#                 <tr>
#                     <td style="border:1px solid #cccccc;padding:10px;">
#                         {escape_html(existing_project)}
#                     </td>
#                     <td style="border:1px solid #cccccc;padding:10px;">
#                         {existing_project}
#                     </td>
#                     <td style="border:1px solid #cccccc;padding:10px;">
#                         Existing task description
#                     </td>
#                     <td style="border:1px solid #cccccc;padding:10px;">
#                         {existing_status}
#                     </td>
#                 </tr>
#             </tbody>
#         </table>

#         <p><b>2. New Task Assignment Details</b></p>

#         <p>
#             The user has also been assigned the following task
#             under another project:
#         </p>

#         <table style="width:100%;border-collapse:collapse;margin-bottom:20px;">
#             <thead>
#                 <tr style="background-color:#eaf0f6;">
#                     <th style="border:1px solid #cccccc;padding:10px;">Task ID</th>
#                     <th style="border:1px solid #cccccc;padding:10px;">Project ID</th>
#                     <th style="border:1px solid #cccccc;padding:10px;">Task Description</th>
#                     <th style="border:1px solid #cccccc;padding:10px;">Task Status</th>
#                 </tr>
#             </thead>
#             <tbody>
#                 <tr>
#                     <td style="border:1px solid #cccccc;padding:10px;">
#                         {task_id}
#                     </td>
#                     <td style="border:1px solid #cccccc;padding:10px;">
#                         {new_project}
#                     </td>
#                     <td style="border:1px solid #cccccc;padding:10px;">
#                         {task_description}
#                     </td>
#                     <td style="border:1px solid #cccccc;padding:10px;">
#                         {task_status}
#                     </td>
#                 </tr>
#             </tbody>
#         </table>

#         <p><b>Assigned By:</b> {assigned_by}</p>

#         <p>
#             This notification is intended to keep you informed about
#             additional task assignments made to users who are already
#             working on your project. It helps maintain visibility into
#             task allocation and workload distribution across projects.
#         </p>

#         <p>
#             Please review the assignments and take any necessary action
#             to ensure effective workload management.
#         </p>

#         <p>
#             Regards,<br>
#             <b>Task Management System</b><br>
#             <i>Automated Notification</i>
#         </p>

#     </div>
#  """

