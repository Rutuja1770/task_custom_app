frappe.ui.form.on("Task", {
    refresh(frm) {
        // Only control field visibility during refresh.
        set_customer_visibility(frm);

        // Refresh derived day counters without marking the form dirty.
        calculate_days(frm, true);
        calculate_delay(frm, true);
    },

    status(frm) {
        set_priority_from_status(frm);
        update_action(frm);
        calculate_delay(frm);
    },

    custom_task_status(frm) {
        mark_completed_when_closed(frm);
    },

    project(frm) {
        set_customer_field(frm);
    },

    custom_task_priority(frm) {
        update_action(frm);
        calculate_delay(frm);
    },

    exp_start_date(frm) {
        calculate_days(frm);
    },

    exp_end_date(frm) {
        calculate_delay(frm);
    }
});

// ====================================
// Safe Derived Field Update
// ====================================

function set_derived_value(frm, fieldname, value, skip_dirty_trigger = false) {
    const current = frm.doc[fieldname];

    const current_value = current == null ? "" : String(current);
    const new_value = value == null ? "" : String(value);

    if (current_value === new_value) {
        return Promise.resolve();
    }

    return frm.set_value(fieldname, value, null, skip_dirty_trigger);
}

// ====================================
// Priority from Task Status
// ====================================

function set_priority_from_status(frm) {
    if (frm.doc.status === "Completed") {
        return set_derived_value(
            frm,
            "custom_task_priority",
            "Completed"
        );
    }
}

// ====================================
// Auto-complete Task when Progress Status = Closed
// ====================================

function mark_completed_when_closed(frm) {
    const value = (frm.doc.custom_task_status || "")
        .trim()
        .toLowerCase();

    if (value === "closed" && frm.doc.status !== "Completed") {
        return set_derived_value(
            frm,
            "status",
            "Completed"
        );
    }
}

// ====================================
// Customer from External Project
// ====================================

function set_customer_visibility(frm) {
    if (!frm.doc.project) {
        frm.toggle_display("custom_customer", false);
        return;
    }

    frappe.db.get_value(
        "Project",
        frm.doc.project,
        ["project_type"]
    ).then((r) => {
        if (!r || !r.message) {
            frm.toggle_display("custom_customer", false);
            return;
        }

        frm.toggle_display(
            "custom_customer",
            r.message.project_type === "External"
        );
    });
}

function set_customer_field(frm) {
    if (!frm.doc.project) {
        frm.toggle_display("custom_customer", false);

        return set_derived_value(
            frm,
            "custom_customer",
            ""
        );
    }

    frappe.db.get_value(
        "Project",
        frm.doc.project,
        ["project_type", "customer"]
    ).then((r) => {
        if (!r || !r.message) {
            frm.toggle_display("custom_customer", false);
            return;
        }

        const project = r.message;

        if (project.project_type === "External") {
            frm.toggle_display("custom_customer", true);

            set_derived_value(
                frm,
                "custom_customer",
                project.customer || ""
            );
        } else {
            frm.toggle_display("custom_customer", false);

            set_derived_value(
                frm,
                "custom_customer",
                ""
            );
        }
    });
}


// ====================================
// Action from Task Priority
// ====================================

function update_action(frm) {
    const action_map = {
        "Completed": "Bravo!!",
        "Important-Urgent": "Do it First",
        "Important-Not Urgent": "Schedule it",
        "Not Important-Urgent": "Delegate it",
        "Not Important-Not Urgent": "Hold/Delete"
    };

    return set_derived_value(
        frm,
        "custom_action",
        action_map[frm.doc.custom_task_priority] || ""
    );
}



function get_calendar_date_diff(date1, date2) {
    if (!date1 || !date2) {
        return 0;
    }

    // Use only the YYYY-MM-DD part, ignoring time.
    const firstDate = String(date1).split(" ")[0];
    const secondDate = String(date2).split(" ")[0];

    const [y1, m1, d1] = firstDate.split("-").map(Number);
    const [y2, m2, d2] = secondDate.split("-").map(Number);

    const first = Date.UTC(y1, m1 - 1, d1);
    const second = Date.UTC(y2, m2 - 1, d2);

    return Math.round((first - second) / 86400000);
}


// ====================================
// Days = Today - Expected Start Date
// ====================================

function calculate_days(frm, skip_dirty_trigger = false) {
    if (!frm.doc.exp_start_date) {
        return set_derived_value(frm, "custom_days", 0, skip_dirty_trigger);
    }

    const today = frappe.datetime.get_today();

    const days = get_calendar_date_diff(
        today,
        frm.doc.exp_start_date
    );

    return set_derived_value(
        frm,
        "custom_days",
        Math.max(0, days),
        skip_dirty_trigger
    );
}

// ====================================
// Delayed By = Today - Expected End Date
// ====================================

function calculate_delay(frm, skip_dirty_trigger = false) {
    if (
        frm.doc.status === "Completed" ||
        !frm.doc.exp_end_date
    ) {
        return set_derived_value(
            frm,
            "custom_delayed_by",
            0,
            skip_dirty_trigger
        );
    }

    const today = frappe.datetime.get_today();

    const delay = get_calendar_date_diff(
        today,
        frm.doc.exp_end_date
    );

    return set_derived_value(
        frm,
        "custom_delayed_by",
        Math.max(0, delay),
        skip_dirty_trigger
    );
}


// ====================================
// Assignment Timeline Conflict Warning
// ====================================
// When a user is newly assigned to this Task, check whether that user
// already has another task assigned whose exp_start_date..exp_end_date
// overlaps THIS task's timeline. Shows a message with the already
// assigned task's subject — assignment is never blocked and the
// existing exp_start_date / exp_end_date logic is untouched.

function check_assignment_timeline_conflict(frm, new_users) {
    try {
        const start = frm.doc.exp_start_date;
        const end = frm.doc.exp_end_date;

        if (!start || !end || !frm.doc.name || !new_users.length) {
            return;
        }

        frappe.db
            .get_list("Task", {
                filters: {
                    name: ["!=", frm.doc.name],
                    exp_start_date: ["<=", end],
                    exp_end_date: [">=", start]
                },
                or_filters: new_users.map(function (user) {
                    return ["_assign", "like", "%" + user + "%"];
                }),
                fields: [
                    "name",
                    "subject",
                    "exp_start_date",
                    "exp_end_date",
                    "_assign"
                ],
                limit: 100
            })
            .then(function (rows) {
                const lines = [];

                (rows || []).forEach(function (row) {
                    let assigned = [];

                    try {
                        assigned = JSON.parse(row._assign || "[]");
                    } catch (e) {
                        assigned = [];
                    }

                    if (!Array.isArray(assigned)) {
                        return;
                    }

                    new_users.forEach(function (user) {
                        if (assigned.indexOf(user) === -1) {
                            return;
                        }

                        const subject = frappe.utils.escape_html(
                            row.subject || row.name
                        );
                        const who = frappe.utils.escape_html(user);
                        const from = frappe.utils.escape_html(
                            format_task_date(row.exp_start_date)
                        );
                        const to = frappe.utils.escape_html(
                            format_task_date(row.exp_end_date)
                        );

                        lines.push(
                            __(
                                '{0} is already assigned to task "{1}" ({2} to {3}) for this timeline.',
                                [who, subject, from, to]
                            )
                        );
                    });
                });

                if (lines.length) {
                    frappe.msgprint({
                        title: __("Already Assigned"),
                        indicator: "orange",
                        message: lines.join("<br>")
                    });
                }
            })
            .catch(function () {
                // Silent — never break the assignment flow.
            });
    } catch (e) {
        console.error("Assignment timeline check failed", e);
    }
}


function format_task_date(value) {
    const raw = (value || "").substring(0, 10);

    if (!raw) {
        return "-";
    }

    try {
        return frappe.datetime.str_to_user(raw) || raw;
    } catch (e) {
        return raw;
    }
}


// Wrap the form sidebar assignment renderer once. We diff the assignee
// list between renders: the first render is only a baseline (no warning
// on form load); later renders warn for newly added users only.
function patch_assign_render_for_timeline_check() {
    const proto =
        frappe.ui.form.AssignTo && frappe.ui.form.AssignTo.prototype;

    if (!proto || proto.__timeline_conflict_patched) {
        return;
    }

    const original_render = proto.render;

    proto.render = function (assignments) {
        original_render.apply(this, arguments);

        try {
            if (!this.frm || this.frm.doctype !== "Task") {
                return;
            }

            const current = (assignments || [])
                .map(function (item) {
                    return typeof item === "string" ? item : item.owner;
                })
                .filter(Boolean);

            const previous = this.__timeline_seen_assignees;

            if (!Array.isArray(previous)) {
                this.__timeline_seen_assignees = current;
                return;
            }

            const added = current.filter(function (user) {
                return previous.indexOf(user) === -1;
            });

            this.__timeline_seen_assignees = current;

            if (added.length) {
                check_assignment_timeline_conflict(this.frm, added);
            }
        } catch (e) {
            console.error("Timeline assignment check failed", e);
        }
    };

    proto.__timeline_conflict_patched = true;
}

// Patch as soon as this doctype script loads; onload is a safe fallback.
patch_assign_render_for_timeline_check();

frappe.ui.form.on("Task", {
    onload: function () {
        patch_assign_render_for_timeline_check();
    }
});


// ====================================
// Task "Add to ToDo" behavior
// ====================================
// - First open after a Task is created: check "Assign to me", pre-fill the
//   current user and auto-submit the Add action.
// - Later opens: the checkbox reflects whether the current user is actually
//   assigned, so unchecking/removing stays removed and is not re-checked.
// - Unchecking on an open dialog removes the current user's assignment.
// Implemented by extending the existing dialog methods only (no core file
// is overridden).

function is_task_assign_dialog(dialog) {
    return (
        dialog.doctype === "Task" ||
        (dialog.frm && dialog.frm.doctype === "Task")
    );
}

function is_current_user_assigned(frm) {
    try {
        const docinfo = frm && frm.get_docinfo ? frm.get_docinfo() : null;
        const rows = (docinfo && docinfo.assignments) || [];

        return rows.some(function (row) {
            const owner = typeof row === "string" ? row : row && row.owner;
            return owner === frappe.session.user;
        });
    } catch (e) {
        return false;
    }
}

function set_assign_dialog_values(dialog, checked) {
    if (!dialog) {
        return;
    }

    const assign_to_me = dialog.get_field("assign_to_me");
    const assign_to = dialog.get_field("assign_to");

    if (assign_to_me && assign_to_me.set_input) {
        assign_to_me.set_input(checked ? 1 : 0);
    }

    if (assign_to && assign_to.set_input) {
        assign_to.set_input(checked ? [frappe.session.user] : []);
    }
}

function sync_assign_to_required(dialog) {
    if (!dialog || !dialog.dialog) {
        return;
    }

    const checked = dialog.dialog.get_value("assign_to_me");
    dialog.dialog.set_df_property("assign_to", "reqd", checked ? 1 : 0);
}

function remove_self_assignment(dialog) {
    if (!dialog || !dialog.doctype || !dialog.docname) {
        return Promise.resolve([]);
    }

    return frappe
        .xcall("frappe.desk.form.assign_to.remove", {
            doctype: dialog.doctype,
            name: dialog.docname,
            assign_to: frappe.session.user
        })
        .then(function (assignments) {
            if (dialog.frm && dialog.frm.assign_to) {
                dialog.frm.assign_to.render(assignments);
            }
            return assignments;
        })
        .catch(function () {
            return [];
        });
}

function patch_assign_to_dialog_uncheck_removes_self() {
    const proto =
        frappe.ui.form.AssignToDialog &&
        frappe.ui.form.AssignToDialog.prototype;

    if (!proto || proto.__uncheck_removes_self_patched) {
        return;
    }

    const original_make = proto.make;
    const original_assign_to_me = proto.assign_to_me;

    proto.make = function () {
        original_make.apply(this, arguments);

        try {
            if (!is_task_assign_dialog(this) || !this.dialog) {
                return;
            }

            if (this.dialog.__uncheck_remove_bound) {
                return;
            }

            this.dialog.__uncheck_remove_bound = true;

            const me = this;
            const original_primary = this.dialog.primary_action;

            if (typeof original_primary !== "function") {
                return;
            }

            this.dialog.set_primary_action(
                this.dialog.primary_action_label || __("Add"),
                function () {
                    const ctx = this;
                    const args = arguments;

                    if (me.dialog.get_value("assign_to_me")) {
                        return original_primary.apply(ctx, args);
                    }

                    // The checkbox is unchecked: drop the current user's
                    // assignment (if any), then add the selected users.
                    return remove_self_assignment(me).then(function () {
                        return original_primary.apply(ctx, args);
                    });
                }
            );
        } catch (e) {
            console.error("Task uncheck self-remove patch failed", e);
        }
    };

    proto.assign_to_me = function () {
        const result = original_assign_to_me.apply(this, arguments);

        try {
            if (!is_task_assign_dialog(this) || !this.dialog) {
                return result;
            }

            sync_assign_to_required(this);

            // Remove immediately when the user unchecks, but only while the
            // dialog is actually open (avoids running during initialisation).
            if (
                this.dialog.display &&
                !this.dialog.get_value("assign_to_me") &&
                this.doctype &&
                this.docname
            ) {
                remove_self_assignment(this);
            }
        } catch (e) {
            console.error("Task uncheck self-remove failed", e);
        }

        return result;
    };

    proto.__uncheck_removes_self_patched = true;
}

// ====================================
// Auto-submit Add on first open after creation
// ====================================
// When a Task is created from the form, remember it on the form instance.
// The first time the "Add to ToDo" dialog is opened for that Task, the
// Add button is triggered automatically (self-assign). Later opens stay
// manual so the user can uncheck or assign other users.

function patch_assign_to_dialog_auto_submit_for_new_task() {
    const proto =
        frappe.ui.form.AssignToDialog &&
        frappe.ui.form.AssignToDialog.prototype;

    if (!proto || proto.__auto_submit_new_task_patched) {
        return;
    }

    const original_make = proto.make;

    proto.make = function () {
        original_make.apply(this, arguments);

        try {
            if (!is_task_assign_dialog(this) || !this.dialog) {
                return;
            }

            if (this.dialog.__auto_submit_new_task_bound) {
                return;
            }

            this.dialog.__auto_submit_new_task_bound = true;

            const me = this;

            me.dialog.$wrapper.on("shown.bs.modal", function () {
                try {
                    if (!me.frm || !me.docname) {
                        return;
                    }

                    const pending =
                        me.frm.__auto_assign_pending === me.docname;

                    if (pending) {
                        me.frm.__auto_assign_pending = null;
                        set_assign_dialog_values(me.dialog, true);
                    } else {
                        set_assign_dialog_values(
                            me.dialog,
                            is_current_user_assigned(me.frm)
                        );
                    }

                    sync_assign_to_required(me);

                    if (!pending) {
                        return;
                    }

                    if (!me.dialog.get_value("assign_to_me")) {
                        return;
                    }

                    const assignees = me.dialog.get_value("assign_to") || [];
                    if (
                        assignees.length !== 1 ||
                        assignees[0] !== frappe.session.user
                    ) {
                        return;
                    }

                    frappe.db
                        .get_list("ToDo", {
                            filters: {
                                reference_type: "Task",
                                reference_name: me.docname,
                                allocated_to: frappe.session.user,
                                status: ["not in", ["Cancelled", "Closed"]]
                            },
                            fields: ["name"],
                            limit: 1
                        })
                        .then(function (rows) {
                            if (!me.dialog || !me.dialog.display) {
                                return;
                            }

                            if (!me.dialog.get_value("assign_to_me")) {
                                return;
                            }

                            const current =
                                me.dialog.get_value("assign_to") || [];
                            if (
                                current.length !== 1 ||
                                current[0] !== frappe.session.user
                            ) {
                                return;
                            }

                            if (rows && rows.length) {
                                // Already auto-assigned on insert; just close
                                // and refresh the sidebar instead of adding a
                                // duplicate ToDo.
                                me.dialog.hide();
                                refresh_assignments_sidebar(me);
                            } else {
                                me.dialog.get_primary_btn().trigger("click");
                            }
                        });
                } catch (e) {
                    console.error("Task auto-submit Add failed", e);
                }
            });
        } catch (e) {
            console.error("Task auto-submit patch failed", e);
        }
    };

    proto.__auto_submit_new_task_patched = true;
}

function refresh_assignments_sidebar(dialog) {
    if (!dialog.doctype || !dialog.docname || !dialog.frm || !dialog.frm.assign_to) {
        return;
    }

    frappe
        .xcall("frappe.desk.form.assign_to.get", {
            doctype: dialog.doctype,
            name: dialog.docname
        })
        .then(function (assignments) {
            if (dialog.frm && dialog.frm.assign_to) {
                dialog.frm.assign_to.render(assignments);
            }
        })
        .catch(function () {
            // Sidebar refresh is best-effort.
        });
}

frappe.ui.form.on("Task", {
    before_save: function (frm) {
        frm.__was_new_for_auto_assign = frm.is_new();
    },

    after_save: function (frm) {
        if (frm.__was_new_for_auto_assign) {
            frm.__was_new_for_auto_assign = false;
            frm.__auto_assign_pending = frm.doc.name;
        }
    }
});

// Patch as soon as this doctype script loads; onload is a safe fallback.
patch_assign_to_dialog_uncheck_removes_self();
patch_assign_to_dialog_auto_submit_for_new_task();

frappe.ui.form.on("Task", {
    onload: function () {
        patch_assign_to_dialog_uncheck_removes_self();
        patch_assign_to_dialog_auto_submit_for_new_task();
    }
});
