const MY_TIMESHEETS_API =
    "task_custom_app.task_custom_app.page.my_timesheets.my_timesheets";

const mt_state = {
    from_date: "",
    to_date: "",
    project: "",
    status: "",
    employee: "",
    search: "",
    limit: 50,
    offset: 0,
    total_count: 0
};

let mt_root = null;
let mt_search_timer = null;
let mt_show_count = 0;


function mt_escape(value) {
    return String(value == null ? "" : value)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}


function mt_hours(value) {
    const n = Number(value) || 0;
    return n % 1 === 0 ? String(n) : n.toFixed(2);
}


function mt_parse(value) {
    if (!value) {
        return null;
    }

    const raw = String(value);

    if (/^\d{2}:\d{2}/.test(raw)) {
        return { time_only: raw.slice(0, 5) };
    }

    const date = frappe.datetime.str_to_obj(raw);
    return date || null;
}


function mt_date(value) {
    const parsed = mt_parse(value);

    if (!parsed || parsed.time_only) {
        return "—";
    }

    return parsed.toLocaleDateString("en-GB", {
        day: "2-digit",
        month: "short",
        year: "numeric"
    });
}


function mt_time(value) {
    const parsed = mt_parse(value);

    if (!parsed) {
        return "";
    }

    if (parsed.time_only) {
        return parsed.time_only;
    }

    return parsed.toTimeString().slice(0, 5);
}


function mt_range(from_value, to_value) {
    const from = mt_time(from_value);
    const to = mt_time(to_value);

    if (from && to) {
        return `${from} – ${to}`;
    }

    return from || "";
}


function mt_truncate(value, length) {
    const text = String(value || "");

    if (text.length <= length) {
        return text;
    }

    return text.slice(0, length - 1).trimEnd() + "…";
}


function mt_kpi_html(summary) {
    const cards = [
        {
            label: "This Week",
            value: mt_hours(summary.week_hours),
            unit: "hours",
            tone: "indigo"
        },
        {
            label: "This Month",
            value: mt_hours(summary.month_hours),
            unit: "hours",
            tone: "teal"
        },
        {
            label: "Total Entries",
            value: Number(summary.total_entries) || 0,
            unit: "logs",
            tone: "amber"
        },
        {
            label: "Projects",
            value: Number(summary.projects) || 0,
            unit: "tracked",
            tone: "violet"
        }
    ];

    return cards
        .map(
            (card) => `
            <div class="mt-kpi mt-kpi--${card.tone}">
                <span class="mt-kpi-label">${card.label}</span>
                <span class="mt-kpi-value">${card.value}<small>${card.unit}</small></span>
            </div>`
        )
        .join("");
}


function mt_progress_html(status) {
    if (!status) {
        return '<span class="mt-muted">—</span>';
    }

    const tone = String(status).toLowerCase().replace(/[^a-z0-9]+/g, "-");
    return `<span class="mt-badge mt-badge--${tone}">${mt_escape(status)}</span>`;
}


function mt_rows_html(entries) {
    if (!entries || !entries.length) {
        return `
            <div class="mt-empty">
                <div class="mt-empty-icon"></div>
                <h3>No timesheet entries found</h3>
                <p>Log a progress update on a Task to see your time here.</p>
            </div>`;
    }

    return `
        <table class="mt-table">
            <thead>
                <tr>
                    <th>Date</th>
                    <th>Task</th>
                    <th>Project</th>
                    <th>Activity</th>
                    <th class="mt-num">Hours</th>
                    <th>Progress</th>
                    <th>Work Description</th>
                    <th>Timesheet</th>
                </tr>
            </thead>
            <tbody>
                ${entries
                    .map(
                        (entry) => `
                    <tr class="mt-row" tabindex="0"
                        data-timesheet="${mt_escape(entry.timesheet)}">
                        <td>
                            <div class="mt-date">${mt_date(
                                entry.from_time || entry.timesheet_created
                            )}</div>
                            <div class="mt-time">${mt_range(
                                entry.from_time,
                                entry.to_time
                            )}</div>
                        </td>
                        <td>
                            <div class="mt-task"
                                data-task="${mt_escape(entry.task)}">
                                ${mt_escape(entry.task_subject || entry.task || "—")}
                            </div>
                        </td>
                        <td>${mt_escape(entry.project_name || "—")}</td>
                        <td>
                            <span class="mt-pill">${mt_escape(
                                entry.activity_type || "—"
                            )}</span>
                        </td>
                        <td class="mt-num mt-hours">${mt_hours(entry.hours)}</td>
                        <td>${mt_progress_html(entry.progress_status)}</td>
                        <td class="mt-desc" title="${mt_escape(
                            entry.description
                        )}">${mt_escape(
                            mt_truncate(entry.description, 90)
                        ) || '<span class="mt-muted">—</span>'}</td>
                        <td>
                            <span class="mt-ts-link">${mt_escape(
                                entry.timesheet
                            )}</span>
                            <span class="mt-ts-status mt-ts-status--${mt_escape(
                                String(entry.status || "").toLowerCase()
                            )}">${mt_escape(entry.status || "Draft")}</span>
                        </td>
                    </tr>`
                    )
                    .join("")}
            </tbody>
        </table>`;
}


function mt_footer_html(data) {
    const total = Number(data.total_count) || 0;
    const limit = Number(mt_state.limit) || 50;
    const offset = Number(mt_state.offset) || 0;

    if (!total) {
        return "";
    }

    const start = offset + 1;
    const end = Math.min(offset + limit, total);
    const has_prev = offset > 0;
    const has_next = offset + limit < total;

    return `
        <div class="mt-footer">
            <span class="mt-footer-text">
                Showing <strong>${start}–${end}</strong> of
                <strong>${total}</strong> entries ·
                <strong>${mt_hours(data.total_hours)}</strong> hours
            </span>
            <div class="mt-pager">
                <button type="button" class="btn btn-default btn-sm"
                    data-page="prev" ${has_prev ? "" : "disabled"}>Previous</button>
                <button type="button" class="btn btn-default btn-sm"
                    data-page="next" ${has_next ? "" : "disabled"}>Next</button>
            </div>
        </div>`;
}


function mt_table_html(data) {
    const has_entries = data.entries && data.entries.length;

    if (!has_entries) {
        return mt_rows_html([]);
    }

    return `<div class="mt-table-wrap">${mt_rows_html(data.entries)}</div>${mt_footer_html(data)}`;
}


function mt_download_base64(filename, content, content_type) {
    const binary = atob(content || "");
    const bytes = new Uint8Array(binary.length);

    for (let index = 0; index < binary.length; index += 1) {
        bytes[index] = binary.charCodeAt(index);
    }

    const blob = new Blob([bytes], {
        type: content_type
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");

    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
}


function mt_download_pdf(filename, content) {
    mt_download_base64(filename || "timesheet-report.pdf", content, "application/pdf");
}


function mt_download_excel(filename, content) {
    mt_download_base64(
        filename || "timesheet-report.xlsx",
        content,
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    );
}


function mt_export(format) {
    const is_pdf = format === "pdf";
    const file_type = is_pdf ? "PDF" : "Excel";
    const method = is_pdf ? "export_timesheets_pdf" : "export_timesheets_excel";

    frappe.call({
        method: `${MY_TIMESHEETS_API}.${method}`,
        args: {
            from_date: mt_state.from_date,
            to_date: mt_state.to_date,
            project: mt_state.project,
            status: mt_state.status,
            employee: mt_state.employee,
            search: mt_state.search
        },
        freeze: true,
        freeze_message: __("Preparing {0} export…", [file_type]),
        callback: function (r) {
            if (r.exc || !r.message) {
                frappe.msgprint(
                    __("Could not export timesheets as {0}. Please try again.", [
                        file_type
                    ])
                );
                return;
            }

            const count = Number(r.message.count) || 0;

            if (!count) {
                frappe.msgprint(
                    "No timesheet entries found for the selected filters."
                );
                return;
            }

            if (is_pdf) {
                mt_download_pdf(r.message.filename, r.message.content);
            } else {
                mt_download_excel(r.message.filename, r.message.content);
            }

            frappe.show_alert({
                message: __("Exported {0} entries", [count]),
                indicator: "green"
            });
        },
        error: function () {
            frappe.msgprint(
                __("Could not export timesheets as {0}. Please try again.", [
                    file_type
                ])
            );
        }
    });
}


function mt_error_html(message) {
    return `
        <div class="mt-error">
            <h3>Could not load timesheets</h3>
            <p>${mt_escape(message || "Please try again.")}</p>
            <button type="button" class="btn btn-default btn-sm" data-retry="1">
                Retry
            </button>
        </div>`;
}


function mt_fill_projects(projects) {
    if (!mt_root) {
        return;
    }

    const $select = mt_root.find("#mt-project");
    const current = mt_state.project;

    let html = '<option value="">All Projects</option>';

    (projects || []).forEach((project) => {
        html += `<option value="${mt_escape(project.name)}">${mt_escape(
            project.project_name || project.name
        )}</option>`;
    });

    $select.html(html);

    if (current) {
        $select.val(current);
    }
}


function mt_fill_employees(employees) {
    if (!mt_root) {
        return;
    }

    const $select = mt_root.find("#mt-employee");
    const current = mt_state.employee;

    let html = '<option value="">All Employees</option>';

    (employees || []).forEach((employee) => {
        html += `<option value="${mt_escape(employee.name)}">${mt_escape(
            employee.employee_name || employee.name
        )}</option>`;
    });

    $select.html(html);

    if (current) {
        $select.val(current);
    }
}


function mt_load() {
    if (!mt_root) {
        return;
    }

    const $wrap = mt_root.find("#mt-table-wrap");

    $wrap.html(
        '<div class="mt-loading"><span class="mt-spinner"></span> Loading timesheets…</div>'
    );

    frappe.call({
        method: `${MY_TIMESHEETS_API}.get_my_timesheets`,
        args: {
            from_date: mt_state.from_date,
            to_date: mt_state.to_date,
            project: mt_state.project,
            status: mt_state.status,
            employee: mt_state.employee,
            search: mt_state.search,
            limit: mt_state.limit,
            offset: mt_state.offset
        },
        callback: function (r) {
            if (r.exc) {
                $wrap.html(mt_error_html(r.exc));
                return;
            }

            const data = r.message || {};
            mt_state.total_count = Number(data.total_count) || 0;

            if (data.can_view_all) {
                mt_root
                    .find(".mt-hero-text p")
                    .text(
                        "Review all timesheets logged across projects and tasks."
                    );
            }

            mt_root.find("#mt-kpis").html(mt_kpi_html(data.summary || {}));
            mt_fill_projects(data.projects);
            mt_fill_employees(data.employees);
            $wrap.html(mt_table_html(data));
        },
        error: function () {
            $wrap.html(mt_error_html("Request failed. Please try again."));
        }
    });
}


function mt_reset_and_load() {
    mt_state.offset = 0;
    mt_load();
}


function mt_shell_html() {
    return `
        <div class="mt-root">
            <div class="mt-hero">
                <div class="mt-hero-text">
                    <h2>Timesheet Overview</h2>
                    <p>Review the time you have logged across projects and tasks.</p>
                </div>
                <div class="mt-hero-actions">
                    <button type="button" class="btn btn-default btn-sm" id="mt-refresh">
                        Refresh
                    </button>
                    <details class="mt-export-dropdown">
                        <summary class="btn btn-default btn-sm" id="mt-export"
                            aria-haspopup="true">
                            Export <span class="mt-export-caret"></span>
                        </summary>
                        <div class="mt-export-menu">
                            <button type="button" data-export-format="pdf" role="menuitem">
                                Export PDF
                            </button>
                            <button type="button" data-export-format="excel" role="menuitem">
                                Export Excel
                            </button>
                        </div>
                    </details>
                    <button type="button" class="btn btn-primary btn-sm" id="mt-back">
                        Back to Dashboard
                    </button>
                </div>
            </div>

            <div class="mt-kpis" id="mt-kpis">
                <div class="mt-kpi mt-kpi--indigo">
                    <span class="mt-kpi-label">This Week</span>
                    <span class="mt-kpi-value">0<small>hours</small></span>
                </div>
                <div class="mt-kpi mt-kpi--teal">
                    <span class="mt-kpi-label">This Month</span>
                    <span class="mt-kpi-value">0<small>hours</small></span>
                </div>
                <div class="mt-kpi mt-kpi--amber">
                    <span class="mt-kpi-label">Total Entries</span>
                    <span class="mt-kpi-value">0<small>logs</small></span>
                </div>
                <div class="mt-kpi mt-kpi--violet">
                    <span class="mt-kpi-label">Projects</span>
                    <span class="mt-kpi-value">0<small>tracked</small></span>
                </div>
            </div>

            <div class="mt-panel">
                <div class="mt-toolbar">
                    <div class="mt-filters">
                        <div class="mt-field">
                            <label for="mt-from">From</label>
                            <input type="date" id="mt-from" class="form-control input-sm">
                        </div>
                        <div class="mt-field">
                            <label for="mt-to">To</label>
                            <input type="date" id="mt-to" class="form-control input-sm">
                        </div>
                        <div class="mt-field">
                            <label for="mt-project">Project</label>
                            <select id="mt-project" class="form-control input-sm">
                                <option value="">All Projects</option>
                            </select>
                        </div>
                        <div class="mt-field">
                            <label for="mt-status">Status</label>
                            <select id="mt-status" class="form-control input-sm">
                                <option value="">All Status</option>
                                <option value="Draft">Draft</option>
                                <option value="Submitted">Submitted</option>
                            </select>
                        </div>
                        <div class="mt-field">
                            <label for="mt-employee">Employee</label>
                            <select id="mt-employee" class="form-control input-sm">
                                <option value="">All Employees</option>
                            </select>
                        </div>
                        <div class="mt-field mt-field--search">
                            <label for="mt-search">Search</label>
                            <input type="search" id="mt-search" class="form-control input-sm"
                                placeholder="Task, project, activity, description…">
                        </div>
                    </div>
                    <button type="button" class="btn btn-default btn-sm" id="mt-clear">
                        Clear
                    </button>
                </div>

                <div id="mt-table-wrap">
                    <div class="mt-loading">
                        <span class="mt-spinner"></span> Loading timesheets…
                    </div>
                </div>
            </div>
        </div>`;
}


function mt_bind_events() {
    if (!mt_root) {
        return;
    }

    mt_root.on("click", "#mt-refresh", function () {
        mt_load();
    });

    mt_root.on("click", ".mt-export-menu [data-export-format]", function () {
        const dropdown = this.closest(".mt-export-dropdown");

        if (dropdown) {
            dropdown.open = false;
        }

        mt_export(this.dataset.exportFormat);
    });

    mt_root.on("click", "#mt-back", function () {
        frappe.set_route("task-management");
    });

    mt_root.on("click", "#mt-clear", function () {
        mt_state.from_date = "";
        mt_state.to_date = "";
        mt_state.project = "";
        mt_state.status = "";
        mt_state.employee = "";
        mt_state.search = "";

        mt_root.find("#mt-from").val("");
        mt_root.find("#mt-to").val("");
        mt_root.find("#mt-project").val("");
        mt_root.find("#mt-status").val("");
        mt_root.find("#mt-employee").val("");
        mt_root.find("#mt-search").val("");

        mt_reset_and_load();
    });

    mt_root.on("change", "#mt-from", function () {
        mt_state.from_date = this.value || "";
        mt_reset_and_load();
    });

    mt_root.on("change", "#mt-to", function () {
        mt_state.to_date = this.value || "";
        mt_reset_and_load();
    });

    mt_root.on("change", "#mt-project", function () {
        mt_state.project = this.value || "";
        mt_reset_and_load();
    });

    mt_root.on("change", "#mt-status", function () {
        mt_state.status = this.value || "";
        mt_reset_and_load();
    });

    mt_root.on("change", "#mt-employee", function () {
        mt_state.employee = this.value || "";
        mt_reset_and_load();
    });

    mt_root.on("input", "#mt-search", function () {
        const value = this.value.trim();

        clearTimeout(mt_search_timer);
        mt_search_timer = setTimeout(function () {
            mt_state.search = value;
            mt_reset_and_load();
        }, 300);
    });

    mt_root.on("click", "[data-retry]", function () {
        mt_load();
    });

    mt_root.on("click", ".mt-task", function (event) {
        event.stopPropagation();

        const task = $(this).data("task");

        if (task) {
            frappe.set_route("Form", "Task", task);
        }
    });

    mt_root.on("click", ".mt-row", function () {
        const timesheet = $(this).data("timesheet");

        if (timesheet) {
            frappe.set_route("Form", "Timesheet", timesheet);
        }
    });

    mt_root.on("keydown", ".mt-row", function (event) {
        if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            $(this).trigger("click");
        }
    });

    mt_root.on("click", "[data-page]", function () {
        const direction = $(this).data("page");

        if (direction === "prev") {
            mt_state.offset = Math.max(
                0,
                mt_state.offset - mt_state.limit
            );
        } else {
            mt_state.offset += mt_state.limit;
        }

        mt_load();
    });
}


frappe.pages["my-timesheets"].on_page_load = function (wrapper) {
    const page = frappe.ui.make_app_page({
        parent: wrapper,
        title: "My Timesheets",
        single_column: true,
        hide_sidebar: true
    });

    $(page.main).html(mt_shell_html());

    mt_root = $(page.main).find(".mt-root");

    mt_bind_events();
    mt_load();
};


frappe.pages["my-timesheets"].on_page_show = function () {
    mt_show_count += 1;

    if (mt_show_count > 1 && mt_root) {
        mt_load();
    }
};
