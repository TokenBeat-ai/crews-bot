---
name: crews-bot
description: Start the Crews Bot coordinator, load saved workflows and tasks, and open its local dashboard. Use when the user asks to use Crews Bot or resume its work.
---

# Crews Bot

## Local startup chat naming

When starting the coordinator in a chat, automatically name the current chat `YYYYMMDD-Crews Bot` using the user's local startup date (Asia/Hong_Kong unless the user specifies otherwise), for example `20261126-Crews Bot`. Use the host's thread-title tool, targeting only the current chat; no additional confirmation is needed. Preserve an existing title in this format when resuming the same coordinator chat so its original startup date stays visible. A user-specified title takes precedence. If the host cannot rename chats, report that limitation without claiming success. This naming rule applies to coordinator startup, not requests that only discuss or edit the skill.

## Execution chat naming

Before creating an execution chat, check existing host chats, active task records and available batch records for the user's local date. Allocate an unused daily matter ID `TYYYYMMDD-NN` and name the chat `TYYYYMMDD-NN-Work-category-Specific-task`. Use the registered local coordinator's work categories when present; read its naming/category rules before dispatch. The workflow ID is not the matter ID. Reuse the matter ID across dates and multiple chats for the same matter, distinguishing execution chats by the concrete task suffix. Keep this convention separate from the coordinator startup title above. Pass the complete title to the host creation tool, verify the resulting title, and record the same matter ID in the dashboard and hand-off. Preserve existing unrelated chat titles.

A bare invocation of this skill is a request to start: load the coordinator and saved workspace, open the dashboard, and show the available next actions. Do not ask the user to type a startup command or repeat their intent. Skill selection in an unsent composer is controlled by the host; these instructions apply when the invocation is sent. If the accompanying request only discusses or edits the skill, address that request without unnecessarily starting the coordinator.

Run `python3 <this skill directory>/scripts/start.py`. The adjacent `installation.json` remembers the registered installation; do not guess a default directory or reinstall on each invocation. If registration is missing, explain that `scripts/install_skill.py --root <existing installation>` from the repository completes installation; preserve existing data.

Read the returned `router` and, when present, `local_entry`. Load the returned workflow registry and task records. Treat old records as context, not authorization to resume all tasks. Read a workflow's original method when the user chooses it. Do not copy private methods into the public package.

Open the returned `url` in the host's side panel if available, otherwise provide the link. The launcher reuses the matching workspace's running server or starts it in the background. On errors, inspect the reported installation and log rather than switching to another workspace.

For a simple startup request, show existing active tasks and available workflows and wait for the user's choice. If the user already supplied a concrete authorized task, continue it without asking them to restate it. Use English by default when the invocation contains no language preference or surrounding conversation. Otherwise reply in the user’s language; never translate stored task or workflow names. Loading itself starts no business work. The host Agent executes tasks; the dashboard is not an Agent runtime.

On a later invocation, run the same launcher: read current saved state, do not recreate the workspace. For update requests, read the current release's UPGRADE.md; honor the user's transport choice and existing local adapter. Never overwrite workspace or unrelated skills. Separate task chats depend on the host's actual capabilities.


## Grok Bot executor (experimental)

Codex remains the coordinator and default executor. Only dispatch to Grok Bot when the user explicitly selects it. Read `dashboard/GROK-CLI.md` from the current release returned by the launcher. Use `grok_cli.py` for account authorization, actual Bot lookup, registered-task submission and result retrieval; do not start a Routine or callback service for this route.

Register the bounded task using `execution_records.py`, inspect its current revision, then send once to the verified Bot UUID. Preserve the saved message reservation. If a submission is uncertain, query that message instead of resending. Refresh retrieves only registered and explicitly associated task results; it does not discover all work in the account. Historical or asynchronous deliveries require verified associations.

Keep Codex local usage refresh intact. Remote replies and downloaded attachments require local review before acceptance. Report unavailable Grok task-level usage honestly. Earlier Routine/callback tasks retain their own documented route; never silently migrate or resend them.
