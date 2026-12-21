import frappe
from frappe.desk.form.assign_to import add as add_assignment

ACTIVE = ["not in", ["Cancelled", "Closed"]]


def assign_document_to_creator(doc, method=None):
    """Assign a newly created document to its creator."""
    user = getattr(doc, "owner", None) or frappe.session.user

    if not user or user == "Guest":
        return

    doctype = doc.doctype
    name = doc.name

    _ensure_assignment(doctype, name, user)

    frappe.db.after_commit.add(
        lambda: _ensure_assignment(doctype, name, user)
    )


def _ensure_assignment(doctype, name, user):
    """Create the creator's ToDo once; safe to call multiple times."""
    try:
        if not frappe.db.exists(doctype, name):
            return

        already_assigned = frappe.db.exists(
            "ToDo",
            {
                "reference_type": doctype,
                "reference_name": name,
                "allocated_to": user,
                "status": ACTIVE,
            },
        )

        if already_assigned:
            return

        add_assignment(
            {
                "doctype": doctype,
                "name": name,
                "assign_to": [user],
                "assigned_by": user,
            },
            # ignore_permissions=True,
        )
    except Exception:
        frappe.log_error(
            title=f"{doctype} auto-assignment failed: {name}",
            message=frappe.get_traceback(),
        )
