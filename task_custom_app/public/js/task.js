// frappe.ui.form.on('Task', {
//     refresh: function(frm) {
//         frm.set_df_property('custom_task_status', 'reqd', 1);
//     },

//     validate: function(frm) {
//         if (!frm.doc.custom_task_status) {
//             frappe.msgprint({
//                 title: __('Missing Field'),
//                 message: __('Task Status is mandatory. Please select a Task Status.'),
//                 indicator: 'red'
//             });

//             frappe.validated = false;
//         }
//     }
// });
frappe.ui.form.on('Task', {
    refresh: function(frm) {

        // Make Custom Task Status mandatory
        frm.set_df_property('custom_task_status', 'reqd', 1);

        // Make Custom Task Priority mandatory
        frm.set_df_property('custom_task_priority', 'reqd', 1);

        // Make standard Task Status read-only
        frm.set_df_property('status', 'read_only', 1);

        // Work Description is filled from "+ Add Progress Update"; keep it read-only.
        frm.set_df_property('custom_work_description', 'read_only', 1);
    },

    validate: function(frm) {

        if (!frm.doc.custom_task_status) {
            frappe.msgprint({
                title: __('Missing Field'),
                message: __('Task Status is mandatory. Please select a Task Status.'),
                indicator: 'red'
            });

            frappe.validated = false;
        }

        if (!frm.doc.custom_task_priority) {
            frappe.msgprint({
                title: __('Missing Field'),
                message: __('Task Priority is mandatory. Please select a Task Priority.'),
                indicator: 'red'
            });

            frappe.validated = false;
        }
    }
});