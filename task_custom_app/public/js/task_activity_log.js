// Copyright (c) 2026, Assimilate and contributors
// For license information, please see license.txt
//
// Renders the Task "Activity Log" inside the form sidebar (below the
// Created By info). Shows the actual work logged on the task: who worked,
// when, for how long, the work description, plus who created the task.
// Data: task_custom_app.integrations.task_activity.get_activity_log

frappe.ui.form.on("Task", {
    refresh(frm) {
        render_task_activity_log(frm);
    },
});

function render_task_activity_log(frm) {
    const $section = ensure_sidebar_section(frm);
    if (!$section) {
        return;
    }

    ensure_activity_styles();

    if (frm.is_new()) {
        $section.html("");
        return;
    }

    $section.html(`<div class="tal-loading">${__("Loading...")}</div>`);

    frappe.call({
        method: "task_custom_app.integrations.task_activity.get_activity_log",
        args: { task: frm.doc.name },
        callback(r) {
            if (!r.message) {
                $section.html("");
                return;
            }
            $section.html(build_activity_html(r.message));
            bind_entry_clicks($section, r.message.entries || []);
        },
        error() {
            $section.html(
                `<div class="tal-empty">${__("Unable to load.")}</div>`
            );
        },
    });
}

function ensure_sidebar_section(frm) {
    const $sidebar = frm.sidebar && frm.sidebar.sidebar;
    if (!$sidebar || !$sidebar.length) {
        return null;
    }

    let $section = $sidebar.find("#task-work-log-sidebar");
    if (!$section.length) {
        $section = $(
            '<div class="sidebar-section tal-sidebar" id="task-work-log-sidebar"></div>'
        );
        const $anchor = $sidebar.find(".sidebar-section.text-muted").last();
        if ($anchor.length) {
            $anchor.after($section);
        } else {
            $sidebar.append($section);
        }
    }
    return $section;
}

function build_activity_html(data) {
    const summary = data.summary || {};
    const entries = data.entries || [];

    const head = `
        <div class="tal-head">
            <span class="tal-title">${__("Activity Log")}</span>
            <span class="tal-total">${fmt_hours(summary.total_hours || 0)} ${__(
                "hrs"
            )}</span>
        </div>
        <div class="tal-sub">
            ${summary.workers || 0} ${__("people")} · ${summary.entries || 0} ${__(
                "entries"
            )}
        </div>
    `;

    if (!entries.length && !data.created) {
        return `${head}<div class="tal-empty">${__(
            "No work logged yet."
        )}</div>`;
    }

    const items = entries.map((entry, index) =>
        work_entry_html(entry, index)
    );
    if (data.created) {
        items.push(created_entry_html(data.created));
    }

    return `${head}<div class="tal-list">${items.join("")}</div>`;
}

function work_entry_html(entry, index) {
    const esc = frappe.utils.escape_html;

    const status = entry.status
        ? `<span class="tal-badge tal-badge-status">${esc(entry.status)}</span>`
        : "";

    const activity = entry.activity_type
        ? `<span class="tal-badge tal-badge-activity">${esc(
              entry.activity_type
          )}</span>`
        : "";

    const badges =
        status || activity
            ? `<div class="tal-badges">${activity}${status}</div>`
            : "";

    const description = entry.description
        ? `<div class="tal-desc">${esc(entry.description)}</div>`
        : "";

    return `
        <div class="tal-entry tal-entry-work" data-index="${index}" title="${__(
        "Click to view details"
    )}">
            <div class="tal-avatar">${initials(entry.user)}</div>
            <div class="tal-entry-body">
                <div class="tal-line1">
                    <span class="tal-name">${esc(entry.user)}</span>
                    <span class="tal-hours">${fmt_hours(
                        entry.hours
                    )} ${__("hrs")}</span>
                </div>
                <div class="tal-when">${format_when(entry)}</div>
                ${badges}
                ${description}
            </div>
        </div>
    `;
}

function created_entry_html(created) {
    const esc = frappe.utils.escape_html;
    return `
        <div class="tal-entry tal-entry-created">
            <div class="tal-avatar tal-avatar-created">${initials(
                created.user
            )}</div>
            <div class="tal-entry-body">
                <div class="tal-line1">
                    <span class="tal-name">${esc(created.user)}</span>
                    <span class="tal-badge tal-badge-created">${__(
                        "Created"
                    )}</span>
                </div>
                <div class="tal-when">${format_date(created.date)}</div>
            </div>
        </div>
    `;
}

function initials(name) {
    if (!name) {
        return "?";
    }
    const parts = String(name).trim().split(/\s+/);
    const first = parts[0] ? parts[0][0] : "";
    const last = parts.length > 1 ? parts[parts.length - 1][0] : "";
    return (first + last).toUpperCase();
}

function bind_entry_clicks($section, entries) {
    $section.off("click.tal");
    $section.on("click.tal", ".tal-entry-work", function () {
        const index = $(this).data("index");
        const entry = entries[index];
        if (entry) {
            show_entry_dialog(entry);
        }
    });
}

function show_entry_dialog(entry) {
    const esc = frappe.utils.escape_html;

    let description = "";
    if (entry.description_html) {
        description = frappe.format(entry.description_html, {
            fieldtype: "Text Editor",
            parent: "Timesheet Detail",
            fieldname: "custom_work_description",
        });
    } else if (entry.description) {
        description = `<p>${esc(entry.description)}</p>`;
    }

    const fields = [
        [__("Person"), esc(entry.user || "-")],
        [__("Date"), esc(date_range(entry))],
        [__("Time"), esc(time_only(entry) || "-")],
        [__("Hours"), `${fmt_hours(entry.hours)} ${__("hrs")}`],
        [__("Activity Type"), esc(entry.activity_type || "-")],
        [__("Status"), esc(entry.status || "-")],
        [__("Timesheet"), esc(entry.timesheet || "-")],
    ];

    const rows = fields
        .map(
            (row) => `
            <div class="tal-dt-row">
                <span class="tal-dt-k">${row[0]}</span>
                <span class="tal-dt-v">${row[1]}</span>
            </div>`
        )
        .join("");

    const details_html = `
        <div class="tal-detail">
            <div class="tal-detail-grid">${rows}</div>
            <div class="tal-desc-card">
                <div class="tal-desc-card-head">
                    <span class="tal-desc-card-title">${__(
                        "Work Description"
                    )}</span>
                </div>
                <div class="tal-desc-card-body">
                    ${
                        description ||
                        `<span class="tal-desc-empty">${__(
                            "No description provided"
                        )}</span>`
                    }
                </div>
            </div>
        </div>`;

    const dialog = new frappe.ui.Dialog({
        title: __("Work Log Details"),
        size: "large",
        fields: [
            {
                fieldtype: "HTML",
                fieldname: "details",
                options: details_html,
            },
        ],
        primary_action_label: __("Open Timesheet"),
        primary_action() {
            dialog.hide();
            frappe.set_route("Form", "Timesheet", entry.timesheet);
        },
        secondary_action_label: __("Close"),
        secondary_action() {
            dialog.hide();
        },
    });

    dialog.show();
}

function time_range(entry) {
    if (!entry.from_time) {
        return "";
    }
    const fromDate = format_date(entry.from_time);
    const from = moment(entry.from_time).format("hh:mm A");
    if (!entry.to_time) {
        return `${fromDate} · ${from}`;
    }
    const toDate = format_date(entry.to_time);
    const to = moment(entry.to_time).format("hh:mm A");
    return fromDate === toDate
        ? `${fromDate} · ${from} – ${to}`
        : `${fromDate} · ${from} – ${toDate} · ${to}`;
}

function date_range(entry) {
    const from = format_date(entry.from_time || entry.date);
    if (!entry.to_time) {
        return from;
    }
    const to = format_date(entry.to_time);
    return from === to ? from : `${from} – ${to}`;
}

function time_only(entry) {
    if (!entry.from_time) {
        return "";
    }
    const from = moment(entry.from_time).format("hh:mm A");
    const to = entry.to_time ? moment(entry.to_time).format("hh:mm A") : "";
    return to ? `${from} – ${to}` : from;
}

function format_when(entry) {
    if (entry.from_time) {
        return time_range(entry);
    }
    return format_date(entry.date);
}

function format_date(value) {
    if (!value) {
        return "";
    }
    try {
        return moment(value).format("DD MMM YYYY");
    } catch (e) {
        return value;
    }
}

function fmt_hours(value) {
    const num = Number(value) || 0;
    if (num === Math.round(num)) {
        return String(Math.round(num));
    }
    return num.toFixed(2).replace(/0+$/, "").replace(/\.$/, "");
}

function ensure_activity_styles() {
    if (document.getElementById("tal-sidebar-styles")) {
        return;
    }

    const css = `
        .tal-sidebar {
            border-top: 1px solid #eaecf0;
            padding-top: 12px; margin-top: 4px;
        }
        .tal-head {
            display: flex; align-items: center; justify-content: space-between;
            gap: 8px; margin-bottom: 2px;
        }
        .tal-title { font-size: 12px; font-weight: 700; color: #101828; }
        .tal-total {
            font-size: 11px; font-weight: 700; color: #3a5bd9;
            background: #eff4ff; border-radius: 20px; padding: 1px 8px;
        }
        .tal-sub { font-size: 10px; color: #98a2b3; margin-bottom: 10px; }
        .tal-list { max-height: 420px; overflow-y: auto; }
        .tal-entry {
            position: relative; display: flex; gap: 8px; padding-bottom: 12px;
        }
        .tal-entry::before {
            content: ""; position: absolute; left: 12px; top: 26px; bottom: 0;
            width: 2px; background: #eaecf0;
        }
        .tal-entry:last-child::before { display: none; }
        .tal-avatar {
            width: 26px; height: 26px; border-radius: 50%; flex: 0 0 26px;
            background: #eff4ff; color: #3a5bd9; font-size: 9px; font-weight: 700;
            display: flex; align-items: center; justify-content: center;
            border: 1px solid #d1e0ff; z-index: 1;
        }
        .tal-avatar-created { background: #f2f4f7; color: #667085; border-color: #eaecf0; }
        .tal-entry-body { flex: 1; min-width: 0; }
        .tal-line1 {
            display: flex; align-items: baseline; justify-content: space-between;
            gap: 6px;
        }
        .tal-name {
            font-size: 11px; font-weight: 700; color: #101828;
            overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
        }
        .tal-hours { font-size: 10px; font-weight: 700; color: #3a5bd9; white-space: nowrap; }
        .tal-when { font-size: 10px; color: #98a2b3; margin: 1px 0 4px; }
        .tal-badges { display: flex; flex-wrap: wrap; gap: 4px; margin-bottom: 4px; }
        .tal-badge { font-size: 9px; font-weight: 600; border-radius: 20px; padding: 1px 7px; }
        .tal-badge-activity { background: #f2f4f7; color: #475467; }
        .tal-badge-status { background: #ecfdf3; color: #027a48; }
        .tal-badge-created { background: #f2f4f7; color: #667085; flex: 0 0 auto; }
        .tal-desc {
            font-size: 10.5px; color: #475467; line-height: 1.45;
            background: #f9fafb; border-radius: 6px; padding: 6px 8px;
            white-space: pre-wrap; word-break: break-word;
        }
        .tal-entry-work { cursor: pointer; }
        .tal-entry-work:hover .tal-name { color: #3a5bd9; }
        .tal-entry-work:hover .tal-desc { background: #f2f4f7; }
        .tal-detail { display: flex; flex-direction: column; gap: 16px; }
        .tal-detail-grid { display: flex; flex-direction: column; }
        .tal-dt-row {
            display: flex; align-items: flex-start; gap: 16px;
            padding: 11px 4px; border-bottom: 1px solid #f2f4f7;
            font-size: 13px;
        }
        .tal-dt-row:last-child { border-bottom: none; }
        .tal-dt-k {
            flex: 0 0 132px; color: #667085; font-weight: 500;
            white-space: nowrap;
        }
        .tal-dt-v {
            flex: 1; min-width: 0; color: #101828;
            word-break: break-word;
        }
        .tal-desc-card {
            border: 1px solid #eaecf0; border-radius: 10px;
            overflow: hidden; background: #fff;
        }
        .tal-desc-card-head {
            padding: 10px 16px; background: #f9fafb;
            border-bottom: 1px solid #eaecf0;
        }
        .tal-desc-card-title {
            font-size: 11px; font-weight: 700; letter-spacing: 0.04em;
            text-transform: uppercase; color: #667085;
        }
        .tal-desc-card-body {
            padding: 14px 16px; max-height: 340px; overflow: auto;
            font-size: 13px; color: #344054; line-height: 1.6;
        }
        .tal-desc-card-body .ql-editor {
            padding: 0; white-space: normal;
            min-height: 0; height: auto;
        }
        .tal-desc-card-body p { margin: 0 0 8px; }
        .tal-desc-card-body p:last-child { margin-bottom: 0; }
        .tal-desc-card-body img {
            max-width: 100%; height: auto; border-radius: 8px;
            display: block; margin: 8px 0;
        }
        .tal-desc-card-body iframe,
        .tal-desc-card-body video { max-width: 100%; border-radius: 8px; }
        .tal-desc-empty { color: #98a2b3; font-style: italic; }
        .tal-empty, .tal-loading {
            font-size: 11px; color: #98a2b3; padding: 8px 0; text-align: center;
        }
    `;

    const style = document.createElement("style");
    style.id = "tal-sidebar-styles";
    style.textContent = css;
    document.head.appendChild(style);
}
