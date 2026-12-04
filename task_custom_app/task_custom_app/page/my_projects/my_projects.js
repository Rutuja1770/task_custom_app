const MY_PROJECTS_API =
    "task_custom_app.task_custom_app.page.task_management.task_management";

const MP_FILTERS_KEY = "task_dashboard_filters";

let mp_root = null;
let mp_show_count = 0;
let mp_filters = null;


function mp_route_value(value) {
    if (value === undefined || value === null) {
        return "";
    }

    if (typeof value !== "string") {
        return value;
    }

    const trimmed = value.trim();

    if (trimmed.startsWith('"') && trimmed.endsWith('"')) {
        try {
            return JSON.parse(trimmed);
        } catch (e) {
            return value;
        }
    }

    return value;
}


function mp_read_filters() {
    const opts = frappe.route_options || {};
    const has_route_filters =
        "from_date" in opts || "to_date" in opts;

    let filters = {
        from_date: mp_route_value(opts.from_date),
        to_date: mp_route_value(opts.to_date)
    };

    if (has_route_filters) {
        try {
            sessionStorage.setItem(MP_FILTERS_KEY, JSON.stringify(filters));
        } catch (e) {
            // Ignore storage failures.
        }
    } else {
        try {
            const stored = sessionStorage.getItem(MP_FILTERS_KEY);

            if (stored) {
                const parsed = JSON.parse(stored);
                filters = {
                    from_date: parsed.from_date || "",
                    to_date: parsed.to_date || ""
                };
            }
        } catch (e) {
            // Ignore malformed storage.
        }
    }

    frappe.route_options = {};
    mp_filters = filters;
}


function mp_get_filters() {
    return mp_filters || { from_date: "", to_date: "" };
}


function mp_load() {
    if (!mp_root) {
        return;
    }

    const $grid = mp_root.find("#mp-grid");

    $grid.html(
        '<div class="mp-loading"><span class="mp-spinner"></span> Loading projects…</div>'
    );

    frappe.call({
        method: `${MY_PROJECTS_API}.get_my_projects`,
        args: mp_get_filters(),
        callback: function (r) {
            if (r.exc) {
                $grid.html(mp_error_html(r.exc));
                return;
            }

            mp_render(r.message || []);
        },
        error: function () {
            $grid.html(mp_error_html("Request failed. Please try again."));
        }
    });
}


function mp_render(projects) {
    const count = projects.length;
    const totals = projects.reduce(
        function (acc, project) {
            acc.total += Number(project.total_tasks) || 0;
            acc.open += Number(project.open_tasks) || 0;
            acc.overdue += Number(project.overdue_tasks) || 0;
            return acc;
        },
        { total: 0, open: 0, overdue: 0 }
    );

    mp_root.find("#mp-meta").html(
        `${count} project${count === 1 ? "" : "s"} ` +
            `<span class="mp-sep">·</span> ${totals.open} open ` +
            `<span class="mp-sep">·</span> ` +
            `<span class="${totals.overdue ? "mp-alert" : ""}">` +
            `${totals.overdue} overdue</span>`
    );

    const $grid = mp_root.find("#mp-grid");

    if (!count) {
        $grid.html(`
            <div class="mp-empty">
                <div class="mp-empty-icon"></div>
                <h3>No projects assigned to you yet</h3>
                <p>Ask an administrator to set you as Project Lead, or create a new project.</p>
                <button type="button" class="btn btn-primary btn-sm" data-add-project>
                    + New Project
                </button>
            </div>`);
        return;
    }

    $grid.html(projects.map(mp_card_html).join(""));
}


function mp_status_class(status) {
    const key = String(status || "").trim().toLowerCase();

    if (key === "completed") {
        return "mp-status--completed";
    }

    if (key === "cancelled") {
        return "mp-status--cancelled";
    }

    return "mp-status--open";
}


function mp_card_html(project) {
    const total = Number(project.total_tasks) || 0;
    const open = Number(project.open_tasks) || 0;
    const overdue = Number(project.overdue_tasks) || 0;
    const name = frappe.utils.escape_html(
        project.project_name || project.project
    );
    const id = frappe.utils.escape_html(project.project);
    const status = project.status || "Open";
    const status_label = frappe.utils.escape_html(status);
    const status_class = mp_status_class(status);

    return `
        <div class="mp-card" role="button" tabindex="0"
             data-project="${id}" title="${id}">
            <div class="mp-card-accent${overdue ? " mp-card-accent--alert" : ""}"></div>
            <div class="mp-card-body">
                <div class="mp-card-head">
                    <div class="mp-card-name">${name}</div>
                    <span class="mp-status ${status_class}">${status_label}</span>
                </div>
                <div class="mp-card-stats">
                    <span class="mp-stat"><strong>${total}</strong> total</span>
                    <span class="mp-stat"><strong>${open}</strong> open</span>
                    <span class="mp-stat${overdue ? " mp-stat--alert" : ""}">
                        <strong>${overdue}</strong> overdue
                    </span>
                </div>
            </div>
        </div>`;
}


function mp_error_html(message) {
    return `
        <div class="mp-error">
            <h3>Could not load projects</h3>
            <p>${frappe.utils.escape_html(message || "Please try again.")}</p>
            <button type="button" class="btn btn-default btn-sm" data-retry>
                Retry
            </button>
        </div>`;
}


function mp_shell_html() {
    return `
        <div class="mp-root">
            <div class="mp-hero">
                <div class="mp-hero-text">
                    <h2>Project Overview</h2>
                    <p id="mp-meta">Loading projects…</p>
                </div>
                <div class="mp-hero-actions">
                    <button type="button" class="btn btn-default btn-sm" id="mp-back">
                        Back to Dashboard
                    </button>
                    <button type="button" class="btn btn-default btn-sm" id="mp-refresh">
                        Refresh
                    </button>
                    <button type="button" class="btn btn-primary btn-sm" id="mp-add">
                        + New Project
                    </button>
                </div>
            </div>

            <div class="mp-grid" id="mp-grid">
                <div class="mp-loading">
                    <span class="mp-spinner"></span> Loading projects…
                </div>
            </div>
        </div>`;
}


function mp_bind_events() {
    if (!mp_root) {
        return;
    }

    mp_root.on("click", "#mp-back", function () {
        frappe.set_route("task-management");
    });

    mp_root.on("click", "#mp-refresh", function () {
        mp_load();
    });

    mp_root.on("click", "#mp-add, [data-add-project]", function (event) {
        event.stopPropagation();
        frappe.set_route("Form", "Project", "new");
    });

    mp_root.on("click", "[data-retry]", function () {
        mp_load();
    });

    mp_root.on("click", ".mp-card", function () {
        const project = $(this).attr("data-project");

        if (project) {
            frappe.set_route("Form", "Project", project);
        }
    });

    mp_root.on("keydown", ".mp-card", function (event) {
        if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            $(this).trigger("click");
        }
    });
}


frappe.pages["my-projects"].on_page_load = function (wrapper) {
    const page = frappe.ui.make_app_page({
        parent: wrapper,
        title: "My Projects",
        single_column: true,
        hide_sidebar: true
    });

    $(page.main).html(mp_shell_html());

    mp_root = $(page.main).find(".mp-root");

    mp_root.find("#mp-add").prop(
        "hidden",
        !frappe.model.can_create("Project")
    );

    mp_bind_events();
    mp_read_filters();
    mp_load();
};


frappe.pages["my-projects"].on_page_show = function () {
    mp_show_count += 1;

    if (mp_show_count > 1 && mp_root) {
        mp_read_filters();
        mp_load();
    }
};
