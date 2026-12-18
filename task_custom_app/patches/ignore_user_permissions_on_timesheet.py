import frappe


TARGETS = (
    ("Timesheet", "employee"),
    ("Timesheet", "parent_project"),
    ("Timesheet Detail", "project"),
)


def execute():
    """Let Timesheet access be governed by timesheet permission hooks.

    Employee/Project User Permissions would otherwise hide timesheets of
    other employees/projects even when the viewer is their Project Lead.
    """

    for doctype, fieldname in TARGETS:
        existing = frappe.db.get_value(
            "Property Setter",
            {
                "doc_type": doctype,
                "field_name": fieldname,
                "property": "ignore_user_permissions",
            },
            "name",
        )

        if existing:
            frappe.db.set_value(
                "Property Setter", existing, "value", "1"
            )
        else:
            frappe.make_property_setter(
                {
                    "doctype_or_field": "DocField",
                    "doctype": doctype,
                    "fieldname": fieldname,
                    "property": "ignore_user_permissions",
                    "value": "1",
                    "property_type": "Check",
                }
            )

    frappe.clear_cache()
