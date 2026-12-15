
"""Cross-Project Task Assignment Notification.

When a Frappe User is assigned a new Task, notify the Project Leads of
every other project where that same user still has an incomplete Task.

Identity is the Frappe User ID (allocated_to on the ToDo).
Project Leads come from Project.custom_project_lead.
"""

import frappe
from frappe.utils import cint, escape_html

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

    todo_names = frappe.get_all(
        "ToDo",
        filters={
            "allocated_to": assigned_user,
            "reference_type": "Task",
            "status": ACTIVE_TODO,
            "reference_name": ["!=", new_task.name],
        },
        pluck="reference_name",
    )

    task_names = {name for name in todo_names if name}

    if not task_names:
        return []

    return frappe.get_all(
        "Task",
        filters=[
            ["name", "in", list(task_names)],
            ["project", "is", "set"],
            ["project", "!=", new_task.project],
            ["status", "!=", "Completed"],
        ],
        fields=["name", "project", "status", "subject"],
        order_by="modified desc",
    )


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
    assigned_by = escape_html(assigned_by or "System")

    def build_table(tasks):
        """Generate an HTML table containing Task details."""

        rows = ""

        for row in tasks:
            rows += f"""
                <tr>
                    <td style="border:1px solid #cccccc;padding:8px;">
                        {escape_html(row.get("name") or "")}
                    </td>
                    <td style="border:1px solid #cccccc;padding:8px;">
                        {escape_html(row.get("project") or "")}
                    </td>
                    <td style="border:1px solid #cccccc;padding:8px;">
                        {escape_html(row.get("subject") or row.get("name") or "")}
                    </td>
                    <td style="border:1px solid #cccccc;padding:8px;">
                        {escape_html(row.get("status") or "")}
                    </td>
                </tr>
            """

        return f"""
            <table style="
                width:100%;
                border-collapse:collapse;
                margin:10px 0 20px 0;
                font-family:Arial,Helvetica,sans-serif;
                font-size:13px;
            ">
                <thead>
                    <tr style="background-color:#f0f0f0;">
                        <th style="border:1px solid #cccccc;padding:8px;text-align:left;">
                            Task ID
                        </th>
                        <th style="border:1px solid #cccccc;padding:8px;text-align:left;">
                            Project ID
                        </th>
                        <th style="border:1px solid #cccccc;padding:8px;text-align:left;">
                            Task Name
                        </th>
                        <th style="border:1px solid #cccccc;padding:8px;text-align:left;">
                            Status
                        </th>
                    </tr>
                </thead>
                <tbody>
                    {rows}
                </tbody>
            </table>
        """

    existing_table = build_table(existing_tasks)

    new_task_table = build_table([
        frappe._dict(
            name=task.name,
            project=task.project,
            subject=task.subject or task.name,
            status=task.status,
        )
    ])

    return f"""
        <div style="
            font-family:Arial,Helvetica,sans-serif;
            font-size:14px;
            color:#333333;
            line-height:1.6;
        ">

            <p>Dear Project Lead,</p>

            <p>
                Please be informed that
                <b>{user_name} (
                    <a href="mailto:{user_email}">{user_email}</a>
                )</b>, currently assigned to your project,
                has received an additional task under another
                project while the existing task remains incomplete.
            </p>

            <p><b>1. Existing Task Details</b></p>

            {existing_table}

            <p><b>2. New Task Assignment Details</b></p>

            {new_task_table}

            <p>
                <b>Assigned By:</b> {assigned_by}
            </p>

            <p>
                This notification is intended to keep you informed
                about cross-project task assignments and support
                effective workload management.
            </p>

            <p>
                Please review the assignments as necessary.
            </p>

            <p>
                Regards,<br>
                <b>Task Management System</b>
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

