frappe.ui.form.on("Task", {
    setup(frm) {
        frm.set_query("project", function () {
            return {
                query: "task_custom_app.integrations.project_query.project_query"
            };
        });
    }
});
     