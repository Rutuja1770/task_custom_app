# import frappe
# from frappe.core.doctype.user_permission.user_permission import user_permission_exists

# PROJECT = "Project"
# INACTIVE_STATUSES = ("Cancelled", "Closed")


# def _is_project_assignment(todo):
#     return (
#         getattr(todo, "reference_type", None) == PROJECT
#         and bool(getattr(todo, "reference_name", None))
#         and bool(getattr(todo, "allocated_to", None))
#     )


# def _create_user_permission(user, project):
#     """Create a Project-level User Permission for an assigned user."""
#     if not user or user in ("Administrator", "Guest"):
#         return

#     if not frappe.db.exists(PROJECT, project):
#         return

#     if user_permission_exists(user, PROJECT, project):
#         return

#     try:
#         frappe.get_doc(
#             {
#                 "doctype": "User Permission",
#                 "user": user,
#                 "allow": PROJECT,
#                 "for_value": project,
#                 "apply_to_all_doctypes": 1,
#                 "is_default": 0,
#             }
#         ).insert(ignore_permissions=True)
#     except frappe.DuplicateEntryError:
#         pass
#     except Exception:
#         frappe.log_error(
#             title=f"Project User Permission create failed: {project}",
#             message=frappe.get_traceback(),
#         )


# def _delete_user_permission_if_unused(user, project, exclude_todo=None):
#     """Delete the auto-created User Permission when no active assignment remains."""
#     if not user or not project:
#         return

#     filters = {
#         "reference_type": PROJECT,
#         "reference_name": project,
#         "allocated_to": user,
#         "status": ["not in", list(INACTIVE_STATUSES)],
#     }

#     if exclude_todo:
#         filters["name"] = ["!=", exclude_todo]

#     if frappe.db.exists("ToDo", filters):
#         return

#     permissions = frappe.get_all(
#         "User Permission",
#         filters={"user": user, "allow": PROJECT, "for_value": project},
#         fields=["name", "applicable_for"],
#         limit_page_length=0,
#     )

#     for permission in permissions:
#         if permission.applicable_for:
#             continue

#         frappe.delete_doc(
#             "User Permission",
#             permission.name,
#             ignore_permissions=True,
#             force=True,
#         )


# def on_todo_created(doc, method=None):
#     if not _is_project_assignment(doc):
#         return

#     _create_user_permission(doc.allocated_to, doc.reference_name)


# def on_todo_updated(doc, method=None):
#     if not _is_project_assignment(doc):
#         return

#     if doc.status not in INACTIVE_STATUSES:
#         return

#     _delete_user_permission_if_unused(doc.allocated_to, doc.reference_name, doc.name)


# def on_todo_removed(doc, method=None):
#     if not _is_project_assignment(doc):
#         return

#     _delete_user_permission_if_unused(doc.allocated_to, doc.reference_name, doc.name)
