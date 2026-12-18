import frappe


def is_level_1(user=None):
    user = user or frappe.session.user

    if user == "Administrator":
        return True

    try:
        return bool(
            frappe.get_cached_value("User", user, "custom_level_1")
        )
    except Exception:
        return False


def get_managed_projects(user=None):
    """Projects where the user is the Project Lead (Project Manager)."""
    user = user or frappe.session.user

    if not user or user in ("Administrator", "Guest"):
        return []

    return frappe.get_all(
        "Project",
        filters={"custom_project_lead": user},
        pluck="name",
        limit_page_length=0,
    )


def get_user_employee_names(user=None):
    user = user or frappe.session.user

    if not user or user in ("Administrator", "Guest"):
        return []

    return frappe.get_all(
        "Employee",
        filters={"user_id": user},
        pluck="name",
        limit_page_length=0,
    )


def get_reporting_employee_names(user=None):
    """Return the user's Employee and all direct/indirect reports."""
    user = user or frappe.session.user

    if not user or user in ("Administrator", "Guest"):
        return []

    current_employee = frappe.db.get_value(
        "Employee", {"user_id": user}, "name"
    )

    if not current_employee:
        return []

    employees = frappe.get_all(
        "Employee",
        filters={"status": "Active"},
        fields=["name", "reports_to"],
        limit_page_length=0,
    )

    children_by_manager = {}

    for employee in employees:
        if employee.reports_to:
            children_by_manager.setdefault(
                employee.reports_to, []
            ).append(employee.name)

    visible = {current_employee}
    pending = [current_employee]

    while pending:
        manager = pending.pop()

        for child in children_by_manager.get(manager, []):
            if child not in visible:
                visible.add(child)
                pending.append(child)

    return sorted(visible)


def get_visible_employee_names(user=None):
    user = user or frappe.session.user

    return sorted(
        set(get_user_employee_names(user))
        | set(get_reporting_employee_names(user))
    )


def _in_clause(values):
    return ", ".join(frappe.db.escape(value, percent=False) for value in values)


def timesheet_query(user=None, doctype=None):
    """Permission query condition for Timesheet list/report queries."""
    user = user or frappe.session.user

    if is_level_1(user):
        return ""

    user_sql = frappe.db.escape(user, percent=False)
    clauses = [
        f"`tabTimesheet`.`owner` = {user_sql}",
        f"`tabTimesheet`.`user` = {user_sql}",
    ]

    employees = get_visible_employee_names(user)

    if employees:
        clauses.append(
            f"`tabTimesheet`.`employee` IN ({_in_clause(employees)})"
        )

    projects = get_managed_projects(user)

    if projects:
        projects_sql = _in_clause(projects)
        clauses.append(
            f"`tabTimesheet`.`parent_project` IN ({projects_sql})"
        )
        clauses.append(
            "`tabTimesheet`.`name` IN ("
            "SELECT `tabTimesheet Detail`.`parent` "
            "FROM `tabTimesheet Detail` "
            "WHERE `tabTimesheet Detail`.`parenttype` = 'Timesheet' "
            f"AND `tabTimesheet Detail`.`project` IN ({projects_sql})"
            ")"
        )

    return "(" + " OR ".join(clauses) + ")"


def can_access_timesheet(doc, user=None):
    user = user or frappe.session.user

    if is_level_1(user):
        return True

    if not doc:
        return False

    if user in (
        doc.get("owner"),
        doc.get("user"),
    ):
        return True

    employees = get_visible_employee_names(user)

    if doc.get("employee") and doc.get("employee") in employees:
        return True

    projects = set(get_managed_projects(user))

    if not projects:
        return False

    if doc.get("parent_project") in projects:
        return True

    for row in doc.get("time_logs") or []:
        if row.get("project") in projects:
            return True

    return False


def timesheet_has_permission(doc, ptype=None, user=None, debug=False):
    return can_access_timesheet(doc, user=user)
