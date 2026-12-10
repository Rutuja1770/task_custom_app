# Task Custom App — Complete Documentation

**App name:** `task_custom_app`
**App title:** Task Custom App
**Publisher:** Assimilate
**Framework:** Frappe v16 / ERPNext
**Python:** `>=3.14`
**Branch:** `Task_custom_new_version`
**License:** MIT

> This is the single, complete reference for everything implemented in the
> `task_custom_app`. It covers the purpose, data model, every screen,
> every automation/workflow, the role & security model, all backend APIs,
> hooks, patches, deployment and testing.
>
> The older topic-specific documents remain valid and go deeper in places:
> `TASK_MANAGEMENT.md`, `DASHBOARD_ROLES_AND_VISIBILITY.md`,
> `LIST_VIEW_ROLES_AND_VISIBILITY.md`. This document consolidates all of them
> and adds the newer pieces (Level 1 access, My Timesheets, Activity Log,
> Progress Update dialog, date filters, Today KPI, project User Permissions).

---

## Table of contents

1. [What this app is](#1-what-this-app-is)
2. [Feature summary](#2-feature-summary)
3. [Repository structure](#3-repository-structure)
4. [Installation & deployment](#4-installation--deployment)
5. [Architecture overview](#5-architecture-overview)
6. [Custom data model (fields)](#6-custom-data-model-fields)
7. [The Status DocType](#7-the-status-doctype)
8. [Screens / pages](#8-screens--pages)
9. [Roles, levels and scope model](#9-roles-levels-and-scope-model)
10. [Workflows](#10-workflows)
    - 10.1 Task creation & auto-assignment
    - 10.2 Task progress update (Timesheet-backed)
    - 10.3 Task completion & `completed_by`
    - 10.4 Assignment timeline conflict warning
    - 10.5 Email/in-system task notifications
    - 10.6 Project assignment → User Permission
    - 10.7 Dashboard KPI + task table consistency
    - 10.8 Available employees calculation
    - 10.9 My Projects
    - 10.10 My Timesheets
    - 10.11 List-view visibility
    - 10.12 Project link query
11. [Backend API reference](#11-backend-api-reference)
12. [Hooks and document events](#12-hooks-and-document-events)
13. [Patches](#13-patches)
14. [Frontend scripts reference](#14-frontend-scripts-reference)
15. [Security model](#15-security-model)
16. [Setup checklist (one-time)](#16-setup-checklist-one-time)
17. [Testing / verification matrix](#17-testing--verification-matrix)
18. [Known limitations & notes](#18-known-limitations--notes)
19. [Troubleshooting / FAQ](#19-troubleshooting--faq)
20. [File map](#20-file-map)

---

## 1. What this app is

`task_custom_app` is a **Task Management customization layer** on top of
Frappe/ERPNext. It does **not** fork or modify core ERPNext/Frappe files.
Everything is additive: custom fields, custom DocType, desk pages, client
scripts, whitelisted APIs, document-event hooks and patches.

It delivers:

- A **role-adaptive Task dashboard** (`/app/task-management`) — same page,
  different data per role.
- **Task/project scoping** so each user sees only their slice of work.
- **Project lead & HR assignment** on the Project with matching visibility.
- **Timesheet-backed task progress updates** ("+ Add Progress Update").
- An **Activity Log** in the Task form sidebar (who worked, when, how long).
- **My Projects**, **My Timesheets** and **Available Employees** screens.
- **Auto-assignment** of new Task/Project to its creator.
- **Notifications** for new/assigned tasks.
- **Auto Project User Permissions** driven by Project assignments.
- **List-view visibility** mirroring the dashboard scope on `/app/task` and
  `/app/project`.
- A **3-level hierarchy** (Main Manager → Project Manager → Employee) plus
  an unrestricted **Level 1** flag and **Task Manager** admin role.

---

## 2. Feature summary

| # | Feature | Where |
|---|---|---|
| 1 | Role-adaptive dashboard with KPIs | Task Management page |
| 2 | 5 KPI cards: Total, Today, Overdue, Critical, Completed | Task Management page |
| 3 | Delay bar chart, deadline bar chart, priority donut | Task Management page |
| 4 | Delayed list + upcoming deadlines list | Task Management page |
| 5 | In-page paginated task table with My/Team/All tabs | Task Management page |
| 6 | KPI drill-down (table total == KPI number) | Task Management page |
| 7 | Global filters: Project, Employee, Status, Priority, From/To date | Task Management page |
| 8 | My Projects cards/panel | Dashboard + `my-projects` page |
| 9 | Available Employees (next N days) | Dashboard + `available-employees` page |
| 10 | My Timesheets overview | `my-timesheets` page |
| 11 | Add Progress Update (creates/updates Draft Timesheet) | Task form |
| 12 | Activity Log in Task sidebar | Task form |
| 13 | Custom Task priority/action/progress fields | Task form |
| 14 | Auto customer fill from External project | Task form |
| 15 | Days / Delayed By auto-calculation | Task form |
| 16 | Assignment overlap warning | Task form |
| 17 | Auto self-assign on create; uncheck removes self | Task form |
| 18 | Project lead & HR custom fields | Project form |
| 19 | HR-only dropdown for Project HR | Project form |
| 20 | Task project link query scoped to user | Task form |
| 21 | New-task & new-assignment notifications | Backend hooks |
| 22 | Auto Project User Permission from assignment | Backend hooks |
| 23 | List-view scoping on Task/Project | Desk list views |
| 24 | Unrestricted "Level 1" user flag | Backend + UI |
| 25 | Custom `Status` master DocType | Backend |

---

## 3. Repository structure

```
task_custom_app/
├── DOCUMENTATION.md                 # ← this file (complete reference)
├── TASK_MANAGEMENT.md               # dashboard deep-dive
├── DASHBOARD_ROLES_AND_VISIBILITY.md# dashboard role/visibility guide
├── LIST_VIEW_ROLES_AND_VISIBILITY.md# desk list-view visibility guide
├── README.md
├── pyproject.toml
├── task_custom_app/
│   ├── hooks.py                     # all registrations
│   ├── patches.txt                  # post-model-sync patches
│   ├── modules.txt
│   ├── patches/                     # custom-field / data patches
│   ├── integrations/                # backend logic
│   │   ├── task_assignment.py
│   │   ├── task_notification.py
│   │   ├── task_activity.py
│   │   ├── task_progress.py
│   │   ├── project_query.py
│   │   └── project_user_permission.py
│   ├── public/
│   │   ├── images/task_management.png
│   │   └── js/
│   │       ├── task_custom.js
│   │       ├── task.js
│   │       ├── task_progress.js
│   │       ├── task_activity_log.js
│   │       ├── task_project_query.js
│   │       ├── project_custom.js
│   │       └── list_visibility.js
│   └── task_custom_app/
│       ├── doctype/status/          # Status master DocType
│       └── page/
│           ├── task_management/     # main dashboard
│           ├── my_projects/         # project overview page
│           ├── my_timesheets/       # timesheet overview page
│           └── available_employees/ # available employees page
```

---

## 4. Installation & deployment

### Install

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app $URL_OF_THIS_REPO --branch version-16
bench install-app task_custom_app
```

### Apply changes after pulling

```bash
bench --site <site> migrate     # runs patches (custom fields, backfills)
bench build --app task_custom_app
bench clear-cache
# then hard-refresh the browser (Ctrl+Shift+R)
```

### Dev tooling

The repo uses `pre-commit` (ruff, eslint, prettier, pyupgrade):

```bash
cd apps/task_custom_app
pre-commit install
pre-commit run --all-files
```

`pyproject.toml` sets ruff line length 110, Python 3.14 target, tab indent,
double quotes.

> The app is launched from the **Apps screen** via `add_to_apps_screen`
> (title "Task Management", route `/desk/task-management`, image
> `/assets/task_custom_app/images/task_management.png`, sequence 30).

---

## 5. Architecture overview

```
                         ┌──────────────────────────────┐
   Desk UI               │  Task form (public/js/*.js)   │
                         │  Project form                 │
                         │  Task/Project list views      │
                         │  Task Management dashboard    │
                         │  My Projects / Timesheets /   │
                         │  Available Employees pages    │
                         └───────────────┬──────────────┘
                                         │ frappe.call (whitelisted)
                                         ▼
   Backend               ┌──────────────────────────────┐
                         │ integrations/*.py            │
                         │  task_progress.py            │
                         │  task_activity.py            │
                         │  task_assignment.py          │
                         │  task_notification.py        │
                         │  project_query.py            │
                         │  project_user_permission.py  │
                         │                              │
                         │ task_management.py (page)    │
                         │  scope + KPI + table + filters│
                         └───────────────┬──────────────┘
                                         │ SQL / ORM
                                         ▼
   Data                  ┌──────────────────────────────┐
                         │ tabTask (+ _assign, custom_*)│
                         │ tabProject (+ lead/HR)       │
                         │ tabTimesheet / Detail        │
                         │ tabEmployee (reports_to)     │
                         │ tabUser (custom_level_1)     │
                         │ tabToDo, tabNotification Log │
                         │ tabUser Permission           │
                         │ Status DocType               │
                         └──────────────────────────────┘
```

**Design principles**

1. **Server authoritative.** All visibility is decided in Python from the
   session user; the client only hides/displays UI.
2. **Additive only.** No core file overridden; uses custom fields, hooks,
   client-script patching at runtime.
3. **One scope builder.** The dashboard KPIs, charts, lists, filter options
   and task table all call `get_dashboard_conditions()` so numbers always
   agree.
4. **Fail-closed.** Unknown/unassigned roles see only their own tasks.

---

## 6. Custom data model (fields)

All fields are created by idempotent patches (`after_migrate` + `patches.txt`).

### 6.1 Task (custom fields)

| Field | Type | Insert after | Purpose |
|---|---|---|---|
| `custom_customer` | Link → Customer | `project` | Customer of an External project task (auto-filled) |
| `custom_delayed_by` | Int (read-only, default 0) | `expected_time` | Days past expected end date; **key KPI input** |
| `custom_days` | Int (read-only, default 0) | `progress` | Days since expected start date |
| `task_management_details_section` | Section Break | `is_group` | Layout section "Task Management Details" |
| `custom_task_priority` | Select | section | Eisenhower priority; drives priority chart |
| `task_action_column` | Column Break | priority | Layout |
| `custom_action` | Select | column | Suggested action, derived from priority |
| `task_status_column` | Column Break | action | Layout |
| `custom_task_status` | Link → Status | column | Progress status master |
| `custom_work_description` | Text Editor (read-only) | `description` | Work description captured from Progress dialog |

**`custom_task_priority` options:** `Completed`, `Important-Urgent`,
`Important-Not Urgent`, `Not Important-Urgent`, `Not Important-Not Urgent`.

**`custom_action` options:** `Bravo!!`, `Schedule it`, `Hold/Delete`,
`Delegate it`, `Do it First`.

Standard fields used heavily: `status`, `priority`, `project`, `subject`,
`exp_start_date`, `exp_end_date`, `completed_by`, `completed_on`, `_assign`,
`owner`, `description`, `progress`.

### 6.2 Project (custom fields)

| Field | Type | Insert after | Purpose |
|---|---|---|---|
| `custom_task_management_section` | Section Break "Task Management" | `status` | Layout |
| `custom_project_lead` | Link → User | section | Project Lead; PM sees all tasks in this project |
| `custom_hr_user` | Link → User | `custom_project_lead` | Assigned HR (HR Manager/HR User see the project); dropdown only lists HR-role users |

### 6.3 Timesheet Detail (custom fields)

| Field | Type | Insert after | Purpose |
|---|---|---|---|
| `custom_work_description` | Text Editor (read-only) | `description` | Renders rich text/inline images (core `description` is Small Text) |
| `custom_progress_status` | Data (read-only) | `description` | Per-row progress status snapshot |

### 6.4 User (custom field)

| Field | Type | Insert after | Purpose |
|---|---|---|---|
| `custom_level_1` | Check (default 0) | `username` | When enabled → unrestricted dashboard access (same as Task Manager) |

---

## 7. The Status DocType

- **Module:** Task Custom App
- **Name pattern:** by fieldname `status`
- **Fields:** a single unique `status` Data field
- **Permissions:** System Manager (create/read/write/delete/report/export/print/share)
- **Used by:** `Task.custom_task_status` (Link), Progress Update dialog
  status dropdown, Activity Log status badges.

Users can create new Statuses inline from the Progress dialog via
`create_master` (also creates Activity Types).

---

## 8. Screens / pages

All pages are standard Frappe desk Pages (`"standard": "Yes"`, `roles: []`).

### 8.1 `task-management` (route `/app/task-management`)

The main role-adaptive dashboard.

**Layout**

```
.enterprise-layout
└── main.enterprise-dashboard
    ├── .top-header        Filters ▼ | 🔄 Refresh | + New Task
    ├── .filter-toolbar    Project / Employee / Status / Priority / From Date / To Date
    ├── .quick-kpi-row     My Projects · Available Employees (click to open panels)
    ├── #my-projects-panel My Projects cards
    ├── #employees-panel   Available Employees cards
    ├── .kpi-grid          Total | Today | Overdue | Critical | Completed
    ├── charts             Delay bar | Deadline bar | Priority donut
    ├── lists              Delayed tasks | Upcoming deadlines | Priority legend
    └── .task-table-panel  Tabs (My/Team/All) + table + pagination
```

**Sidebar** (injected into the desk left sidebar while on this page):
Dashboard · My Tasks · Team Tasks* · All Tasks** · Timesheet
(`*` only if `can_view_team`, `**` only if `can_view_all`).
"Timesheet" routes to `my-timesheets`.

**KPI cards (5):**

| KPI | Counts | Drill-down |
|---|---|---|
| Total | all in-scope tasks (not Cancelled unless status filter) | table |
| Today | not Completed/Cancelled and `exp_start_date = today` | table |
| Overdue | not Completed/Cancelled and `custom_delayed_by > 0` | table |
| Critical | not Completed/Cancelled and `custom_delayed_by >= 15` | table |
| Completed | status = Completed (ignores global Status filter) | table |

KPI titles adapt: `My …` / `Project …` / `All …` based on role.
Clicking a KPI sets `kpi_view` and reloads the in-page table — **no desk
List route**.

**Table:** columns Task, Status, Priority, Action, Delayed, End Date,
Project, Assigned To. Server-side pagination (15/page), tabs My/Team/All.

**Global filters:** Project, Employee, Status, Priority, From Date, To Date
— all only narrow the authorized scope.

### 8.2 `my-projects` (route `/app/my-projects`)

Standalone "Project Overview" page.

- Loads via `get_my_projects` (same scope as dashboard).
- Cards show project name, status, total/open/overdue task counts.
- Header shows count + open + overdue totals.
- "New Project" (if permitted), "Refresh", "Back to Dashboard".
- Clicking a card opens the Project form.
- Reads optional `from_date`/`to_date` from route options / session storage.

### 8.3 `my-timesheets` (route `/app/my-timesheets`)

Personal timesheet overview for the current user (Draft + Submitted).

- **KPIs:** This Week hours, This Month hours, Total Entries, Projects tracked.
- **Filters:** From, To, Project, Status (Draft/Submitted), search
  (task/project/activity/description), debounced 300 ms.
- **Table:** Date/time, Task, Project, Activity, Hours, Progress, Work
  Description, Timesheet + status badge.
- Row click → Timesheet form; task click → Task form.
- Pagination with total hours.

### 8.4 `available-employees` (route `/app/available-employees`)

Standalone "Available Employees" page (window fixed at 7 days).

- Requires `can_view_employees` (Main Manager, Task Manager, Project Manager,
  or Level 1). Others see a "not available for your role" message.
- Lists free users as cards: avatar initial, name, email, designation.
- "Refresh", "Back to Dashboard".

---

## 9. Roles, levels and scope model

Three-level hierarchy, computed server-side:

```
L1  Main Manager (top manager, e.g. Vikas)  ──┬── sees reporting-tree projects
                                              │    led/HR-assigned to reports
L2  Project Manager (leads)                   │    + own assigned tasks
    HR Manager / HR User (HR person)          │
L3  Employee (no special role)                │    only own assigned tasks
```

Plus two unrestricted cases:

- **Level 1** (`User.custom_level_1` = 1) — full unrestricted access, same as
  Task Manager.
- **Task Manager** role — unrestricted admin bypass.

### 9.1 Role matrix

| Role / flag | `scope_label` | Dashboard scope | Project filter | Employee filter | Tabs |
|---|---|---|---|---|---|
| Level 1 / Task Manager | `All` | All tasks | All projects | All active employees | My, Team, All |
| Main Manager | `All` | Projects led/HR-assigned to reporting-tree members + own assigned tasks | Tree-led/HR projects | Reporting tree (direct + indirect) | My, Team, All |
| Project Manager | `Project` | Own lead/HR projects (all tasks) + own assigned tasks | Own lead/HR projects | Employees with tasks in own projects + self | My, Team |
| HR Manager / HR User | `Project` | Own HR/lead projects (all tasks) + own assigned tasks | Own HR/lead projects | Employees with tasks in own projects + self | My, Team |
| Employee | `My` | Own assigned tasks | Projects with own tasks | Self | My only |
| No Employee record | `My` | Own tasks (fail-closed) | Own tasks | — | My |

`PROJECT_SCOPE_ROLES = {Project Manager, HR Manager, HR User}` — existing
roles only, no new role is created.

### 9.2 Scope computations

| Function | Meaning |
|---|---|
| `is_level_1(user)` | User's `custom_level_1` flag (Administrator → True) |
| `can_view_all()` | Level 1 or {Main Manager, Task Manager} |
| `is_project_manager()` | Any of `PROJECT_SCOPE_ROLES` |
| `can_view_employees()` | Level 1 or {Main Manager, Task Manager, Project Manager} |
| `get_project_manager_projects(user)` | Projects where user = `custom_project_lead` or `custom_hr_user` |
| `get_hierarchy_projects(user)` | Projects led/HR-assigned to anyone in user's `reports_to` tree |
| `get_project_team_users(projects)` | Users assigned to non-cancelled tasks in those projects |
| `get_reporting_employee_users(user)` | BFS over Active employees' `reports_to` (self + direct + indirect) |
| `get_task_dashboard_scope()` | `None` (unrestricted) or `[user]` (employees) |

### 9.3 Per-user setup requirements

1. **Every project needs a Project Lead or an HR** — a project with neither is
   invisible via project scope.
2. **Main Manager needs an Employee record** (`user_id` set) and a valid
   `reports_to` chain for the tree/project scope to work.
3. **Project-scope role with no projects** → only own assigned tasks
   (fail-safe).
4. **Roles must be saved on the user** (User → Roles → Save) and the browser
   reloaded.
5. **Use "Main Manager"**, not ERPNext's similarly named "Projects Manager".

---

## 10. Workflows

### 10.1 Task creation & auto-assignment

```
User creates Task
  ├─ after_insert: task_notification.on_task_created → notification (creator, PM, manager)
  ├─ after_insert: task_assignment.assign_document_to_creator
  │     ├─ ensure creator has an active ToDo on the Task
  │     └─ schedule same ensure on after_commit (safe/idempotent)
  ├─ ToDo after_insert: task_notification.on_todo_created → notify assignees
  └─ ToDo after_insert: project_user_permission.on_todo_created
        └─ (only if ToDo references Project) create Project User Permission
```

On the Task form (`task_custom.js`):
- First open of "Add to ToDo" after creation auto-checks "Assign to me" and
  auto-submits (unless already auto-assigned on insert).
- Later opens reflect actual assignment; **unchecking removes the current
  user's assignment**.
- A newly assigned user triggers the overlap warning (10.4).

### 10.2 Task progress update (Timesheet-backed)

Entry point: Task form → **"+ Add Progress Update"** (inline button near
Description; `task_progress.js`).

```
Click "+ Add Progress Update"
  └─ task_progress.get_progress_context(task)
       └─ loads task/project/subject, progress status, work description,
          existing Draft-Timesheet rows, Activity Types, Statuses
  └─ dialog: Progress Status*, Timesheet grid
       columns: Activity Type | From | To | Hrs (auto) | Description
       + inline "+ New" for Activity Type / Status
       + Work Description rich-text editor
  └─ Save → task_progress.save_progress_update(...)
       1. Validate rows (activity/from/to/hours, no overlaps client-side)
       2. Update Task.custom_task_status
            - if "Closed" → mark Task Completed (runs completion hooks)
       3. Persist Task.custom_work_description
       4. Find latest Draft Timesheet for (task, employee/user, project)
            - else create a new Draft Timesheet (naming series TS-.YYYY.-)
       5. Update/append/remove only this task's Timesheet Detail rows
       6. Save Timesheet (ignore_permissions)
```

Rules enforced server-side:
- At least one row (or a progress status) required.
- Activity Type, From Time required; To Time or Hours required.
- To must be after From; hours cannot be negative.
- Cannot leave a Timesheet with zero rows — at least one entry remains.

The **Activity Log** sidebar (`task_activity_log.js` + `task_activity.py`)
then shows all logged work: who, when, from–to, hours, activity, progress
status, work description, plus who created the task. Clicking an entry opens
a details dialog with an "Open Timesheet" action.

### 10.3 Task completion & `completed_by`

ERPNext clears `Task._assign` when a task is completed
(`close_all_assignments`). To keep completed tasks attributable:

- `before_save` hook `task_notification.on_task_save`:
  - when status becomes `Completed` (previous ≠ Completed),
  - sets `completed_by` = session user (if empty),
  - sets `completed_on` = today (if empty).
- `_user_clause()` in the dashboard also matches `completed_by` and the user's
  closed ToDo, so completed tasks remain visible to the completer.
- `backfill_completed_by` patch recovers `completed_by` from closed ToDos for
  historical tasks.
- Progress Status = "Closed" also completes the task (via `task_custom.js` and
  `save_progress_update`).

### 10.4 Assignment timeline conflict warning

Client-only, additive, never blocks assignment (`task_custom.js`):

1. Wraps `frappe.ui.form.AssignTo.prototype.render` once, Task forms only.
2. First render = baseline (no warning on load); later renders diff assignees
   → only **newly added** users are checked.
3. Queries other Tasks where `exp_start_date <= end AND exp_end_date >= start`
   (excluding this task) and `_assign LIKE %user%`, then exact JSON match.
4. Shows an orange message listing the already-assigned overlapping task(s).
5. All errors swallowed — assignment flow is never interrupted.

### 10.5 Email/in-system task notifications

`integrations/task_notification.py`

- **`on_task_created`** (Task after_insert) → enqueue notification
  (assignees handled later by ToDo hook).
- **`on_todo_created`** (ToDo after_insert, Task reference, not Closed) →
  enqueue notification including assignees.
- **`process_task_notification`** (background `short` queue, after commit):
  1. Load Task; bail if no project or project status ≠ Open.
  2. Recipients = assignees + their reporting managers (if include_assignees)
     + project manager (`custom_project_lead` / legacy project manager fields)
     + task owner.
  3. Keep only enabled users; skip users already notified for this task.
  4. Insert a **Notification Log** (`type: Alert`) per recipient.
  5. All errors logged, never raised.

### 10.6 Project assignment → User Permission

`integrations/project_user_permission.py`

- **on_todo_created**: when a ToDo references a Project, create a Project-level
  **User Permission** (`apply_to_all_doctypes = 1`) if none exists.
- **on_todo_updated / on_todo_removed**: when the assignment becomes
  Cancelled/Closed or is removed, delete the auto-created User Permission —
  but only if no other active assignment remains and the permission isn't
  scoped to a specific doctype (`applicable_for` empty).
- Administrator/Guest are skipped; duplicate entries tolerated.

### 10.7 Dashboard KPI + task table consistency

Guarantee: **clicking any KPI shows a table whose total equals that KPI.**

```
Task form writes custom_delayed_by / custom_days / priority / status
        │
        ▼
get_dashboard_conditions(project, employee, status, priority, from, to)
        │  → scope (role) + Cancelled + filters
        ├── get_dashboard_data      → Total/Today/Overdue/Critical/Completed
        ├── get_priority_data       → donut (+ "Unassigned")
        ├── get_delay_chart_data    → delay buckets
        ├── get_delayed_tasks       → delayed list
        ├── get_upcoming_tasks      → deadline bars + list
        ├── get_*_filter_options    → dropdowns
        └── get_task_list_data      → table (tab + kpi_view, same conditions)
```

- KPI `overdue` overlay: `status NOT IN (Completed, Cancelled)` AND
  `custom_delayed_by > 0`.
- KPI `critical`: same but `custom_delayed_by >= 15`.
- KPI `completed`: forces `status = Completed` (ignores global Status filter).
- KPI `today`: `DATE(exp_start_date) = CURDATE()`.
- `tab=all` requires `can_view_all()`, else `PermissionError`.
- Employee filter outside scope → `1 = 0` (empty, not an error).

**Delay buckets** (shared constant `DELAY_RANGES`): `1-5`, `6-10`, `11-14`,
`15+` days.

### 10.8 Available employees calculation

Endpoint `get_available_employees(days)`; window clamped 1–30 (default 7).
Access: `can_view_employees()` — **PM, Task Manager, Main Manager, Level 1**;
HR roles and employees get `PermissionError` and the panel is hidden.

**Standard rule:**
```
CANDIDATES = users assigned to tasks in your dashboard scope
           + users with an open Project-level ToDo on your scope projects
           + your active direct & indirect reports (excluding yourself)
BUSY       = any user with an unfinished task (not Completed/Cancelled)
             — global, regardless of due date
AVAILABLE  = CANDIDATES − BUSY − (on leave for the whole window)
```
- Completed tasks don't make a user busy; no assigned tasks = available.
- Leave: excluded only if approved Leave Application / submitted "On Leave"
  Attendance covers **every** day in the window.

**Level 1 rule (`_get_level_1_available_employees`):**
```
Active Employee with linked enabled User
  − (on leave for the whole window)
  − (has any unfinished assigned task)
```

### 10.9 My Projects

`get_my_projects(from_date, to_date)`:
- Scope by role (Level 1/Task Manager → all; Main Manager → tree; PM/HR → own
  lead/HR; employees → `[]`).
- Optional creation-date range filter.
- Per project returns `total_tasks`, `open_tasks`, `overdue_tasks`
  (excluding Cancelled).

### 10.10 My Timesheets

`my_timesheets.get_my_timesheets(...)`:
- Restricts to Timesheets owned/created by or linked to the current
  user/employee, `docstatus < 2`.
- Filters: date range (based on `from_time`/creation), project, status
  (Draft/Submitted), search across task/project/activity/status/description.
- Returns entries page, totals (count + hours), summary (week/month hours,
  total entries, distinct projects), and project list for the dropdown.
- Pagination limit clamped 1–200 (default 50).

### 10.11 List-view visibility

`public/js/list_visibility.js` (registered via `doctype_list_js` for Task and
Project) mirrors the dashboard scope on the standard desk list views:

- **Unrestricted:** Administrator / Task Manager / Level 1 → no extra filter.
- **Main Manager / PM / HR:** resolves project list from `get_my_projects`,
  then:
  - Task list: own assignments (`_assign`, `completed_by`) **OR**
    `project IN (scope projects)`.
  - Project list: `name IN (scope projects)` (or an impossible filter if none).
- **Employee:** Task → own `_assign`/`completed_by`; Project → own `_assign`.
- Scope cached per session; while resolving, an impossible `__resolving__`
  filter prevents unrestricted flash.
- Header "X of Y" count is overridden to count within scope.
- Fails closed to Employee scope on any error.
- Client-side only (does not change server permissions); list view only.

### 10.12 Project link query

`integrations/project_query.py` — custom query for the Task `project` link:
- Administrator → all projects.
- Others → only projects where they are assigned (Project `_assign`), Project
  Lead, Project HR, or in the Project User table. Task assignments do **not**
  add projects.
- Registered on Task form via `task_project_query.js`.

---

## 11. Backend API reference

All endpoints are `@frappe.whitelist()`.

### Task Management page
Prefix: `task_custom_app.task_custom_app.page.task_management.task_management.`

| Method | Args | Returns |
|---|---|---|
| `get_dashboard_context()` | — | role UI context (`scope_label`, `can_view_all`, `can_view_team`, `is_project_manager`, `is_level_1`, `can_view_employees`, `employee_name`) |
| `is_level_1_user()` | — | bool |
| `get_dashboard_data(...)` | project, employee, status, priority, from_date, to_date | total/today/overdue/critical/completed counts |
| `get_priority_data(...)` | same filters | `[{custom_task_priority, count}]` incl. Unassigned |
| `get_delayed_tasks(delay_range, ...)` | delay_range + filters | delayed task rows |
| `get_upcoming_tasks(days, ...)` | days + filters | task rows + `days_remaining` |
| `get_deadline_chart_data(days, ...)` | alias of upcoming | same |
| `get_delay_chart_data(...)` | filters | 4 bucket counts |
| `get_task_list_data(tab, kpi_view, ..., limit, offset)` | tab: my/team/all; kpi_view: ''/overdue/critical/completed/today | `{rows,total,limit,offset,tab,kpi_view}` |
| `get_project_filter_options()` | — | `[{value,label}]` |
| `get_employee_filter_options()` | — | `[{value,label}]` |
| `get_my_projects(from_date, to_date)` | optional dates | project rows + counts |
| `get_available_employees(days=7)` | days 1–30 | available user rows |
| `hr_user_query(...)` | link-search args | HR-role users only |

### Task progress
`task_custom_app.integrations.task_progress.*`

| Method | Purpose |
|---|---|
| `get_progress_context(task)` | context for dialog (requires Task write) |
| `save_progress_update(task, progress_status, time_logs, note, work_description)` | save status + upsert Draft Timesheet rows |
| `create_master(doctype, value)` | create Status / Activity Type inline |

### Task activity
`task_custom_app.integrations.task_activity.get_activity_log(task)` — work log
from Timesheet Details (requires Task read).

### Task/Project integration
- `task_custom_app.integrations.project_query.project_query(...)` — Task
  project link query.
- `task_custom_app.integrations.project_user_permission.*` — doc-event hooks.
- `task_custom_app.integrations.task_notification.*` — doc-event hooks.
- `task_custom_app.integrations.task_assignment.assign_document_to_creator` —
  doc-event hook.

### My Timesheets
`task_custom_app.task_custom_app.page.my_timesheets.my_timesheets.get_my_timesheets(...)`

---

## 12. Hooks and document events

### `after_migrate` (all run on every migrate; idempotent)

```
add_two_fields_External_customer
add_delayed_by_field
add_days_field
add_fields_on_task
add_project_lead_field
add_hr_field_on_project
add_level_1_field_on_user
backfill_completed_by
add_activity_log_fields
add_timesheet_work_description_field
add_task_work_description_field
```

### `doctype_js`

| DocType | Scripts |
|---|---|
| Task | `task_custom.js`, `task.js`, `task_progress.js`, `task_activity_log.js`, `task_project_query.js` |
| Project | `project_custom.js` |

### `doctype_list_js`

| DocType | Script |
|---|---|
| Task | `list_visibility.js` |
| Project | `list_visibility.js` |

### `doc_events`

| DocType | Event | Handlers |
|---|---|---|
| Task | `after_insert` | `task_notification.on_task_created`, `task_assignment.assign_document_to_creator` |
| Task | `before_save` | `task_notification.on_task_save` |
| Project | `after_insert` | `task_assignment.assign_document_to_creator` |
| ToDo | `after_insert` | `task_notification.on_todo_created`, `project_user_permission.on_todo_created` |
| ToDo | `on_update` | `project_user_permission.on_todo_updated` |
| ToDo | `on_trash` | `project_user_permission.on_todo_removed` |

### `add_to_apps_screen`

App launcher entry "Task Management" → `/desk/task-management`.

---

## 13. Patches

Located in `task_custom_app/patches/`. All are idempotent (check before
create/update).

| Patch | What it does |
|---|---|
| `add_two_fields_External_customer.py` | Creates `Task.custom_customer` |
| `add_delayed_by_field.py` | Creates `Task.custom_delayed_by` |
| `add_days_field.py` | Creates `Task.custom_days` |
| `add_fields_on_task.py` | Creates the Task Management Details section, priority, action, progress-status fields |
| `add_project_lead_field.py` | Creates Project "Task Management" section + `custom_project_lead` |
| `add_hr_field_on_project.py` | Creates `Project.custom_hr_user` |
| `add_level_1_field_on_user.py` | Creates `User.custom_level_1` |
| `backfill_completed_by.py` | Backfills `Task.completed_by` from closed ToDos |
| `add_activity_log_fields.py` | Removes old activity-log fields; adds `Timesheet Detail.custom_progress_status` |
| `add_timesheet_work_description_field.py` | Adds `Timesheet Detail.custom_work_description`; backfills from `description` |
| `add_task_work_description_field.py` | Adds `Task.custom_work_description` |

> Note: `backfill_completed_by` and `add_activity_log_fields` are wired in
> `hooks.after_migrate` only (not in `patches.txt`). The rest run through both
> mechanisms — harmless because they are idempotent.

---

## 14. Frontend scripts reference

| File | Loaded on | Responsibility |
|---|---|---|
| `task_custom.js` | Task form | priority↔status, customer autofill, action↔priority, days/delay calc, assignment conflict warning, auto self-assign & uncheck-remove |
| `task.js` | Task form | makes Progress Status & Task Priority mandatory; standard status read-only; work description read-only |
| `task_progress.js` | Task form | "+ Add Progress Update" button + dialog (grid, inline masters, work description editor) |
| `task_activity_log.js` | Task form | Activity Log sidebar section + details dialog |
| `task_project_query.js` | Task form | scoped Project link query |
| `project_custom.js` | Project form | HR-only dropdown query for `custom_hr_user` |
| `list_visibility.js` | Task & Project list | role-based list scoping + count override |

### Field logic in `task_custom.js`

- `status = Completed` → `custom_task_priority = Completed`.
- `custom_task_status = Closed` → `status = Completed`.
- External project → show/fill `custom_customer`; otherwise hide/clear.
- Priority → Action mapping (Completed→Bravo!!, Important-Urgent→Do it First,
  Important-Not Urgent→Schedule it, Not Important-Urgent→Delegate it,
  Not Important-Not Urgent→Hold/Delete).
- `custom_days` = max(0, today − exp_start_date) in calendar days.
- `custom_delayed_by` = max(0, today − exp_end_date) in calendar days
  (0 when priority is Completed).

---

## 15. Security model

1. **Server is authoritative.** Every dashboard/list API recomputes scope from
   the session user. Hiding UI is cosmetic.
2. **Filters only narrow.** Project/Employee/Status/Priority/date filters are
   AND-ed with the authorized scope.
3. **`tab=all`** raises `PermissionError` for non-Main/Task-Manager/Level-1.
4. **Fail-closed defaults:** PM/HR with no projects, Main Manager with no
   Employee record, or no Employee record at all → only own assigned tasks.
5. **SQL safety:** all values use named `%(param)s` placeholders; assignment
   matching uses `JSON_CONTAINS` + `JSON_QUOTE` (exact user ID, no partial
   matches).
6. **Availability API** raises `PermissionError` for disallowed roles.
7. **List-view scoping** is client-side only (does not change DocType
   permissions); a direct API call could bypass it. Hard server enforcement
   would require `permission_query_conditions` (not implemented by design).
8. **Auto User Permissions** on Project assignment add real row-level
   restrictions for assigned users.

---

## 16. Setup checklist (one-time)

```bash
bench --site <site> migrate
bench build --app task_custom_app
bench clear-cache
```

Then in the UI:

| # | Step | Where |
|---|---|---|
| 1 | Give the top manager **Main Manager** role | User → Roles |
| 2 | Give leads **Project Manager** role | User → Roles |
| 3 | Give the HR person existing **HR Manager** / **HR User** role | User → Roles |
| 4 | (Optional) enable **Level 1** for unrestricted access | User → `custom_level_1` |
| 5 | Employees: no special role needed | — |
| 6 | Set **Project Lead** on every project | Project → Task Management → Project Lead |
| 7 | Set **HR** on projects HR should see (HR users only) | Project → Task Management → HR |
| 8 | Create the top manager's **Employee** record with `user_id` | Employee form |
| 9 | Set **Reports To** chain (e.g. Renu → Nilesh → Vikas) | Employee form |

Rules:
- Every project must have a Project Lead or HR, else it is invisible via
  project scope.
- Project Lead ≠ HR — a project can have both.
- The reporting chain must reach the Main Manager.
- **Task Manager / Level 1 = full access** — grant sparingly.

---

## 17. Testing / verification matrix

Run as each role after `bench build` + hard reload.

| Check | Employee | Project Manager | HR | Main Manager | Task Manager / Level 1 |
|---|---|---|---|---|---|
| KPI titles | My … | Project … | Project … | All … | All … |
| Default tab | My | Team | Team | All | All |
| Tabs visible | My | My, Team | My, Team | My, Team, All | My, Team, All |
| `tab=all` API | PermissionError | PermissionError | PermissionError | OK (tree) | OK |
| Project dropdown | Own projects | Own lead projects | Own HR projects | Tree projects | All |
| Employee dropdown | Self | Project workers + self | Project workers + self | Reporting tree | All active |
| My Projects | hidden | own lead | own HR | team projects | all |
| Available Employees | hidden | visible | hidden | visible | visible |
| Click Total/Today/Overdue/Critical/Completed | table total = KPI | = | = | = | = |
| Project + Status filter | all widgets sync | = | = | = | = |
| Employee filter outside scope | no rows | no rows | no rows | n/a | n/a |
| Row click | Task form | = | = | = | = |
| Priority donut sum | = Total KPI | = | = | = | = |
| Delay buckets | = delayed list | = | = | = | = |

**Assertion rule:** for every role and filter combination, each KPI number must
equal the table total after clicking that KPI.

Progress workflow test:
1. Open a Task → "+ Add Progress Update" → add a row (activity, from, to),
   set status → save → confirm Draft Timesheet created and Activity Log shows
   the entry.
2. Set Progress Status = **Closed** → Task becomes Completed and
   `completed_by` is set.

List-view test: `/app/task` and `/app/project` show the same slice as the
dashboard; header count matches filtered rows.

---

## 18. Known limitations & notes

1. **Completed KPI ignores the global Status filter** (so Status=Open doesn't
   zero out Completed). Documented behaviour.
2. **Team tab == All for managers** (no reporting-tree filter on the team tab);
   acceptable by design.
3. **`get_dashboard_data` runs multiple COUNT queries** (could be combined).
4. **List-view scope is client-side only** — not a hard server permission.
   Kanban/Calendar/Gantt, workspace cards and global search counts are not
   filtered.
5. **Role changes take effect after browser reload**; scope cached per session.
6. **Available Employees standalone page uses a fixed 7-day window**.
7. **Patches run via both hooks and patches.txt** (idempotent, harmless).
8. Older docs referenced `settings`/`/desk/task`; current sidebar uses
   **Timesheet** → `my-timesheets` and **Dashboard** → `task-management`.

---

## 19. Troubleshooting / FAQ

**Q — Why does a user see no projects?**
Every project needs a Project Lead or HR; a project with neither is invisible
via project scope. Also verify the user's role is saved and browser reloaded.

**Q — Why is the Main Manager's dashboard empty?**
Check the Employee record has `user_id` set and a valid `reports_to` chain.
Without it the reporting tree (and thus project scope) is empty.

**Q — Main Manager vs "Projects Manager"?**
Use our **Main Manager** role. ERPNext's "Projects Manager" is unrelated.

**Q — HR vs Project Lead?**
They are independent. HR uses `custom_hr_user`; leads use
`custom_project_lead`. A project can have both.

**Q — Why doesn't the employee filter show someone?**
They're outside your scope (check `reports_to` / project assignment) or their
Employee record has no `user_id`.

**Q — Why does clicking a KPI show a different count than the card?**
It shouldn't — both use the same conditions. If they differ, run
`bench clear-cache` and hard-reload; verify `custom_delayed_by` is populated.

**Q — Task shows Completed but not under the completer?**
ERPNext clears `_assign` on completion. The app records `completed_by`; run
migrate to backfill historical tasks.

**Q — Available Employees is missing.**
Only Main Manager, Task Manager, Project Manager and Level 1 see it — HR and
employees don't (panel hidden + API `PermissionError`).

**Q — Progress update won't save.**
Each row needs Activity Type + From Time + To Time (or Hours); To must be after
From; a Draft Timesheet must keep at least one row.

**Q — Where is time data stored?**
In standard ERPNext **Timesheet** / **Timesheet Detail** records (Draft until
submitted). The app adds `custom_work_description` and `custom_progress_status`
on the detail rows.

---

## 20. File map

| File | Role |
|---|---|
| `task_custom_app/hooks.py` | All registrations (patches, JS, doc events, app screen) |
| `task_custom_app/patches.txt` | Post-model-sync patch list |
| `task_custom_app/patches/*.py` | Custom-field creation + backfills |
| `task_custom_app/integrations/task_assignment.py` | Auto-assign creator |
| `task_custom_app/integrations/task_notification.py` | Notifications + `completed_by` |
| `task_custom_app/integrations/task_progress.py` | Progress dialog backend (Timesheet) |
| `task_custom_app/integrations/task_activity.py` | Activity Log data |
| `task_custom_app/integrations/project_query.py` | Task project link query |
| `task_custom_app/integrations/project_user_permission.py` | Auto User Permissions |
| `task_custom_app/task_custom_app/doctype/status/*` | Status master DocType |
| `task_custom_app/task_custom_app/page/task_management/*` | Main dashboard (.js/.py/.css/.json) |
| `task_custom_app/task_custom_app/page/my_projects/*` | My Projects page |
| `task_custom_app/task_custom_app/page/my_timesheets/*` | My Timesheets page |
| `task_custom_app/task_custom_app/page/available_employees/*` | Available Employees page |
| `task_custom_app/public/js/task_custom.js` | Task form logic + assignment UX |
| `task_custom_app/public/js/task.js` | Task form mandatory/read-only rules |
| `task_custom_app/public/js/task_progress.js` | "+ Add Progress Update" dialog |
| `task_custom_app/public/js/task_activity_log.js` | Activity Log sidebar |
| `task_custom_app/public/js/task_project_query.js` | Scoped Project link |
| `task_custom_app/public/js/project_custom.js` | HR-only dropdown |
| `task_custom_app/public/js/list_visibility.js` | Desk list-view scoping |

---

*For deeper dashboard internals see `TASK_MANAGEMENT.md`; for plain-language
role visibility see `DASHBOARD_ROLES_AND_VISIBILITY.md` and
`LIST_VIEW_ROLES_AND_VISIBILITY.md`.*
