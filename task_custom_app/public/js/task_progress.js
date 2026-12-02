// Copyright (c) 2026, Assimilate and contributors
// For license information, please see license.txt
//
// Task -> "+ Add Progress Update"
// Opens a single-entry form that captures Subject, Progress Status, Date,
// Activity Type and a 24-hour From/To time with a live Total Hours
// strip, Work Description and a Completed checkbox. Progress Status and
// Activity Type can be created inline. On save it creates or appends a Draft
// Timesheet via a whitelisted app method. No core files are overridden.

frappe.ui.form.on("Task", {
    refresh(frm) {
        if (frm.is_new()) {
            frm.$wrapper.find(".tpu-inline-bar").remove();
            return;
        }

        add_inline_progress_button(frm);
    },
});

function add_inline_progress_button(frm) {
    const field = frm.fields_dict.description;
    const $field = field && field.$wrapper;

    // Avoid duplicates on every refresh.
    frm.$wrapper.find(".tpu-inline-bar").remove();

    if (!$field || !$field.length) {
        return;
    }

    ensure_progress_styles();

    const $bar = $(`
        <div class="tpu-inline-bar">
            <button type="button" class="btn btn-sm btn-primary tpu-inline-btn">
                + ${__("Add Progress Update")}
            </button>
        </div>
    `);

    $bar.find(".tpu-inline-btn").on("click", function () {
        open_progress_update_dialog(frm);
    });

    const $label = $field.find(".control-label").first();
    if ($label.length) {
        $label.after($bar);
    } else {
        $field.prepend($bar);
    }
}

function open_progress_update_dialog(frm) {
    frappe.call({
        method: "task_custom_app.integrations.task_progress.get_progress_context",
        args: { task: frm.doc.name },
        freeze: true,
        freeze_message: __("Loading progress updates..."),
        callback(r) {
            if (!r.message) {
                return;
            }
            build_progress_update_dialog(frm, r.message);
        },
    });
}

function build_progress_update_dialog(frm, ctx) {
    ensure_progress_styles();

    const dialog = new frappe.ui.Dialog({
        title: __("Add Progress Update"),
        size: "large",
        fields: [{ fieldtype: "HTML", fieldname: "body_html" }],
        primary_action_label: __("Save Progress Update"),
        primary_action() {
            save_progress_update(frm, dialog);
        },
        secondary_action_label: __("Cancel"),
        secondary_action() {
            dialog.hide();
        },
    });

    dialog.show();

    const $wrap = dialog.fields_dict.body_html.$wrapper;
    render_progress_form($wrap, ctx);
    setup_description_editor($wrap);

    $wrap.on("input change", ".tpu-time select", function () {
        update_total_hours($wrap);
    });

    $wrap.on("click", ".tpu-add-new", function () {
        add_new_master($wrap, $(this).data("target"));
    });

    update_total_hours($wrap);
}

function render_progress_form($wrap, ctx) {
    const esc = frappe.utils.escape_html;
    const task = ctx.task || {};
    const today = frappe.datetime.get_today();

    const status_options = (ctx.statuses || [])
        .map(function (s) {
            const selected = s === ctx.progress_status ? " selected" : "";
            return `<option value="${esc(s)}"${selected}>${esc(s)}</option>`;
        })
        .join("");

    const activity_options = [
        '<option value="">' + __("Select activity") + "</option>",
    ]
        .concat(
            (ctx.activity_types || []).map(function (a) {
                return `<option value="${esc(a)}">${esc(a)}</option>`;
            })
        )
        .join("");

    const project = task.project_name || task.project || __("No project");
    const subject = task.subject || "";

    $wrap.html(`
        <div class="tpu">
            <div class="tpu-row-2">
                <div class="tpu-field">
                    <label>${__("Task")}</label>
                    <div class="tpu-readonly">${esc(task.name || "")}</div>
                </div>
                <div class="tpu-field">
                    <label>${__("Project")}</label>
                    <div class="tpu-readonly">${esc(project)}</div>
                </div>
            </div>

            <div class="tpu-field">
                <label>${__("Subject")}</label>
                <div class="tpu-readonly">${esc(subject)}</div>
            </div>

            <div class="tpu-row-2">
                <div class="tpu-field">
                    <div class="tpu-label-row">
                        <label>${__("Progress Status")} <span class="tpu-req">*</span></label>
                        <button type="button" class="tpu-add-new" data-target="status">
                            + ${__("New")}
                        </button>
                    </div>
                    <select class="form-control tpu-status">
                        <option value="">${__("Select status")}</option>
                        ${status_options}
                    </select>
                </div>
                <div class="tpu-field">
                    <div class="tpu-label-row">
                        <label>${__("Activity Type")} <span class="tpu-req">*</span></label>
                        <button type="button" class="tpu-add-new" data-target="activity">
                            + ${__("New")}
                        </button>
                    </div>
                    <select class="form-control tpu-activity">${activity_options}</select>
                </div>
            </div>

            <div class="tpu-divider"></div>

            <div class="tpu-row-3">
                <div class="tpu-field">
                    <label>${__("Date")} <span class="tpu-req">*</span></label>
                    <input type="date" class="form-control tpu-date" value="${today}">
                </div>
                <div class="tpu-field">
                    <label>${__("From Time")} <span class="tpu-req">*</span></label>
                    ${time_control_html("from")}
                </div>
                <div class="tpu-field">
                    <label>${__("To Time")} <span class="tpu-req">*</span></label>
                    ${time_control_html("to")}
                </div>
            </div>

            <div class="tpu-total">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none"
                    stroke="#1849d6" stroke-width="2" stroke-linecap="round"
                    stroke-linejoin="round">
                    <circle cx="12" cy="12" r="9"></circle>
                    <path d="M12 7v5l3 2"></path>
                </svg>
                <span>${__("Total Hours")}: <b class="tpu-total-val">0.00</b> hrs</span>
            </div>

            <div class="tpu-field">
                <label>${__("Work Description")}</label>
                <div class="tpu-desc-editor"></div>
            </div>

            <label class="tpu-complete">
                <input type="checkbox" class="tpu-completed">
                <span>${__("Completed")}</span>
            </label>
        </div>
    `);
}

function setup_description_editor($wrap) {
    const $parent = $wrap.find(".tpu-desc-editor");
    if (!$parent.length) {
        return;
    }

    const editor = frappe.ui.form.make_control({
        df: {
            fieldtype: "Text Editor",
            fieldname: "tpu_work_description",
            label: "",
        },
        parent: $parent.get(0),
        render_input: true,
    });

    editor.refresh();
    $wrap.data("desc_editor", editor);
}

function read_description($wrap) {
    const editor = $wrap.data("desc_editor");
    return editor ? editor.get_value() : "";
}

function time_control_html(which) {
    const hour_options = ['<option value="">--</option>']
        .concat(
            Array.from({ length: 24 }, function (_, i) {
                const label = String(i).padStart(2, "0");
                return `<option value="${i}">${label}</option>`;
            })
        )
        .join("");

    const minute_options = Array.from({ length: 60 }, function (_, i) {
        const m = String(i).padStart(2, "0");
        return `<option value="${i}">${m}</option>`;
    }).join("");

    return `
        <div class="tpu-time" data-time="${which}">
            <select class="tpu-hour">${hour_options}</select>
            <span class="tpu-colon">:</span>
            <select class="tpu-min">${minute_options}</select>
        </div>
    `;
}

function read_time($wrap, which) {
    const $time = $wrap.find(`.tpu-time[data-time="${which}"]`);
    const hour = $time.find(".tpu-hour").val();
    const minute = $time.find(".tpu-min").val();

    if (hour === undefined || hour === null || hour === "") {
        return null;
    }

    return {
        hour: parseInt(hour, 10),
        minute: parseInt(minute, 10),
    };
}

function time_in_minutes(parts) {
    if (!parts) {
        return null;
    }

    return parts.hour * 60 + parts.minute;
}

function time_string_24h(parts) {
    return `${String(parts.hour).padStart(2, "0")}:${String(parts.minute).padStart(2, "0")}`;
}

function add_new_master($wrap, kind) {
    const config = {
        status: {
            doctype: "Status",
            title: __("New Progress Status"),
            select: ".tpu-status",
        },
        activity: {
            doctype: "Activity Type",
            title: __("New Activity Type"),
            select: ".tpu-activity",
        },
    }[kind];

    if (!config) {
        return;
    }

    frappe.prompt(
        [
            {
                fieldname: "value",
                fieldtype: "Data",
                label: config.title,
                reqd: 1,
            },
        ],
        function (values) {
            frappe.call({
                method:
                    "task_custom_app.integrations.task_progress.create_master",
                args: {
                    doctype: config.doctype,
                    value: values.value,
                },
                callback(r) {
                    if (!r.message) {
                        return;
                    }

                    const name = r.message;
                    const $select = $wrap.find(config.select);
                    const exists = $select
                        .find("option")
                        .filter(function () {
                            return $(this).val() === name;
                        }).length;

                    if (!exists) {
                        const $option = $("<option></option>")
                            .val(name)
                            .text(name);
                        $select.append($option);
                    }

                    $select.val(name);
                    frappe.show_alert({
                        message: __("Created {0}", [name]),
                        indicator: "green",
                    });
                },
            });
        },
        config.title,
        __("Create")
    );
}

function update_total_hours($wrap) {
    const from = read_time($wrap, "from");
    const to = read_time($wrap, "to");

    let hours = 0;
    if (from && to) {
        const diff = time_in_minutes(to) - time_in_minutes(from);
        if (diff > 0) {
            hours = diff / 60;
        }
    }

    $wrap.find(".tpu-total-val").text(hours.toFixed(2));
}

function collect_progress_form($wrap) {
    return {
        progress_status: $wrap.find(".tpu-status").val(),
        activity_type: $wrap.find(".tpu-activity").val(),
        date: $wrap.find(".tpu-date").val(),
        from: read_time($wrap, "from"),
        to: read_time($wrap, "to"),
        description: read_description($wrap),
        completed: $wrap.find(".tpu-completed").is(":checked") ? 1 : 0,
    };
}

function validate_progress_form(values) {
    if (!values.progress_status) {
        return __("Please select a Progress Status.");
    }
    if (!values.activity_type) {
        return __("Please select an Activity Type.");
    }
    if (!values.date) {
        return __("Please select a Date.");
    }
    if (!values.from) {
        return __("From Time is required.");
    }
    if (!values.to) {
        return __("To Time is required.");
    }
    if (time_in_minutes(values.to) <= time_in_minutes(values.from)) {
        return __("To Time must be after From Time.");
    }
    return null;
}

function save_progress_update(frm, dialog) {
    const $wrap = dialog.fields_dict.body_html.$wrapper;
    const values = collect_progress_form($wrap);

    const error = validate_progress_form(values);
    if (error) {
        frappe.msgprint(error);
        return;
    }

    const hours = (time_in_minutes(values.to) - time_in_minutes(values.from)) / 60;

    const row = {
        activity_type: values.activity_type,
        from_time: `${values.date} ${time_string_24h(values.from)}:00`,
        to_time: `${values.date} ${time_string_24h(values.to)}:00`,
        hours: hours,
        completed: values.completed,
        description: values.description,
    };

    const $btn = dialog.get_primary_btn();
    $btn.prop("disabled", true);

    frappe.call({
        method:
            "task_custom_app.integrations.task_progress.save_progress_update",
        args: {
            task: frm.doc.name,
            progress_status: values.progress_status,
            time_logs: JSON.stringify([row]),
        },
        freeze: true,
        freeze_message: __("Saving progress update..."),
        callback(r) {
            $btn.prop("disabled", false);
            if (!r.message) {
                return;
            }

            dialog.hide();
            frappe.show_alert({
                message: __("Saved to Timesheet {0} ({1} hrs)", [
                    r.message.timesheet,
                    r.message.total_hours,
                ]),
                indicator: "green",
            });
            frm.reload_doc();
        },
        error() {
            $btn.prop("disabled", false);
        },
    });
}

function ensure_progress_styles() {
    if (document.getElementById("tp-progress-styles")) {
        return;
    }

    const css = `
        .tpu { padding: 4px 2px 6px; }
        .tpu-inline-bar {
            display: flex; justify-content: flex-end;
            margin: -2px 0 8px;
        }
        .tpu-row-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 24px; }
        .tpu-row-3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 16px; }
        .tpu-field { margin-bottom: 16px; }
        .tpu-field > label {
            display: block; font-size: 12px; font-weight: 600;
            color: #344054; margin-bottom: 6px;
        }
        .tpu-label-row {
            display: flex; align-items: center; justify-content: space-between;
            margin-bottom: 6px;
        }
        .tpu-label-row > label {
            display: block; font-size: 12px; font-weight: 600;
            color: #344054; margin-bottom: 0;
        }
        .tpu-add-new {
            background: none; border: none; padding: 0; cursor: pointer;
            font-size: 11px; font-weight: 600; color: #3a5bd9;
        }
        .tpu-add-new:hover { text-decoration: underline; }
        .tpu-req { color: #d92d20; }
        .tpu-readonly {
            background: #f2f4f7; border-radius: 8px; padding: 9px 12px;
            font-size: 13px; font-weight: 500; color: #475467;
            min-height: 38px; word-break: break-word;
        }
        .tpu .form-control {
            height: 38px; border-radius: 8px; font-size: 13px;
            border: 1px solid #d0d5dd; box-shadow: none;
        }
        .tpu textarea.form-control { height: auto; resize: vertical; }
        .tpu textarea.tpu-desc { min-height: 130px; }
        .tpu-desc-editor .ql-container { min-height: 130px; }
        .tpu-desc-editor .ql-editor { min-height: 120px; }
        .tpu-divider { border-top: 1px solid #eaecf0; margin: 4px 0 18px; }
        .tpu-time {
            display: grid;
            grid-template-columns: 1fr auto 1fr;
            align-items: center; gap: 2px;
            background: #fbfcfe; border: 1px solid #d0d5dd;
            border-radius: 8px; padding: 0 10px; height: 38px;
        }
        .tpu-time select {
            border: none; background: transparent; box-shadow: none;
            height: 34px; padding: 0 4px; width: 100%;
            font-size: 13px; font-variant-numeric: tabular-nums; color: #344054;
        }
        .tpu-time select:focus { outline: none; }
        .tpu-time .tpu-hour { text-align: right; }
        .tpu-time .tpu-min { text-align: left; }
        .tpu-time .tpu-colon { color: #98a2b3; font-weight: 600; }
        .tpu-total {
            display: flex; align-items: center; gap: 10px;
            background: #eff4ff; border: 1px solid #d1e0ff;
            border-radius: 10px; padding: 10px 14px;
            font-size: 13px; color: #1849d6; margin-bottom: 18px;
        }
        .tpu-total b { font-weight: 700; }
        .tpu-complete {
            display: flex; align-items: center; gap: 8px;
            font-size: 13px; color: #344054; font-weight: 500;
            margin-top: 4px; cursor: pointer;
        }
        .tpu-complete input { width: 16px; height: 16px; margin: 0; }
    `;

    const style = document.createElement("style");
    style.id = "tp-progress-styles";
    style.textContent = css;
    document.head.appendChild(style);
}
