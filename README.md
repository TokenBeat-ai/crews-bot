# Crews Bot

**Manage Codex, Grok Bot and Claude Code tasks in one dashboard.**

When work is spread across agent conversations, it is easy to lose track of progress, next steps and outputs. Crews Bot gives your agent a method for arranging and checking work, a local dashboard that shows every task in one place, and a simple format for saving methods you want to reuse.

<!-- DEMO VIDEO: add the 60–90 second demo here (link or embedded GIF). -->

![Crews Bot supports Codex, Grok Bot and Claude Code tasks](docs/images/crews-bot-social-preview.jpg)

![Task dashboard with fictional sample data](docs/images/dashboard-overview.jpg)

*Screenshots use fictional sample data. The social preview is a simplified illustration of the task panel.*

## What you get

| Part | What it does |
|---|---|
| Coordinator method | Tells your agent how to take a goal, confirm parameters, arrange execution, verify outputs and report back |
| Dashboard | A local web page showing task status, next steps and outputs, with on-demand status and result retrieval for connected Grok Bot and Claude Code tasks |
| Grok Bot executor | Codex coordinates; an explicitly selected Grok Bot executes. Send tasks and retrieve matching results and attachments through the local CLI |
| Claude Code executor | Run multiple native CLI tasks in separate directories, open their Terminal sessions, retrieve results and continue the right conversation |
| Token Usage | Task-level token details, models, estimated costs and usage charts |
| Workflow format | One file per reusable method: inputs, steps, outputs, acceptance. Describe or import your own |
| Sample workflow | *Three-step plan*, with fictional materials, so you can try the full loop in a few minutes |
| Installer | Installs fixed versions, keeps your data separate, updates and rolls back |

Two concepts: a **task** is a specific piece of work; a **workflow** is a reusable method. Running a workflow creates a task.

## Requirements

- An agent host that can read and write local files. [Codex is the supported coordinator host](docs/hosts.md). Grok Bot and Claude Code are supported task executors; support for Claude Code as the coordinator host remains in development.
- Python 3.12 or newer. No other packages.
- Your own model account. Crews Bot is free; the models and tools your agent uses are not.

## Install

Send this to your agent:

```text
Install Crews Bot from https://github.com/TokenBeat-ai/crews-bot by following INSTALL.md.
Preserve any existing data. Register the Crews Bot skill, then open the dashboard and show me Getting started.
Reply in my language.
```

Or do it yourself: see [INSTALL.md](INSTALL.md).

After installation, select **Crews Bot** in a new Codex chat to start or return to your saved workflows and tasks.

## Try it

![The three getting-started options](docs/images/getting-started.jpg)

- **Try a sample task: Three-step plan** — your coordinator delegates a fictional plan to a separate Chat when supported and authorized, brings it back for review, and offers continuation now or later. Finish by finding the result and usage on the Dashboard. The sample uses English throughout. No invitations are sent or extra paid services used; normal host/model usage may apply.
- **Describe a workflow** — tell your agent a method you repeat; it structures and saves it.
- **Import workflow** — add a method you already have.

To run a saved workflow, choose **Prepare to run**, edit the prompt if needed, copy it and send it to your agent. Copying does not start anything.

![Preparing a prompt for a saved workflow](docs/images/workflow-prompt.jpg)

## Grok Bot support

Keep Codex as your coordinator and choose Grok Bot for a task: **“Assign this task to Grok Bot.”** After you connect your account, the coordinator lists your Bots, sends the task to the selected Bot, and records it in the same Dashboard as your Codex tasks.

Click **Refresh dashboard** to retrieve matching replies and attachments. The coordinator reviews the results before marking the task complete. Grok task-level tokens, model and cost are currently unavailable.

This direct CLI integration uses an undocumented backend protocol and has been tested on macOS. Some historical or asynchronous deliveries need an explicitly verified association. See [Grok Bot setup and supported behavior](dashboard/GROK-CLI.md).

## Claude Code support

Keep Codex as your coordinator and say **“Assign this task to Claude Code.”** Crews Bot registers the task, starts a native background session and returns control to the coordinator. Multiple tasks can run in their own directories; there is no fixed two-task limit.

On macOS, dispatch requests a separate Terminal attached to that task. Native permission decisions stay in Claude Code. Ask the coordinator for progress or results, or click **Refresh dashboard**, to retrieve the registered session's status and saved outputs without sending the task again. Continue through the coordinator after reviewing and accepting the previous output.

Use your existing Claude Code account/model route and complete native trust setup for the dedicated task workspace. Tested CLI versions are **2.1.335 and 2.1.336**; other versions fail the compatibility check. Model/provider compatibility and tool permissions still apply. Dashboard replies, automatic messages into an ended coordinator chat, and guaranteed foreground Terminal visibility are not included. See [Claude Code setup and supported behavior](dashboard/CLAUDE-CLI.md).

## Token Usage

See token usage alongside your tasks. **Details** shows input, cached input, non-cached input and output tokens, the model used, and estimated token cost.

![Token usage details with fictional sample data](docs/images/token-usage-details.jpg)

Switch to **Statistics** to see totals and charts grouped by task or task type. Choose tokens or estimated cost to compare usage.

![Token usage statistics with fictional sample data](docs/images/token-usage-statistics.jpg)

With local Codex usage collection configured, **Refresh dashboard** also reads the latest usage for linked tasks and saves it locally. It does not call a model or consume tokens. Tasks with missing usage remain visible with an explanation.

Registered Claude Code tasks also show transcript-reported model names and tokens in Details and Statistics. Repeated message records are deduplicated; cached input is included in the total. Missing or inconsistent records remain unavailable, and subagent usage may be absent. Claude Code reference pricing is not yet configured.

Costs are estimates based on standard API rates, not subscription charges or provider bills. See the [dashboard guide](dashboard/README.md) for setup and supported data.

## What it is not

- Not an autonomous background agent. Your host runs the work; the dashboard shows saved records and refreshes only when you ask.
- Not a hosted dashboard service. Task records and downloaded outputs are stored on your machine.
- Not a workflow library yet. This release ships one sample workflow; more will be added over time.

## Documentation

- [Install](INSTALL.md) · [Update and roll back](UPGRADE.md) · [Host support](docs/hosts.md)
- [Getting started (for your agent)](general/getting-started.md) · [Coordinator method](general/router-method.md) · [Workflow authoring](general/workflow-authoring.md)
- [Dashboard](dashboard/README.md) · [Terminology](general/terminology.md) · [Changelog](CHANGELOG.md)

## Contributing and license

Contributions are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md). Report security issues as described in [SECURITY.md](SECURITY.md).

Licensed under the [Apache License 2.0](LICENSE). Copyright 2026 TokenBeat AI.
