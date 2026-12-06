# Crews Bot

**Your dashboard for managing multiple agent tasks.**

When work is spread across agent conversations, it is easy to lose track of progress, next steps and outputs. Crews Bot gives your agent a method for arranging and checking work, a local dashboard that shows every task in one place, and a simple format for saving methods you want to reuse.

Supports **Codex, Grok Bot and Claude Code** tasks.

![Task dashboard grouped by work type with fictional sample data](docs/images/dashboard-overview.jpg)

*Screenshots use fictional sample data.*

## One task, multiple Chats

Manage work across **Codex, Claude Code and Grok Bot** in one task dashboard. Keep planning, implementation and review conversations linked to the same Task, with a name and activity status for each Chat. Choose a primary Chat as the default entry point without losing earlier conversations or their recorded usage. Execution bindings remain separate from that choice.

![One Task with planning, implementation and review Chats](docs/images/task-chat-management.jpg)

*Fictional example: “Build team sign-in and permissions” brings together a Codex planning Chat, a Claude Code implementation Chat and a Codex review Chat.*

## Token Usage

See how many tokens each Task uses across its linked Chats, alongside estimated cost. Compare tasks to understand where your token usage goes and which work consumes the most. **Details** shows input, cached input, non-cached input and output tokens, the model used, and estimated token cost.

![Token usage details with fictional sample data](docs/images/token-usage-details.jpg)

Switch to **Statistics** to see totals and charts grouped by task or task type. Choose tokens or estimated cost to compare usage.

![Token usage statistics with fictional sample data](docs/images/token-usage-statistics.jpg)

With local Codex usage collection configured, the service reads usage for linked Chats every 60 seconds; **Refresh dashboard** can also update it on demand. Available observations are summed by Task, and repeated sources are counted once in the overall total. It does not call a model or consume tokens. Tasks with missing usage remain visible with an explanation.

Registered Claude Code tasks also show transcript-reported model names and tokens in Details and Statistics. Repeated message records are deduplicated; cached input is included in the total. Missing or inconsistent records remain unavailable, and subagent usage may be absent. Claude Code reference pricing is not yet configured.

Costs are estimates based on standard API rates, not subscription charges or provider bills. See the [dashboard guide](dashboard/README.md) for setup and supported data.


## What you get

| Part | What it does |
|---|---|
| Coordinator method | Keeps your Codex coordinator easy to find with a pinned Chat, guides task delegation and review, and verifies ownership when you hand coordination over |
| Dashboard | See task progress, next steps, Chat activity and versioned outputs, with automatic observation of registered tasks and an explicit Refresh action |
| Task conversations | Keep related Chats under one task and use Open primary Chat to return to its main conversation |
| Task delivery | Review available outputs and explicitly mark an In Review Task as Completed |
| Grok Bot executor | Codex coordinates; an explicitly selected Grok Bot executes. Send tasks and retrieve matching results and attachments through the local CLI |
| Claude Code executor | Run multiple native CLI tasks in separate directories, open their Terminal sessions, retrieve results and continue the right conversation |
| Token Usage | Task-level token details, models, estimated costs and usage charts |
| Workflow format | One file per reusable method: inputs, steps, outputs, acceptance. Describe or import your own |
| Sample workflow | *Three-step plan*, with fictional materials, so you can try the full loop in a few minutes |
| Installer | Installs fixed versions, keeps your data separate, updates and rolls back |

A **Task** is a piece of work. A **Chat** is a conversation associated with that work; one Task can have several Chats. A **workflow** is a reusable method. Running a workflow creates a Task.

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

After installation, select **Crews Bot** in your Codex coordinator Chat to start or return to your saved workflows and tasks. The startup flow verifies the coordinator and pins it when supported, preserving your chosen title and existing pins.

Your startup response includes an **Open Dashboard** link. Use the coordinator Chat to arrange work, each task’s **Open primary Chat** link to continue its conversation, and the Dashboard to review progress and outputs. Existing coordinator Chats can load these rules by invoking the updated skill again.

## Try it

![The three getting-started options](docs/images/getting-started.jpg)

- **Try a sample task: Three-step plan** — your coordinator delegates a fictional plan to a separate Chat when supported and authorized, brings it back for review, and offers continuation now or later. Finish by finding the result and usage on the Dashboard. The sample uses English throughout. No invitations are sent or extra paid services used; normal host/model usage may apply.
- **Describe a workflow** — tell your agent a method you repeat; it structures and saves it.
- **Import workflow** — add a method you already have.

To run a saved workflow, choose **Prepare to run**, edit the prompt if needed, copy it and send it to your agent. Copying does not start anything.

![Preparing a prompt for a saved workflow](docs/images/workflow-prompt.jpg)


## How work stays connected

Your agents execute the work. Crews Bot keeps registered task activity, outputs and review decisions together in your local workspace. Continue work in the linked native Chat; the Task panel keeps its relationships, results and review actions together.

Task progress follows clear actions: **Not started → In progress → In Review → Completed**. Chat activity appears separately as Running, Idle or Unknown. A Running Chat keeps the Task In progress. Once all linked Chats are Idle and work has started, the Task is In Review. Marking it Completed is an explicit acceptance action.

Task records and downloaded outputs stay on your machine. The included *Three-step plan* helps you try the flow, and reusable workflow files let you add your own methods.

## Documentation

- [Install](INSTALL.md) · [Update and roll back](UPGRADE.md) · [Host support](docs/hosts.md)
- [Getting started (for your agent)](general/getting-started.md) · [Coordinator method](general/router-method.md) · [Workflow authoring](general/workflow-authoring.md)
- [Dashboard](dashboard/README.md) · [Grok Bot guide](dashboard/GROK-CLI.md) · [Claude Code guide](dashboard/CLAUDE-CLI.md)
- [Terminology](general/terminology.md) · [Changelog](CHANGELOG.md)

## Contributing and license

Contributions are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md). Report security issues as described in [SECURITY.md](SECURITY.md).

Licensed under the [Apache License 2.0](LICENSE). Copyright 2026 TokenBeat AI.
