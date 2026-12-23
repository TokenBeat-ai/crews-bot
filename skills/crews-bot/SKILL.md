---
name: crews-bot
description: Start the Crews Bot coordinator, load saved workflows and tasks, and open its local dashboard. Use when the user asks to use Crews Bot, resume its work, or record personal plans in My Day.
---

# Crews Bot

## Calendar recurrence and Agent schedules

Only create an Agent Schedule when the user explicitly asks the Agent to perform a specific action at a specified time or cadence. A meeting, personal reminder in a calendar, due date, or repeated event alone never authorizes a Heartbeat, Cron, background renewal or Agent task. If intent is unclear, ask before scheduling any Agent work. Keep the Calendar rule independent of any separately requested execution.

Use the independent my-day skill for personal planning. Pass the user's title, start date, time, optional end and repeat pattern. It supports daily, weekdays, weekly, monthly and custom weekdays. Verify the rule and sample dates. Do not generate finite batches of events or create renewal jobs. No automation provider, Task or Chat is required.

## Personal planning in My Day

For explicit My Day capture, correction or undo, resolve the installed root from
the installation.json beside this file, then resolve current from the root's
installation.json. Read current/workflows/my-day/README.md and use
current/dashboard/my_day.py with root/workspace/dashboard.html. Use a development
preview only when explicitly requested. Host dictation
and typed requests share this entry. This does not start or resume a coordinator,
install a new release, or authorize task execution. If the workflow is missing,
report that the selected version lacks My Day rather than changing installations.

## Resolve the coordinator before naming or opening

On explicit startup/resume, run the registered launcher and read its returned `entry_method` first. Follow that method to verify the actual current Chat, resolve workspace ownership, preserve manual pins, and read back the default pin. A different registered active coordinator is a link to resolve, not permission to take over. Research and execution Chats must not claim coordination. Only an explicitly authorized, acknowledged handover can replace the active writer.

## Local startup chat naming

When starting the coordinator in a chat, automatically name the current chat `YYYYMMDD-Crews Bot` using the user's local startup date (Asia/Hong_Kong unless the user specifies otherwise), for example `20261126-Crews Bot`. Use the host's thread-title tool, targeting only the current chat; no additional confirmation is needed. Preserve an existing title in this format when resuming the same coordinator chat so its original startup date stays visible. A user-specified title takes precedence. If the host cannot rename chats, report that limitation without claiming success. This naming rule applies to coordinator startup, not requests that only discuss or edit the skill.

## Execution chat naming

Before creating an execution chat, check existing host chats, active task records and available batch records for the user's local date. Allocate an unused daily matter ID `TYYYYMMDD-NN` and name the chat `TYYYYMMDD-NN-Work-category-Specific-task`. Use the registered local coordinator's work categories when present; read its naming/category rules before dispatch. The workflow ID is not the matter ID. Reuse the matter ID across dates and multiple chats for the same matter, distinguishing execution chats by the concrete task suffix. Keep this convention separate from the coordinator startup title above. Pass the complete title to the host creation tool, verify the resulting title, and record the same matter ID in the dashboard and hand-off. Preserve existing unrelated chat titles.

A bare invocation of this skill is a request to start: load the coordinator and saved workspace, open the dashboard, and show the available next actions. Do not ask the user to type a startup command or repeat their intent. Skill selection in an unsent composer is controlled by the host; these instructions apply when the invocation is sent. If the accompanying request only discusses or edits the skill, address that request without unnecessarily starting the coordinator.

Run `python3 <this skill directory>/scripts/start.py`. The adjacent `installation.json` remembers the registered installation; do not guess a default directory or reinstall on each invocation. If registration is missing, explain that `scripts/install_skill.py --root <existing installation>` from the repository completes installation; preserve existing data.

Read the returned `router` and, when present, `local_entry`. Load the returned workflow registry and task records. Treat old records as context, not authorization to resume all tasks. Read a workflow's original method when the user chooses it. Do not copy private methods into the public package.

Follow the returned `entry_method` to request the actual `url` in the coordinator's panel. Report queued/requested/failed/visibly observed separately; service readiness is not visibility. Include Open Dashboard and the verified coordinator link in the response, and respect intentional closure. The launcher reuses the matching workspace's running server or starts it in the background. On errors, inspect the reported installation and log rather than switching to another workspace.

For a simple startup request, show existing active tasks and available workflows and wait for the user's choice. If the user already supplied a concrete authorized task, continue it without asking them to restate it. Use English by default when the invocation contains no language preference or surrounding conversation. Otherwise reply in the user’s language; never translate stored task or workflow names. Loading itself starts no business work. The host Agent executes tasks; the dashboard is not an Agent runtime.

On a later invocation, run the same launcher: read current saved state, do not recreate the workspace. For update requests, read the current release's UPGRADE.md; honor the user's transport choice and existing local adapter. Never overwrite workspace or unrelated skills. Separate task chats depend on the host's actual capabilities.


## Grok Bot executor

Codex remains the coordinator and default executor. Only dispatch to Grok Bot when the user explicitly selects it. Read `dashboard/GROK-CLI.md` from the current release returned by the launcher. Use `grok_cli.py` for account authorization, actual Bot lookup, registered-task submission and result retrieval; do not start a Routine or callback service for this route.

Register the bounded task using `execution_records.py`, inspect its current revision, then send once to the verified Bot UUID. Preserve the saved message reservation. If a submission is uncertain, query that message instead of resending. Refresh retrieves only registered and explicitly associated task results; it does not discover all work in the account. Historical or asynchronous deliveries require verified associations.

Keep Codex local usage refresh intact. Remote replies and downloaded attachments require local review before acceptance. Report unavailable Grok task-level usage honestly. Earlier Routine/callback tasks retain their own documented route; never silently migrate or resend them.

## Claude Code executor — refresh before every new assignment

For every new explicit Claude Code assignment in an existing coordinator chat, rerun the registered launcher and read the current release's router and dashboard/CLAUDE-CLI.md before executing anything. Do not rely on a router cached earlier in the chat. Crews Bot routing takes precedence over the generic gstack-claude review/exec wrapper for managed business tasks. Never use raw claude -p, an unregistered subprocess, or global transcript scanning as a substitute for this integration.

Use the current release's claude_cli.py run with the launcher's existing workspace, a unique Task/attempt/dispatch identity, a dedicated execution directory and the confirmed scope. Pass authorized workflow paths through context_files (a private list of absolute local files), not through exportable goal/title fields. Confirm that the task is visible in the published Dashboard and return its Task ID plus the actual session-management command. A successful model response without a registered Task is not successful Crews Bot dispatch.

After the adapter returns its dispatch receipt, end the coordinating turn promptly so the user can assign more work. Do not poll to completion, narrate execution, perform the business task yourself or start result review in that turn unless the user explicitly asked to wait/watch. The independent native Claude conversation owns execution. The running Dashboard service automatically reads registered native state/results without model calls; manual Refresh remains available. Review occurs on an explicit later check. This does not imply host reminders or automatic host wake-up.

Offer a separate visible terminal surface for the exact returned native job when the host supports it, using the returned attach command; never create another model task to simulate an execution window. If the host cannot open a terminal, say so and provide the Dashboard's Copy terminal command entry. Never claim that a system Terminal window opened without verification. Opening a terminal is navigation to the existing conversation, not a second dispatch.

### Persistent Claude task workspace

For ordinary Claude assignments, omit cwd in the adapter request. The adapter allocates <workspace-parent>/claude-tasks/<task-id> and reuses a saved task directory for continuation. Never create a new execution directory underneath the current Codex chat. Trust the dedicated parent through native Claude once during initial setup; reuse that saved trust across chats and ordinary task subdirectories. Do not repeat setup when trust already exists, edit trust flags, or disable permissions. An explicitly requested existing project can use cwd and may require its own trust. Directory trust does not preapprove every tool action.

### Visible Claude Terminal on dispatch

The adapter now requests a macOS Terminal for the exact saved native job by default, after binding it and before returning. Do not additionally open another terminal when the receipt reports open_requested_not_verified. That receipt means the OS accepted the open request, not that window visibility was verified. Never claim visible success without observation. If unsupported or opening fails, explicitly report it and provide the saved attach command; do not redispatch. Native permissions remain enabled; the user approves or denies them in the attached session. Refresh reports a permission wait explicitly and never opens windows. End the coordinator turn immediately after dispatch. visible_terminal=false is only for an explicit headless request.

### Scoped tool permissions and gateway compatibility

The adapter pre-approves Read only for explicit context_files and Edit only for explicit output_files. For an authorized workflow, the coordinator can provide authorized_write_files (absolute exact output files), authorized_web_domains (explicit public domain names), and authorized_web_search=true. These fields carry the user's existing task authorization; do not expand them beyond that scope. Prefer Read/Glob/Grep and Write/Edit to shell pipelines. No broad Bash, filesystem wildcard or bypass permission is added. Other operations still use native manual approval.

A private workspace/claude-runtime.json with {"gateway_compatibility":true} disables tool search and experimental API beta fields for managed new sessions using the current account and provider. It does not change credentials or models. The same option can be set per request. A failed existing session is not silently resumed or cleared: record its failure, preserve its materials, and plan an explicit recovery. A fresh-tool probe passing does not prove that an old transcript containing rejected tool blocks can resume.

### Coordinator receipt and result retrieval

The run receipt explicitly reports execution_status, started_confirmed, session_id and observed_at. Terminal visibility is separate. If execution_status is running, tell the user execution is confirmed; never say you cannot know whether Claude started merely because the terminal window cannot be inspected. If waiting_for_permission, report the required native-session decision. Unknown must stay unknown; query the same Task ID without resending.

When the user asks for progress or results, immediately run the returned status_command (claude_cli.py result --task with the registered workspace). It observes the exact session and returns final_response and verified local delivery_artifacts directly to the calling coordinator when available. Read the returned delivery, then report it in the coordinator chat with actual output links and review status. Do not send the user to Dashboard or Terminal just to obtain a result the adapter can return. This query never dispatches or opens a window. Do not wait to completion in the initial dispatch turn unless the user requested it. An ended host chat cannot receive automatic messages through this CLI; no host wake-up or push callback is claimed.

## Native synchronization and page replies

Use the current release's dashboard/SYNCHRONIZATION.md for the four-state contract and tiny three-provider trial. For an explicitly requested new managed Codex CLI task, follow dashboard/CODEX-CLI.md; do not attach arbitrary Desktop chats. The Dashboard reply queue is only for an already registered native target and an explicit user instruction. Observations must never invoke exec/resume, send, model summaries, supervisor restart or permission approval.

### Desktop observation and review actions (December 5)

The current candidate reads explicitly registered local Codex Desktop chat events without model calls; Desktop page replies remain unsupported. Do not replace a Desktop chat with a CLI session. Task details support current-version human acceptance, manual delivery registration and explicitly requested Codex CLI coordinator review. Existing tasks default to human review. When registering new work, record completion criteria and the agreed reviewer policy through dashboard/task_review.py; automatic review is an authorized model action, never part of Refresh. See dashboard/SYNCHRONIZATION.md for the supported native schema, budgets, required human approval and failure behavior.

## Required registration for derived Chats

For any authorized new Chat, continuation, fork or handoff initiated from a Crews Bot coordinator or a managed Task Chat, first reload the registered installation's current `general/chat-registration.md`. This applies to existing Task Chats too when they load this rule. It is not limited to the primary Chat. Carry this rule and the exact installation root, workspace, Task ID and origin Chat identity into every child handoff, so descendants inherit the obligation.

Continue the same goal under the existing Task; create a new Task only for a distinct goal. After the host returns the real Chat ID, the designated writer must register it and verify the published relationship. Preserve prior Chats. Primary selection and native execution binding are separate: retain the primary by default, change it only for an explicitly requested handoff. Never claim creation implies registration, or registration implies execution/acceptance. If access or creation evidence is missing, report registration pending and return the actual available evidence to the coordinator; do not create another Chat as a retry. This rule does not authorize otherwise unrequested Chat creation or model work.

## Unified Task progress

Reload current general/task-status.md. Any linked Chat Running means In Progress; started work with all Chats Idle automatically enters In Review. Unknown preserves the saved state. Completed requires authorized acceptance. Register actual results as part of normal completion, but registration does not gate In Review. Do not infer acceptance from Idle. These rules supersede prior explicit-submission-only state instructions.

If startup reports pending_skill_folders, mention the detected agent and folder
and offer the Skills page (#skills) for confirmation via Include folder. Never add
folders automatically. For skill requests follow “Selecting local skills” in
the current router. A folder listing alone does not imply native registration.
