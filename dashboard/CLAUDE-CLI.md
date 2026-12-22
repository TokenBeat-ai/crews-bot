# Claude Code task management

Explicitly ask the coordinator to use **Claude Code**. It remains the executor;
Codex coordinates and verifies delivery. No fixed two-task concurrency limit is
imposed. Each writable task needs its own non-overlapping directory or prepared
worktree, outside the Dashboard data workspace. One unresolved operation per
conversation is allowed. This is not a cloud integration or the Dashboard reply worker.

## Preparation

Use the installed Claude CLI and your existing authorized account/model route.
For routine tasks, omit `cwd`. The adapter uses `<workspace-parent>/claude-tasks/<task-id>`, independent of the coordinator chat. Open `claude` in the dedicated `claude-tasks` parent once and accept native directory trust, then exit. The saved trust covers ordinary task subdirectories across chats and process restarts. Do not trust the whole home directory. New nested repositories or project capability settings can require their own approval. Explicit `cwd` remains available for authorized existing projects; its own trust requirements apply.
The adapter never approves trust, skips permissions or changes credentials.
Normal tasks inherit native settings, skills and tools: review those configurations
and the task's authorization before starting. Directory separation is not a sandbox.
For tiny text-only trials, `text_only: true` uses safe mode with no tools or MCP.

For an installed release, use the workspace returned by the registered Crews Bot
launcher and run commands from its current release. Preserve existing tasks.json,
workflows.json, workflows and settings; never recreate an existing workspace.
Only development tests need a separate workspace initialized with tasks.json
(`{"tasks":[]}`) and workflows.json (`[]`).

## Start or continue

Save a local JSON request (private; do not publish its working-directory path):

```json
{
  "task_id": "EXAMPLE-1",
  "attempt_id": "A1",
  "dispatch_id": "EXAMPLE-1-A1",
  "title": "Tiny arithmetic task",
  "goal": "What is 12 + 30? Reply with the number only.",
  "authorization": "Text response only; no tools or external actions.",
  "acceptance": "The answer is 42.",
  "text_only": true,
  "output_files": []
}
```

```sh
python3 dashboard/execution_records.py --tasks <workspace>/tasks.json inspect
python3 dashboard/claude_cli.py --workspace <workspace> run --input <request.json> --revision <returned-revision>
python3 dashboard/claude_cli.py --workspace <workspace> result --task EXAMPLE-1
python3 dashboard/claude_cli.py --workspace <workspace> refresh
```

A successful launch is a native background session. On macOS the adapter also requests a visible Terminal attached to that exact registered job. The coordinator can use the recorded native job ID with `claude attach
<job-id>` in a terminal when interaction or a permission decision is needed. The
Dashboard displays its locator instead of inventing a clickable session URL.

Refresh only observes registered tasks and retrieves their bounded text results
and explicitly requested files. It does not submit model requests. Completion
from Claude means ready for review. Use the existing execution_records.py review
and accept operations with the current artifact_version and revision after
checking the actual result. Failed/missing results never auto-pass review.

To continue, reuse task_id (the saved cwd is reused when omitted), provide new attempt_id/dispatch_id and the
requested change, retaining the authorized scope. The previous version must be
reviewed and accepted, and the native session must be idle/done. The adapter
resumes the saved UUID. If native Claude creates a copy, its actual UUID and
predecessor are recorded explicitly; old outputs remain available in Dashboard.

## Recovery and limits

- Same dispatch/content returns its saved reservation without calling Claude.
  Changed content with the same dispatch ID is rejected.
- Unknown submission: query `result`/Refresh. Never rerun it under a fresh identity
  to get around the reservation. If no unique native match exists, inspect native
  state manually; the adapter intentionally leaves it unresolved.
- A directory trust preflight fails before launch. Trust is handled in native
  Claude, not by editing its config through the adapter.
- Concurrent writable directory reuse and a busy/uncertain session are refused.
  Removed Dashboard tasks retain reservations in archived records.
- Disable new dispatch by stopping use of `run`; existing native sessions keep
  running. This integration provides no hard-cancel, daemon restart or cleanup command.
- This reader allows Claude CLI 2.1.335/2.1.336/2.1.355 and uses structured status plus the scoped per-session
  JSONL format tested with the recorded local version. Unknown formats fail closed.
  Only the matching dispatch's final text is exported, never whole transcripts.
  Text output is limited to 12 KB; transcript reading to 8 MiB. Files retain the
  existing supported types and 2 MiB per-file limit. Unsupported output stays
  unresolved rather than being silently discarded.
- No authoritative billing, external-session
  import or multi-machine ownership guarantee is included.

### Visible Claude Terminal on dispatch

The adapter now requests a macOS Terminal for the exact saved native job by default, after binding it and before returning. Do not additionally open another terminal when the receipt reports open_requested_not_verified. That receipt means the OS accepted the open request, not that window visibility was verified. Never claim visible success without observation. If unsupported or opening fails, explicitly report it and provide the saved attach command; do not redispatch. Native permissions remain enabled; the user approves or denies them in the attached session. Refresh reports a permission wait explicitly and never opens windows. End the coordinator turn immediately after dispatch. visible_terminal=false is only for an explicit headless request.

### Scoped tool permissions and gateway compatibility

The adapter pre-approves Read only for explicit context_files and Edit only for explicit output_files. For an authorized workflow, the coordinator can provide authorized_write_files (absolute exact output files), authorized_web_domains (explicit public domain names), and authorized_web_search=true. These fields carry the user's existing task authorization; do not expand them beyond that scope. Prefer Read/Glob/Grep and Write/Edit to shell pipelines. No broad Bash, filesystem wildcard or bypass permission is added. Other operations still use native manual approval.

A private workspace/claude-runtime.json with {"gateway_compatibility":true} disables tool search and experimental API beta fields for managed new sessions using the current account and provider. It does not change credentials or models. The same option can be set per request. A failed existing session is not silently resumed or cleared: record its failure, preserve its materials, and plan an explicit recovery. A fresh-tool probe passing does not prove that an old transcript containing rejected tool blocks can resume.

### Coordinator receipt and result retrieval

The run receipt explicitly reports execution_status, started_confirmed, session_id and observed_at. Terminal visibility is separate. If execution_status is running, tell the user execution is confirmed; never say you cannot know whether Claude started merely because the terminal window cannot be inspected. If waiting_for_permission, report the required native-session decision. Unknown must stay unknown; query the same Task ID without resending.

When the user asks for progress or results, immediately run the returned status_command (claude_cli.py result --task with the registered workspace). It observes the exact session and returns final_response and verified local delivery_artifacts directly to the calling coordinator when available. Read the returned delivery, then report it in the coordinator chat with actual output links and review status. Do not send the user to Dashboard or Terminal just to obtain a result the adapter can return. This query never dispatches or opens a window. Do not wait to completion in the initial dispatch turn unless the user requested it. An ended host chat cannot receive automatic messages through this CLI; no host wake-up or push callback is claimed.

## Model and token usage

Result queries and Dashboard Refresh collect usage only from explicitly registered main-session transcripts. The saved `claude-usage.json` contains numeric counters, model identifiers and collection metadata, never conversation text. Rendering reads the saved snapshot without scanning unrelated chats.

Message IDs deduplicate repeated assistant blocks and copied history. Monotonic streaming counters retain the latest value; conflicting or incomplete records remain unavailable (a previous valid snapshot is kept with an error). Input totals include uncached input, cache reads and cache creation; output is added once. Details and Statistics use the same saved values. These are provider-reported transcript counters, not an authoritative bill; subagent calls and unrecorded activity may be absent. Gateway model names are reported as recorded, not assumed to identify an underlying model. No Claude Code price estimate is applied until a trustworthy rate and model mapping are configured.

## Dashboard continuation

[SYNCHRONIZATION.md](SYNCHRONIZATION.md) adds automatic native observation and the Task details reply queue. A delivered but unaccepted version can be explicitly revised with its manifest basis; v1 is never silently accepted. Observation cannot launch, attach or generate an agent-view summary. The isolated JSON observer is currently supported on macOS.

### Cross-agent skill requests

The dashboard coordinator can propose a skill from any approved catalog folder
for a Codex or Claude Code task. The proposal identifies the source and executor.
Confirmation transfers the verified SKILL.md text to the selected executor.
The adapter does not install the skill or transfer sibling scripts, assets,
credentials or tool permissions. For text-only Claude tasks, tools remain off.
