const AE_API =
    "task_custom_app.task_custom_app.page.task_management.task_management";

let ae_root = null;
const ae_days = 7;
let ae_show_count = 0;
let ae_context = {
    can_view_employees: false,
    is_level_1: false
};


function ae_shell_html() {
    return `
        <div class="ae-root">
            <div class="ae-hero">
                <div class="ae-hero-text">
                    <h2>Available Employees</h2>
                    <p id="ae-meta">Loading employees…</p>
                </div>
                <div class="ae-hero-actions">
                    <button type="button" class="btn btn-default btn-sm" id="ae-back">
                        Back to Dashboard
                    </button>
                    <button type="button" class="btn btn-default btn-sm" id="ae-refresh">
                        Refresh
                    </button>
                </div>
            </div>

            <p class="ae-note" id="ae-note"></p>

            <div class="ae-grid" id="ae-grid">
                <div class="ae-loading">
                    <span class="ae-spinner"></span> Loading employees…
                </div>
            </div>
        </div>`;
}


function ae_load_context(callback) {
    frappe.call({
        method: `${AE_API}.get_dashboard_context`,
        callback: function (r) {
            ae_context = r.message || {};
            callback();
        },
        error: function () {
            ae_context = {};
            callback();
        }
    });
}


function ae_load() {
    if (!ae_root) {
        return;
    }

    const $grid = ae_root.find("#ae-grid");

    if (!ae_context.can_view_employees) {
        ae_root.find("#ae-note").text("");
        ae_root.find("#ae-meta").text("Not available for your role");
        $grid.html(`
            <div class="ae-empty">
                <h3>Available Employees is not available for your role</h3>
                <p>Only Main Managers, Task Managers, Project Managers and Level 1 users can view this screen.</p>
            </div>`);
        return;
    }

    $grid.html(
        '<div class="ae-loading"><span class="ae-spinner"></span> Loading employees…</div>'
    );

    frappe.call({
        method: `${AE_API}.get_available_employees`,
        args: { days: ae_days },
        callback: function (r) {
            if (r.exc) {
                $grid.html(ae_error_html(r.exc));
                return;
            }

            ae_render(r.message || []);
        },
        error: function () {
            $grid.html(
                ae_error_html("Request failed. Please try again.")
            );
        }
    });
}


function ae_render(users) {
    const count = users.length;

    ae_root.find("#ae-meta").html(
        `${count} available employee${count === 1 ? "" : "s"}`
    );

    const note = ae_context.is_level_1
        ? "Active employees only · excludes anyone on leave for the whole window · excludes anyone with an open assigned task"
        : "No open assigned tasks";

    ae_root.find("#ae-note").text(note);

    const $grid = ae_root.find("#ae-grid");

    if (!count) {
        $grid.html(`
            <div class="ae-empty">
                <h3>No available employees</h3>
                <p>Everyone matching your rule set is busy.</p>
            </div>`);
        return;
    }

    $grid.html(users.map(ae_card_html).join(""));
}


function ae_card_html(user) {
    const name = frappe.utils.escape_html(
        user.full_name || user.user
    );
    const email = frappe.utils.escape_html(user.email || user.user);
    const designation = frappe.utils.escape_html(
        user.designation || ""
    );
    const initial = frappe.utils.escape_html(
        (
            String(user.full_name || user.user || "?")
                .trim()
                .charAt(0) || "?"
        ).toUpperCase()
    );

    return `
        <div class="ae-card" title="${email}">
            <div class="ae-avatar" aria-hidden="true">${initial}</div>
            <div class="ae-info">
                <div class="ae-name">${name}</div>
                <div class="ae-email">${email}</div>
                ${designation
                    ? `<div class="ae-designation">${designation}</div>`
                    : ""}
            </div>
        </div>`;
}


function ae_error_html(message) {
    return `
        <div class="ae-empty">
            <h3>Could not load employees</h3>
            <p>${frappe.utils.escape_html(
                message || "Please try again."
            )}</p>
            <button type="button" class="btn btn-default btn-sm" data-retry>
                Retry
            </button>
        </div>`;
}


function ae_bind_events() {
    if (!ae_root) {
        return;
    }

    ae_root.on("click", "#ae-back", function () {
        frappe.set_route("task-management");
    });

    ae_root.on("click", "#ae-refresh", function () {
        ae_load();
    });

    ae_root.on("click", "[data-retry]", function () {
        ae_load();
    });
}


frappe.pages["available-employees"].on_page_load = function (wrapper) {
    const page = frappe.ui.make_app_page({
        parent: wrapper,
        title: "Available Employees",
        single_column: true,
        hide_sidebar: true
    });

    $(page.main).html(ae_shell_html());

    ae_root = $(page.main).find(".ae-root");

    ae_bind_events();

    ae_load_context(function () {
        ae_load();
    });
};


frappe.pages["available-employees"].on_page_show = function () {
    ae_show_count += 1;

    if (ae_show_count > 1 && ae_root) {
        ae_load();
    }
};
