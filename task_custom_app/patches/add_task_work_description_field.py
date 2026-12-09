import frappe


def execute():
    fieldname = "custom_work_description"
    field = {
        "fieldname": fieldname,
        "fieldtype": "Text Editor",
        "label": "Work Description",
        "insert_after": "description",
        "read_only": 1,
        "no_copy": 1,
    }

    existing = frappe.db.get_value(
        "Custom Field",
        {"dt": "Task", "fieldname": fieldname},
        "name",
    )

    if existing:
        frappe.db.set_value(
            "Custom Field",
            existing,
            {key: value for key, value in field.items() if key != "fieldname"},
        )
    else:
        frappe.get_doc(
            {
                "doctype": "Custom Field",
                "dt": "Task",
                **field,
            }
        ).insert(ignore_permissions=True)

    frappe.clear_cache(doctype="Task")
