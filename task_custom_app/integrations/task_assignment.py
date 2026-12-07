import frappe
from frappe.desk.form.assign_to import add as add_assignment


def assign_document_to_creator(doc, method=None):
    """Assign a newly created document to its creator."""
    user = getattr(doc, "owner", None) or frappe.session.user

    if not user or user == "Guest":
        return

    try:
        add_assignment(
            {
                "doctype": doc.doctype,
                "name": doc.name,
                "assign_to": [user],
                "assigned_by": user,
            },
            ignore_permissions=True,
        )
    except Exception:
        frappe.log_error(
            title=f"{doc.doctype} auto-assignment failed: {doc.name}",
            message=frappe.get_traceback(),
        )
   