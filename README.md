### Task Custom App

Task realted Customization

### Documentation

See [`DOCUMENTATION.md`](DOCUMENTATION.md) for the complete reference (features,
data model, screens, workflows, roles, APIs, hooks, patches, deployment and
testing). Topic-specific guides: `TASK_MANAGEMENT.md`,
`DASHBOARD_ROLES_AND_VISIBILITY.md`, `LIST_VIEW_ROLES_AND_VISIBILITY.md`.

### Installation

You can install this app using the [bench](https://github.com/frappe/bench) CLI:

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app $URL_OF_THIS_REPO --branch version-16
bench install-app task_custom_app
```

### Contributing

This app uses `pre-commit` for code formatting and linting. Please [install pre-commit](https://pre-commit.com/#installation) and enable it for this repository:

```bash
cd apps/task_custom_app
pre-commit install
```

Pre-commit is configured to use the following tools for checking and formatting your code:

- ruff
- eslint
- prettier
- pyupgrade

### License

mit
