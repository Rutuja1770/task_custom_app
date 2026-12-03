import frappe


def execute():
    """Add custom_level_1 (Check) on User.

    When enabled, the user gets unrestricted Task Management dashboard
    access — all tasks, KPIs, projects and employees (same as the
    Task Manager role).
    """

    doctype = "User"

    field = {
        "fieldname": "custom_level_1",
        "fieldtype": "Check",
        "label": "Level 1",
        "insert_after": "username",
        "default": "0",
        "description": (
            "Enable unrestricted access to the Task Management dashboard "
            "(all tasks, KPIs, projects and employees)."
        ),
    }

    fieldname = field["fieldname"]

    existing = frappe.db.get_value(
        "Custom Field",
        {
            "dt": doctype,
            "fieldname": fieldname,
        },
        "name",
    )

    if existing:
        frappe.db.set_value(
            "Custom Field",
            existing,
            {
                key: value
                for key, value in field.items()
                if key != "fieldname"
            },
        )
        print(f"Updated: {fieldname}")

    else:
        frappe.get_doc({
            "doctype": "Custom Field",
            "dt": doctype,
            **field,
        }).insert(ignore_permissions=True)

        print(f"Created: {fieldname}")

    frappe.clear_cache(doctype=doctype)
    print("User Level 1 field updated.")
