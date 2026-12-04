import frappe


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def project_query(doctype, txt, searchfield, start, page_len, filters):
    """Link query for Task.project.

    Administrator and Level 1 users see all projects. Everyone else only
    sees projects they are assigned to: project lead, project HR, project
    user, or projects where the user has assigned tasks.
    """
    user = frappe.session.user

    from task_custom_app.task_custom_app.page.task_management.task_management import (
        is_level_1,
    )

    txt_filters = None

    if txt:
        txt_filters = [
            ["Project", "name", "like", f"%{txt}%"],
            ["Project", "project_name", "like", f"%{txt}%"],
        ]

    if is_level_1(user):
        projects = frappe.get_all(
            "Project",
            filters={},
            or_filters=txt_filters,
            fields=["name", "project_name"],
            order_by="project_name asc",
            limit_start=start,
            limit_page_length=page_len,
        )

        return [
            [project.name, project.project_name or project.name]
            for project in projects
        ]

    project_names = set()

    project_names.update(
        frappe.get_all(
            "Project",
            filters={"custom_project_lead": user},
            pluck="name",
            limit_page_length=0,
        )
    )

    project_names.update(
        frappe.get_all(
            "Project",
            filters={"custom_hr_user": user},
            pluck="name",
            limit_page_length=0,
        )
    )

    project_names.update(
        frappe.get_all(
            "Project User",
            filters={"user": user},
            pluck="parent",
            limit_page_length=0,
        )
    )

    assigned_tasks = frappe.get_all(
        "ToDo",
        filters={
            "allocated_to": user,
            "reference_type": "Task",
            "status": ["!=", "Cancelled"],
        },
        pluck="reference_name",
        limit_page_length=0,
    )

    if assigned_tasks:
        project_names.update(
            frappe.get_all(
                "Task",
                filters={
                    "name": ["in", assigned_tasks],
                    "project": ["!=", ""],
                },
                pluck="project",
                limit_page_length=0,
            )
        )

    if not project_names:
        return []

    projects = frappe.get_all(
        "Project",
        filters={"name": ["in", list(project_names)]},
        or_filters=txt_filters,
        fields=["name", "project_name"],
        order_by="project_name asc",
        limit_start=start,
        limit_page_length=page_len,
    )

    return [
        [project.name, project.project_name or project.name]
        for project in projects
    ]
