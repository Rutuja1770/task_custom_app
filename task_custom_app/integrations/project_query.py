# import frappe

   
# @frappe.whitelist()
# @frappe.validate_and_sanitize_search_inputs
# def project_query(doctype, txt, searchfield, start, page_len, filters):
#     """Link query for Task.project.

#     Only Administrator sees every project. Every other user sees only the
#     projects they are actually assigned to on the Project itself: the
#     Assign feature (Project._assign), project lead, project HR, or the
#     project's Project User table. Task assignments do not add projects.
#     """
#     user = frappe.session.user

#     txt_filters = None

#     if txt:
#         txt_filters = [
#             ["Project", "name", "like", f"%{txt}%"],
#             ["Project", "project_name", "like", f"%{txt}%"],
#         ]

#     if user == "Administrator":
#         projects = frappe.get_all(
#             "Project",
#             filters={},
#             or_filters=txt_filters,
#             fields=["name", "project_name"],
#             order_by="project_name asc",
#             limit_start=start,
#             limit_page_length=page_len,
#         )

#         return [
#             [project.name, project.project_name or project.name]
#             for project in projects
#         ]

#     project_names = set()

#     # Projects assigned to the user through the Assign feature.
#     project_names.update(
#         frappe.get_all(
#             "Project",
#             filters={"_assign": ["like", f'%"{user}"%']},
#             pluck="name",
#             limit_page_length=0,
#         )
#     )

#     project_names.update(
#         frappe.get_all(
#             "Project",
#             filters={"custom_project_lead": user},
#             pluck="name",
#             limit_page_length=0,
#         )
#     )

#     project_names.update(
#         frappe.get_all(
#             "Project",
#             filters={"custom_hr_user": user},
#             pluck="name",
#             limit_page_length=0,
#         )
#     )

#     project_names.update(
#         frappe.get_all(
#             "Project User",
#             filters={"user": user},
#             pluck="parent",
#             limit_page_length=0,
#         )
#     )

#     if not project_names:
#         return []

#     projects = frappe.get_all(
#         "Project",
#         filters={"name": ["in", list(project_names)]},
#         or_filters=txt_filters,
#         fields=["name", "project_name"],
#         order_by="project_name asc",
#         limit_start=start,
#         limit_page_length=page_len,
#     )

#     return [
#         [project.name, project.project_name or project.name]
#         for project in projects
#     ]

import frappe


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def project_query(doctype, txt, searchfield, start, page_len, filters=None):
    """Show only Projects assigned through the Project Assign feature."""

    user = frappe.session.user

    # Administrator can see all Projects
    if user == "Administrator":
        project_filters = {}

    else:
        # Fetch Projects assigned through the standard Assign feature
        assigned_projects = frappe.get_all(
            "Project",
            filters={
                "_assign": ["like", f'%"{user}"%']
            },
            pluck="name",
            limit_page_length=0,
        )

        if not assigned_projects:
            return []

        project_filters = {
            "name": ["in", assigned_projects]
        }

    # Apply search filters
    or_filters = None

    if txt:
        or_filters = [
            ["Project", "name", "like", f"%{txt}%"],
            ["Project", "project_name", "like", f"%{txt}%"],
        ]

    projects = frappe.get_all(
        "Project",
        filters=project_filters,
        or_filters=or_filters,
        fields=["name", "project_name"],
        order_by="project_name asc",
        limit_start=start,
        limit_page_length=page_len,
    )

    return [
        [project.name, project.project_name or project.name]
        for project in projects
    ]
