import frappe


def execute():
    # Clean up fields added by earlier iterations: the separate tab and the
    # Details-tab section. The work log is rendered in the form sidebar now.
    _delete_field("Task", "custom_activity_log_tab")
    _delete_field("Task", "custom_activity_log_html")
    _delete_field("Task", "custom_activity_log_section")

    # Store the progress status captured with each time log so the
    # activity log can show "Status" per progress update.
    _upsert_fields(
        "Timesheet Detail",
        [
            {
                "fieldname": "custom_progress_status",
                "fieldtype": "Data",
                "label": "Progress Status",
                "insert_after": "description",
                "read_only": 1,
                "no_copy": 1,
            },
        ],
    )

    frappe.clear_cache()


def _delete_field(doctype, fieldname):
    name = frappe.db.get_value(
        "Custom Field", {"dt": doctype, "fieldname": fieldname}, "name"
    )
    if name:
        frappe.delete_doc(
            "Custom Field", name, ignore_permissions=True, force=True
        )


def _upsert_fields(doctype, fields):
    for field in fields:
        fieldname = field["fieldname"]

        existing = frappe.db.get_value(
            "Custom Field",
            {"dt": doctype, "fieldname": fieldname},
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
        else:
            frappe.get_doc(
                {
                    "doctype": "Custom Field",
                    "dt": doctype,
                    **field,
                }
            ).insert(ignore_permissions=True)
