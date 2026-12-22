import frappe
from frappe.utils import date_diff, getdate, today


def update_days_and_delay(doc, method=None):
    current_date = getdate(today())

    if doc.exp_start_date:
        doc.custom_days = max(
            0, date_diff(current_date, getdate(doc.exp_start_date))
        )
    else:
        doc.custom_days = 0

    if not doc.exp_end_date or doc.status == "Completed":
        doc.custom_delayed_by = 0
    else:
        doc.custom_delayed_by = max(
            0, date_diff(current_date, getdate(doc.exp_end_date))
        )


def refresh_all_task_days():
    frappe.db.sql(
        """
        UPDATE `tabTask`
        SET
            custom_days = CASE
                WHEN exp_start_date IS NULL THEN 0
                ELSE GREATEST(0, DATEDIFF(CURDATE(), DATE(exp_start_date)))
            END,
            custom_delayed_by = CASE
                WHEN exp_end_date IS NULL
                    OR status = 'Completed' THEN 0
                ELSE GREATEST(0, DATEDIFF(CURDATE(), DATE(exp_end_date)))
            END
        """
    )
    frappe.db.commit()
