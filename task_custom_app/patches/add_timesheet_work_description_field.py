import frappe


def execute():
    # The core "description" field on Timesheet Detail is a Small Text field,
    # so inline images from the Task "Add Progress Update" editor are shown as
    # raw HTML. Add a rich-text (read-only) field that renders the same content
    # including images. The core description field is left untouched.
    _upsert_fields(
        "Timesheet Detail",
        [
            {
                "fieldname": "custom_work_description",
                "fieldtype": "Text Editor",
                "label": "Work Description",
                "insert_after": "description",
                "read_only": 1,
                "no_copy": 1,
            },
        ],
    )

    # Backfill existing rows so already logged updates (with images) render too.
    frappe.db.sql(
        """
        UPDATE `tabTimesheet Detail`
        SET custom_work_description = description
        WHERE (custom_work_description IS NULL OR custom_work_description = '')
          AND description IS NOT NULL
          AND description != ''
        """
    )

    frappe.clear_cache()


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
