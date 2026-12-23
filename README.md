<p align="center">
  <img src="docs/images/crews-bot-logo.png" width="56" height="56" alt="C.B"> <img src="docs/images/crews-bot-wordmark.svg" width="228" height="56" alt="Crews.Bot">
</p>

<p align="center">
  <a href="LICENSE"><img src="docs/images/badge-license-apache-2.svg" alt="License: Apache-2.0"></a>
  <a href="INSTALL.md"><img src="docs/images/badge-python.svg" alt="Python: 3.12+"></a>
  <a href="dashboard/README.md"><img src="docs/images/badge-dashboard-local.svg" alt="Dashboard: Local"></a>
  <a href="docs/hosts.md"><img src="docs/images/badge-codex.svg" alt="Codex"></a>
  <a href="dashboard/CLAUDE-CLI.md"><img src="docs/images/badge-claude-code.svg" alt="Claude Code"></a>
  <a href="dashboard/GROK-CLI.md"><img src="docs/images/badge-grok-bot.svg" alt="Grok Bot"></a>
</p>

<p align="center"><strong>Run your AI crew, build a 100x team.</strong> Manage business tasks across multiple AI agents.</p>

<p align="center"><a href="#get-started">Get started</a> · <a href="#one-task-multiple-chats">See the workflow</a> · <a href="#see-what-runs-today">Schedule</a> · <a href="#documentation">Docs</a></p>

![Crews Bot local task dashboard](docs/images/dashboard-overview.jpg)

## Built for business leaders

For founders and product, marketing, growth and operations leaders who work with AI agents. Crews Bot connects business tasks, agent Chats and outputs in a local dashboard, so you can see progress, review results and pick up where you left off.

- **Research & product:** organize competitor research, user feedback and requirements.
- **GTM & marketing:** bring audience research, lead lists, channel analysis and outreach drafts into one task.
- **Content:** connect research, writing, review and final copy or video scripts.

Use Codex to coordinate and Codex, Claude Code or Grok Bot to execute supported tasks. Bring your own methods and agent accounts.

## Get started

- An agent host that can read and write local files. [Codex is the supported coordinator host](docs/hosts.md). Grok Bot and Claude Code are supported task executors; support for Claude Code as the coordinator host remains in development.
- Python 3.12 or newer. No other packages.
- Your own model account. Crews Bot is free; the models and tools your agent uses are not.

Send this to your agent:

```text
Install Crews Bot from https://github.com/TokenBeat-ai/crews-bot by following INSTALL.md.
Preserve any existing data. Register the Crews Bot skill, then open the dashboard and show me Getting started.
Reply in my language.
```

Or do it yourself: see [INSTALL.md](INSTALL.md).

After installation, select **Crews Bot** in your Codex coordinator Chat to start or return to your saved workflows and tasks. The startup flow verifies the coordinator and pins it when supported, preserving your chosen title and existing pins.

Your startup response includes an **Open Dashboard** link. Use the coordinator Chat to arrange work, each task’s **Open primary Chat** link to continue its conversation, and the Dashboard to review progress and outputs. Existing coordinator Chats can load these rules by invoking the updated skill again.

Start with **Three-step plan** in Getting started. Follow the coordinator, review the result, and find the task and its recorded usage in the Dashboard. You can also describe or import your own workflow.

## One task, multiple chats

Manage work across **Codex, Claude Code and Grok Bot** in one task dashboard. Keep planning, implementation and review conversations linked to the same Task, with a name and activity status for each Chat. Choose a primary Chat as the default entry point without losing earlier conversations or their recorded usage. Execution bindings remain separate from that choice.

![One Task with planning, implementation and review Chats](docs/images/task-chat-management.jpg)

The task shown links planning, implementation and review Chats, with a primary Chat as the return point.

## See what runs today

Open **Schedule → Today** to see what's coming up, open the chat behind a run, and check off what you've reviewed. A checkmark applies only to that occurrence. Switch to **All Schedules** to see the next run across your Codex automations, including paused schedules at the end.

For example, a marketing team might see these entries in **All Schedules**.

| Schedule | Type | Next run | Where to review |
| --- | --- | --- | --- |
| Campaign check-in | Heartbeat | Today, 09:00 | Original chat |
| Weekly sales report | Cron | Friday, 15:00 | Each run's own chat |
| Launch checklist | Heartbeat | Paused | Original chat |

**Linked Chat** opens the conversation. If that chat belongs to a task, **Linked Task** opens the task card. Review its status, agent, due date and next step at a glance when available. A completed task can still have an active schedule.

If a schedule has no chat, choose **Link a Chat** to add a local reference. **Refresh dashboard** updates both views. Crews Bot reads schedules locally. Create, edit or pause them in Codex.

[Enable Schedule on your local dashboard](dashboard/SCHEDULES.md)

## Plan your day

Open **My Day** to see open Tasks alongside personal to-dos. Type a plan or use device dictation. Timed entries appear in Calendar. Recurring entries show the next open occurrence in the list and each occurrence on the calendar. Only request a Schedule when an agent should run at a specific time.

[Personal planning](workflows/my-day/README.md) uses Hong Kong time and stores plans and undo history locally in a separate SQLite database. Keep that database private. Google Calendar import is not available.

## Understand token usage

See how many tokens each Task uses across its linked Chats, alongside estimated cost. Compare tasks to understand where your token usage goes and which work consumes the most. **Details** shows input, cached input, non-cached input and output tokens, the model used, and estimated token cost.

Switch to **Statistics** to see totals and charts grouped by task or task type. Choose tokens or estimated cost to compare usage.

![Token usage statistics with fictional sample data](docs/images/token-usage-statistics.jpg)

With local Codex usage collection configured, the service reads usage for linked Chats every 60 seconds; **Refresh dashboard** can also update it on demand. Available observations are summed by Task, and repeated sources are counted once in the overall total. It does not call a model or consume tokens. Tasks with missing usage remain visible with an explanation.

Registered Claude Code tasks also show transcript-reported model names and tokens in Details and Statistics. Repeated message records are deduplicated; cached input is included in the total. Missing or inconsistent records remain unavailable, and subagent usage may be absent. Claude Code reference pricing is not yet configured.

Costs are estimates based on standard API rates, not subscription charges or provider bills. See the [dashboard guide](dashboard/README.md) for setup and supported data.

## Reuse workflows

A **Task** is a piece of work; a **Chat** is a conversation linked to it. A **workflow** is a reusable method with inputs, steps, outputs and acceptance criteria. Choose **Prepare to run**, review the prompt and send it to your agent. Copying does not start a task.

## Support and limits

Codex is the supported coordinator; Codex, Claude Code and Grok Bot can execute tasks within their [documented support boundaries](docs/hosts.md). The Dashboard runs locally; agent execution and provider data handling depend on your tools and accounts.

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
