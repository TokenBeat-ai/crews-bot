# Dashboard

A local web page that shows saved task records and your workflows. The running service observes registered native executions and dispatches only explicit user replies. Observation itself never calls a model. See [native synchronization](SYNCHRONIZATION.md). Terminology: [terminology](../general/terminology.md).

## Run it

```sh
python3 dashboard/serve.py --tasks <workspace>/tasks.json --workflows <workspace>/workflows.json --dashboard <workspace>/dashboard.html
```

Open the printed address (default `http://127.0.0.1:18761/dashboard.html`). The server listens on `127.0.0.1` only. After changing `serve.py`, restart it; reloading the page only re-reads records.

To render without serving, use `render_dashboard.py` (same arguments, `--output` instead of `--dashboard`) or `publish_snapshot.py`, which keeps the previous page if validation fails.

## Behavior

- **[Schedule](SCHEDULES.md)** shows today’s scheduled work and all Codex schedules when enabled. Review runs, check off individual occurrences and link chats locally. Associated tasks appear automatically.

- **All tasks** use exactly Not started, In progress, Pending and Completed. Pending includes review, input/permission waits and unknown/failure cases; Next step/details retain the specific reason. Acceptance remains explicit.
- **Automatic native observation** runs independently of the browser. Task details provides a durable reply queue; old results and unsent drafts survive updates.
- **Refresh** retrieves matching results for registered direct Grok tasks when connected and registered native Claude tasks, runs configured Codex local usage collection, then renders saved records. It never sends a new task or calls a model. Ordinary browser reload only displays the saved page.
- **Remove from dashboard** deletes the task record from view (a backup is written next to `tasks.json`). It does not stop work or delete outputs. The dashboard cannot mark tasks complete; the coordinator does that after verifying outputs.
- **Getting started** opens automatically for an empty workspace the first time. The choice is remembered per workspace in the browser.
- **Prepare to run** builds a prompt for an existing workflow. The user copies it and sends it; nothing runs until then.
- Links: `#create` (Getting started), `#run?workflow=<ID>` (prepare a workflow), `#workflows?focus=<ID>` (highlight a workflow). IDs are URL-encoded.

## tasks.json

```json
{
  "instruction_target_name": "optional: name of the conversation that receives copied prompts",
  "tasks": [
    {
      "id": "T20261125-01-Planning-Team-sharing",
      "title": "Sample: Three-step plan",
      "status": "review",
      "next": "Review the plan and mark changes",
      "verified_at": "2026-11-25T10:30:00+08:00",
      "evidence": "plan.md has three steps with completion criteria",
      "artifact": "runs/T20261125-01/plan.md",
      "is_example": true
    }
  ]
}
```

| Field | Required | Meaning |
|---|---|---|
| `id`, `title`, `status`, `next`, `verified_at`, `evidence` | yes | Identity, status, next step, last real verification time, evidence for the status |
| `artifact` | no | Output file; `.md` and `.txt` can be previewed |
| `task_url` / `execution_url` | no | Real link to where the task runs, as returned by the host |
| `execution_provider`, `thread_id` | no | For Codex: a `codex` provider with a real thread ID produces an Open task link |
| `work_type` | no | Groups tasks by type; defaults to Other work |
| `user_priority`, `due_at`, `blocks_count`, `waiting_since` | no | Sorting: user priority, due date, blocking impact, time waiting |
| `started_at`, `has_started` | no | Distinguishes Not started from Pending |
| `is_example` | no | Marks sample tasks |

## workflows.json

A list of workflow entries. Built-in workflows from `example.workflows.json` are added automatically; your entries are kept as they are.

| Field | Required | Meaning |
|---|---|---|
| `id`, `name`, `category`, `purpose`, `path` | yes | ID ends in a number (`WF-OPS-012`); `path` points to the control file |
| `source` | no | `created` or `imported` for your own workflows |
| `builtin` | no | `true` only for workflows shipped with the package |
| `is_example`, `purpose_type` | no | Sample workflow; `reference` or `test` |
| `availability`, `verified_at`, `missing_requirements` | no | `not_checked`, `needs_configuration` or `ready` (with the check time) |
| `tested_at`, `created_at` | no | Successful trial time; creation time |

A personal index can replace the list: `{"scope": "personal", "index_path": "...", "overrides": [...]}` reads workflows from a Markdown table and never filters them by the built-in list.

## Claude Code task management

See [CLAUDE-CLI.md](CLAUDE-CLI.md) for explicit task launch, native background execution, continuation, permissions and recovery. Dashboard Refresh observes registered Claude tasks and updates their transcript-reported model/token snapshots; it never dispatches them. Details and Statistics include known Claude tokens, while unconfigured prices remain unavailable. Native permissions are resolved in Claude Code, not on the Dashboard.

## Tests

```sh
python3 -m unittest discover -s dashboard/tests
```

## Task–Chat relationships

See [TASK-CHATS.md](TASK-CHATS.md) for explicit history links, primary navigation, safe queued replies, migration and shared usage reconciliation. This capability does not authorize native dispatch or live data migration.

## Dashboard navigation

Open **Tasks** to review work or **Schedule** to check upcoming runs when enabled.
Under **Resources**, choose **Workflows**, **Skills**, **Agents** or **Folders**.
Use **Usage** to switch between **Details** and **Statistics**.
**Getting Started** is in the header.

The Skills page lists local instructions from approved folders. Review detected
folders before including them. Agents need access to a skill and its dependencies
to use it. Workflows describe reusable processes and can reference project files.

For local file organization, open **Resources → Folders**. Select a folder,
review the organization plan and confirm changes before applying them.
See the [project materials contract](../docs/project-materials-contract.md).
