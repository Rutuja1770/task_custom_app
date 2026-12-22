app_name = "task_custom_app"
app_title = "Task Custom App"
app_publisher = "Assimilate"
app_description = "Task realted Customization"
app_email = "rutujasangar1770@gmail.com"
app_license = "mit"

after_migrate = [
    "task_custom_app.patches.add_two_fields_External_customer.execute",
    "task_custom_app.patches.add_delayed_by_field.execute",
    "task_custom_app.patches.add_days_field.execute",
    "task_custom_app.patches.add_fields_on_task.execute",
    "task_custom_app.patches.add_project_lead_field.execute",
    "task_custom_app.patches.add_hr_field_on_project.execute",
    "task_custom_app.patches.add_level_1_field_on_user.execute",
    "task_custom_app.patches.backfill_completed_by.execute",
    "task_custom_app.patches.add_activity_log_fields.execute",
    "task_custom_app.patches.add_timesheet_work_description_field.execute",
    "task_custom_app.patches.add_task_work_description_field.execute",
    "task_custom_app.patches.ignore_user_permissions_on_timesheet.execute",
]




doctype_js = {
    "Task": [
        "public/js/task_custom.js",
        "public/js/task.js",
        "public/js/task_progress.js",
        "public/js/task_activity_log.js",
        "public/js/task_project_query.js",
    ],
    "Project": "public/js/project_custom.js"
}

doctype_list_js = {
    "Task": "public/js/list_visibility.js",
    "Project": "public/js/list_visibility.js",
}


permission_query_conditions = {
    "Timesheet": "task_custom_app.integrations.timesheet_permission.timesheet_query",
}

has_permission = {
    "Timesheet": "task_custom_app.integrations.timesheet_permission.timesheet_has_permission",
}


scheduler_events = {
    "daily": [
        "task_custom_app.integrations.task_dates.refresh_all_task_days",
    ],
}


doc_events = {
    "Task": {
        "after_insert": [
            "task_custom_app.integrations.task_notification.on_task_created",
            "task_custom_app.integrations.task_assignment.assign_document_to_creator",
        ],
        "before_save": [
            "task_custom_app.integrations.task_notification.on_task_save",
            "task_custom_app.integrations.task_dates.update_days_and_delay",
        ],
        "on_update": [
            "task_custom_app.integrations.task_status_notification.on_task_status_update",
        ],
    },
    "Project": {
        "after_insert": [
            "task_custom_app.integrations.task_assignment.assign_document_to_creator",
        ],
    },
    "ToDo": {
        "after_insert": [
            "task_custom_app.integrations.task_notification.on_todo_created",
            "task_custom_app.integrations.cross_project_notification.on_todo_created",
        #     "task_custom_app.integrations.project_user_permission.on_todo_created",
        # ],
        ]
        # "on_update": (
        #     "task_custom_app.integrations.project_user_permission.on_todo_updated"
        # ),
        # "on_trash": (
        #     "task_custom_app.integrations.project_user_permission.on_todo_removed"
        # ),
    },
}




# ==========================================
# TASK MANAGEMENT APP - DESKTOP CONFIGURATION
# ==========================================

add_to_apps_screen = [
    {
        "name": "task_custom_app",
        "logo": "/assets/task_custom_app/images/task_management.png",
        "title": "Task Management",
        "route": "/desk/task-management",
        "sequence_id": 30,
    }
]
