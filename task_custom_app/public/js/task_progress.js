// Copyright (c) 2026, Assimilate and contributors
// For license information, please see license.txt
//
// Task -> "+ Add Progress Update"
// Opens a dialog with Task/Project/Subject, Progress Status and an editable
// Timesheet-style grid (Activity Type / From / To / Hours). Rows are loaded
// from the Draft Timesheet belonging to the task and are saved back to it.
// No core files are overridden.

frappe.ui.form.on("Task", {
    refresh(frm) {
        if (frm.is_new()) {
            frm.$wrapper.find(".tpu-inline-bar").remove();
            return;
        }

        add_inline_progress_button(frm);
    },
});

let progress_datetime_control_id = 0;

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

    $wrap.on("click", ".tpu-add-row", function () {
        add_grid_row($wrap);
    });

    $wrap.on("change", ".tpu-select-all", function () {
        $wrap.find(".tpu-row-select").prop("checked", this.checked);
        refresh_grid_state($wrap);
    });

    $wrap.on("change", ".tpu-row-select", function () {
        refresh_grid_state($wrap);
    });

    $wrap.on("click", ".tpu-remove-selected", function () {
        $wrap.find(".tpu-row-select:checked").closest(".tpu-grid-row").remove();
        refresh_grid_state($wrap);
    });

    $wrap.on("click", ".tpu-add-new", function () {
        add_new_master($wrap, $(this).data("target"));
    });

    refresh_grid_state($wrap);
}

function render_progress_form($wrap, ctx) {
    const esc = frappe.utils.escape_html;
    const task = ctx.task || {};
    const activity_types = ctx.activity_types || [];

    $wrap.data("activity_types", activity_types);

    const status_options = (ctx.statuses || [])
        .map(function (s) {
            const selected = s === ctx.progress_status ? " selected" : "";
            return `<option value="${esc(s)}"${selected}>${esc(s)}</option>`;
        })
        .join("");

    const project = task.project_name || task.project || __("No project");
    const subject = task.subject || "";
    const timesheet = ctx.timesheet || "";

    const rows_html = (ctx.time_logs || [])
        .map(function (row) {
            return grid_row_html(row, activity_types);
        })
        .join("");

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
                    <label>${__("Timesheet")}</label>
                    <div class="tpu-readonly">${
                        timesheet
                            ? esc(timesheet)
                            : esc(__("New draft will be created on save"))
                    }</div>
                </div>
            </div>

            <div class="tpu-divider"></div>

            <div class="tpu-field tpu-entries">
                <div class="tpu-entries-head">
                    <label>${__("Timesheet Entries")}</label>
                    <div class="tpu-entries-actions">
                        <button type="button" class="tpu-remove-selected" hidden>
                            ${__("Remove Selected")}
                        </button>
                        <button type="button" class="tpu-add-new" data-target="activity">
                            + ${__("New Activity Type")}
                        </button>
                        <span class="tpu-entries-count">0</span>
                    </div>
                </div>
                <div class="tpu-grid-wrap">
                    <table class="tpu-grid">
                        <colgroup>
                            <col style="width: 5%">
                            <col style="width: 6%">
                            <col style="width: 19%">
                            <col style="width: 18%">
                            <col style="width: 18%">
                            <col style="width: 8%">
                            <col style="width: 26%">
                        </colgroup>
                        <thead>
                            <tr>
                                <th class="tpu-select-cell">
                                    <input type="checkbox" class="tpu-select-all"
                                        aria-label="${__("Select all rows")}">
                                </th>
                                <th>${__("No.")}</th>
                                <th>${__("Activity Type")}</th>
                                <th>${__("From Time")}</th>
                                <th>${__("To Time")}</th>
                                <th class="tpu-num">${__("Hrs")}</th>
                                <th>${__("Description")}</th>
                            </tr>
                        </thead>
                        <tbody class="tpu-grid-body">${rows_html}</tbody>
                    </table>
                    <div class="tpu-grid-empty">${__(
                        "No entries yet. Click Add Row to start."
                    )}</div>
                </div>
                <button type="button" class="btn btn-xs btn-default tpu-add-row">
                    + ${__("Add Row")}
                </button>
            </div>

            <div class="tpu-field tpu-work-desc-field">
                <label>${__("Work Description")}</label>
                <div class="tpu-work-description"></div>
            </div>
        </div>
    `);

    setup_work_description_editor($wrap, ctx.work_description);

    $wrap.find(".tpu-grid-row").each(function (index) {
        const $row = $(this);
        initialize_datetime_controls($row, (ctx.time_logs || [])[index] || {});
        update_row_hours($row);
    });
    refresh_grid_state($wrap);
}

function activity_options_html(selected, activity_types) {
    const esc = frappe.utils.escape_html;
    const types = (activity_types || []).slice();

    if (selected && types.indexOf(selected) === -1) {
        types.push(selected);
    }

    const options = ['<option value="">' + __("Select activity") + "</option>"];

    types.forEach(function (type) {
        const is_selected = type === selected ? " selected" : "";
        options.push(
            `<option value="${esc(type)}"${is_selected}>${esc(type)}</option>`
        );
    });

    return options.join("");
}

function grid_row_html(row, activity_types) {
    const esc = frappe.utils.escape_html;
    row = row || {};

    return `<tr class="tpu-grid-row" data-name="${esc(row.name || "")}">
        <td class="tpu-select-cell">
            <input type="checkbox" class="tpu-row-select"
                aria-label="${__("Select row")}">
        </td>
        <td class="tpu-row-number"></td>
        <td>
            <select class="form-control tpu-row-activity">
                ${activity_options_html(row.activity_type || "", activity_types)}
            </select>
        </td>
        <td>
            <div class="tpu-row-from"></div>
        </td>
        <td>
            <div class="tpu-row-to"></div>
        </td>
        <td class="tpu-num">
            <span class="tpu-row-hours">${tpu_hours(row.hours)}</span>
        </td>
        <td>
            <textarea class="form-control tpu-row-description" rows="1"
                placeholder="${__("Description")}">${esc(
                    row.description || ""
                )}</textarea>
        </td>
    </tr>`;
}

function add_grid_row($wrap) {
    const activity_types = $wrap.data("activity_types") || [];
    const $row = $(grid_row_html({}, activity_types));

    $wrap.find(".tpu-grid-body").append($row);
    initialize_datetime_controls($row, {});
    refresh_grid_state($wrap);
}

function initialize_datetime_controls($row, values) {
    const control_id = ++progress_datetime_control_id;

    ["from", "to"].forEach(function (side) {
        const fieldname = `tpu_progress_${control_id}_${side}`;
        const control = frappe.ui.form.make_control({
            df: {
                fieldtype: "Datetime",
                fieldname: fieldname,
                label: "",
                hide_timezone: true,
                onchange: function () {
                    update_row_hours($row);
                },
            },
            parent: $row.find(`.tpu-row-${side}`).get(0),
            render_input: true,
        });

        $row.data(`${side}_datetime_control`, control);
        control.set_value(values[`${side}_time`] || "");
    });
}

function get_progress_datetime($row, side) {
    const control = $row.data(`${side}_datetime_control`);
    return control ? control.get_value() : "";
}

function setup_work_description_editor($wrap, value) {
    const $parent = $wrap.find(".tpu-work-description");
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
    editor.set_value(value || "");
    $wrap.data("work_description_editor", editor);
}

function read_work_description($wrap) {
    const editor = $wrap.data("work_description_editor");
    return editor ? editor.get_value() || "" : "";
}

function refresh_grid_state($wrap) {
    const $rows = $wrap.find(".tpu-grid-row");
    const count = $rows.length;

    $rows.each(function (index) {
        $(this).find(".tpu-row-number").text(index + 1);
    });

    const selected = $rows.find(".tpu-row-select:checked").length;
    $wrap.find(".tpu-select-all")
        .prop("checked", count > 0 && selected === count)
        .prop("indeterminate", selected > 0 && selected < count);
    $wrap.find(".tpu-remove-selected").prop("hidden", selected === 0);
    $wrap.find(".tpu-entries-count").text(count);
    $wrap.find(".tpu-grid-empty").toggle(count === 0);
}

function to_db_datetime(value) {
    if (!value) {
        return "";
    }

    if (value.length === 16) {
        return value.replace("T", " ") + ":00";
    }

    if (value.length === 10) {
        return value + " 00:00:00";
    }

    return value.replace("T", " ");
}

function row_hours(from_value, to_value) {
    if (!from_value || !to_value) {
        return 0;
    }

    const from = new Date(String(from_value).replace(" ", "T"));
    const to = new Date(String(to_value).replace(" ", "T"));

    if (isNaN(from.getTime()) || isNaN(to.getTime())) {
        return 0;
    }

    const diff = (to.getTime() - from.getTime()) / 3600000;
    return diff > 0 ? diff : 0;
}

function tpu_hours(value) {
    const num = Number(value) || 0;
    return num % 1 === 0 ? String(num) : num.toFixed(2);
}

function update_row_hours($row) {
    const from = get_progress_datetime($row, "from");
    const to = get_progress_datetime($row, "to");
    $row.find(".tpu-row-hours").text(tpu_hours(row_hours(from, to)));
}

function add_new_master($wrap, kind) {
    const config = {
        status: {
            doctype: "Status",
            title: __("New Progress Status"),
        },
        activity: {
            doctype: "Activity Type",
            title: __("New Activity Type"),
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

                    if (kind === "activity") {
                        add_activity_option($wrap, name);
                    } else {
                        const $select = $wrap.find(".tpu-status");
                        const exists = $select
                            .find("option")
                            .filter(function () {
                                return $(this).val() === name;
                            }).length;

                        if (!exists) {
                            $select.append(
                                $("<option></option>").val(name).text(name)
                            );
                        }

                        $select.val(name);
                    }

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

function add_activity_option($wrap, name) {
    const activity_types = ($wrap.data("activity_types") || []).slice();
    if (activity_types.indexOf(name) === -1) {
        activity_types.push(name);
    }
    $wrap.data("activity_types", activity_types);

    let $selects = $wrap.find(".tpu-row-activity");

    if (!$selects.length) {
        add_grid_row($wrap);
        $selects = $wrap.find(".tpu-row-activity");
    }

    $selects.each(function () {
        const $select = $(this);
        const exists = $select
            .find("option")
            .filter(function () {
                return $(this).val() === name;
            }).length;

        if (!exists) {
            $select.append($("<option></option>").val(name).text(name));
        }
    });

    $selects.last().val(name);
}

function collect_progress_form($wrap) {
    const rows = [];

    $wrap.find(".tpu-grid-row").each(function () {
        const $row = $(this);
        const name = $row.attr("data-name") || "";
        const activity_type = $row.find(".tpu-row-activity").val();
        const from = get_progress_datetime($row, "from");
        const to = get_progress_datetime($row, "to");
        const description = $row.find(".tpu-row-description").val() || "";

        if (!activity_type && !from && !to) {
            return;
        }

        rows.push({
            name: name,
            activity_type: activity_type,
            from_time: to_db_datetime(from),
            to_time: to_db_datetime(to),
            hours: row_hours(from, to),
            description: description,
        });
    });

    return {
        progress_status: $wrap.find(".tpu-status").val(),
        work_description: read_work_description($wrap),
        time_logs: rows,
    };
}

function validate_progress_form(values) {
    if (!values.progress_status) {
        return __("Please select a Progress Status.");
    }

    if (!values.time_logs.length) {
        return __("Please add at least one entry to the Timesheet.");
    }

    for (let i = 0; i < values.time_logs.length; i++) {
        const row = values.time_logs[i];
        const idx = i + 1;

        if (!row.activity_type) {
            return __("Row {0}: Activity Type is required.", [idx]);
        }
        if (!row.from_time) {
            return __("Row {0}: From Time is required.", [idx]);
        }
        if (!row.to_time) {
            return __("Row {0}: To Time is required.", [idx]);
        }
        if (row.hours <= 0) {
            return __("Row {0}: To Time must be after From Time.", [idx]);
        }
    }

    return validate_no_overlap(values.time_logs);
}

function validate_no_overlap(rows) {
    for (let i = 0; i < rows.length; i++) {
        const a = row_range(rows[i]);
        for (let j = i + 1; j < rows.length; j++) {
            const b = row_range(rows[j]);

            if (a.from < b.to && b.from < a.to) {
                return __("Row {0} overlaps with row {1}.", [i + 1, j + 1]);
            }
        }
    }

    return null;
}

function row_range(row) {
    return {
        from: new Date(String(row.from_time).replace(" ", "T")).getTime(),
        to: new Date(String(row.to_time).replace(" ", "T")).getTime(),
    };
}

function save_progress_update(frm, dialog) {
    const $wrap = dialog.fields_dict.body_html.$wrapper;
    const values = collect_progress_form($wrap);

    const error = validate_progress_form(values);
    if (error) {
        frappe.msgprint(error);
        return;
    }

    const $btn = dialog.get_primary_btn();
    $btn.prop("disabled", true);

    frappe.call({
        method:
            "task_custom_app.integrations.task_progress.save_progress_update",
        args: {
            task: frm.doc.name,
            progress_status: values.progress_status,
            work_description: values.work_description,
            time_logs: JSON.stringify(values.time_logs),
        },
        freeze: true,
        freeze_message: __("Saving progress update..."),
        callback(r) {
            $btn.prop("disabled", false);
            if (!r.message) {
                return;
            }

            dialog.hide();

            const message = r.message.timesheet
                ? __("Saved to Timesheet {0} ({1} hrs)", [
                      r.message.timesheet,
                      r.message.total_hours,
                  ])
                : __("Progress status updated.");

            frappe.show_alert({ message: message, indicator: "green" });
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
        .tpu-divider { border-top: 1px solid #eaecf0; margin: 4px 0 18px; }
        .tpu-entries-head {
            display: flex; align-items: center; justify-content: space-between;
            margin-bottom: 8px;
        }
        .tpu-entries-head > label {
            display: block; font-size: 12px; font-weight: 600;
            color: #344054; margin: 0;
        }
        .tpu-entries-actions { display: flex; align-items: center; gap: 12px; }
        .tpu-remove-selected {
            border: 1px solid #fecdca; border-radius: 6px;
            background: #fef3f2; color: #b42318;
            padding: 3px 8px; font-size: 11px; cursor: pointer;
        }
        .tpu-entries-count {
            font-size: 11px; font-weight: 600; color: #475467;
            background: #f2f4f7; border-radius: 20px; padding: 1px 9px;
        }
        .tpu-grid-wrap {
            max-width: 100%; border: 1px solid #eaecf0;
            border-radius: 8px; overflow: auto;
            max-height: 280px; background: #fff;
        }
        .tpu-grid {
            width: 100%; min-width: 900px; table-layout: fixed;
            border-collapse: collapse; font-size: 11px;
        }
        .tpu-grid thead th {
            position: sticky; top: 0; z-index: 1;
            background: #f5f5f5; color: #667085;
            font-size: 9px; font-weight: 600; letter-spacing: 0.04em;
            text-transform: uppercase; text-align: left;
            padding: 6px; border: 1px solid #e8e8e8;
            white-space: nowrap;
        }
        .tpu-grid tbody td {
            height: 42px; padding: 2px 6px; color: #344054;
            border: 1px solid #e8e8e8; vertical-align: middle;
        }
        .tpu-grid tbody tr:last-child td { border-bottom: none; }
        .tpu-grid .tpu-select-cell,
        .tpu-grid .tpu-row-number { text-align: center; }
        .tpu-grid .tpu-select-cell { width: 42px; }
        .tpu-grid input[type="checkbox"] {
            width: 14px; height: 14px; margin: 0; vertical-align: middle;
            cursor: pointer;
        }
        .tpu-grid .frappe-control { margin-bottom: 0; }
        .tpu-grid .frappe-control .form-group { margin: 0; }
        .tpu-grid .tpu-row-from .clearfix,
        .tpu-grid .tpu-row-to .clearfix,
        .tpu-grid .tpu-row-from .help-box,
        .tpu-grid .tpu-row-to .help-box { display: none !important; }
        .tpu-grid .form-control {
            width: 100%; min-width: 0; height: 28px;
            border: 1px solid transparent; border-radius: 0;
            background: transparent; box-shadow: none;
            color: #1f2937; font-size: 12px; padding: 2px 6px;
        }
        .tpu-grid .form-control:focus {
            border-color: #d0d5dd; border-radius: 4px;
            background: #fff; box-shadow: none;
        }
        .tpu-grid textarea.tpu-row-description {
            height: auto; min-height: 28px; max-height: 80px;
            resize: vertical; line-height: 1.4; padding: 3px 6px;
        }
        .tpu-work-desc-field { margin-top: 12px; }
        .tpu-work-description .ql-container { min-height: 140px; }
        .tpu-work-description .ql-editor { min-height: 120px; }
        .tpu-grid input.form-control {
            overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
        }
        .tpu-grid select.tpu-row-activity {
            min-width: 0; appearance: none; -webkit-appearance: none;
        }
        .tpu-grid .tpu-row-from,
        .tpu-grid .tpu-row-to { min-width: 0; }
        .tpu-grid .tpu-num {
            text-align: right; font-variant-numeric: tabular-nums;
            color: #101828; white-space: nowrap;
        }
        .tpu-add-row { margin-top: 8px; }
        .tpu-grid-empty {
            font-size: 12px; color: #98a2b3; text-align: center;
            padding: 14px;
        }
    `;

    const style = document.createElement("style");
    style.id = "tp-progress-styles";
    style.textContent = css;
    document.head.appendChild(style);
}
