# Native synchronization and Dashboard replies

The running loopback service observes explicitly registered executions without submitting prompts. In Task details, **Send reply** durably queues an explicit user instruction; only this separate dispatch path starts model work. A saved reply is not execution proof. Native permissions remain in the native session; the page never grants them.

## Supported routes

- **Claude Code:** existing registered background jobs on the tested macOS CLI 2.1.335/2.1.336. Reuse the saved directory, permissions and session. A validated delivered version can be revised before acceptance, without marking v1 accepted. `agents --json --all --cwd` runs under an observer-only OS sandbox denying network, process forks and filesystem writes; results come from the exact registered local transcript. If this isolation is unavailable, observation fails closed. The executing agent is not sandboxed by this observer profile.
- **Codex:** newly managed CLI tasks created with `codex_cli.py`, pinned to `codex-cli 0.171.0-alpha.13.2`. The supported initial profile uses the existing account/configuration with a read-only shell sandbox and no automatic approval. It returns text artifacts. It does not import arbitrary Desktop chats or promise Desktop-only connectors. Observation reads this dispatch's JSON events and exact native session index, never exec/resume. A native transcript changed outside the managed route blocks further continuation for coordinator reconciliation. Open the recorded chat to handle issues; noninteractive CLI work requiring permissions may stop instead of opening an approval UI.
- **Grok Bot:** existing direct Bot/message binding, not a Routine/Webhook migration. Observe batched native statuses, then correlated transcript entries only on a status change or bounded 120-second reconciliation. Require matching turn and client nonce, successful settlement and validated output before review. A user echo proves delivery only; an intermediate attachment does not prove completion. A missing aged-out settlement remains unresolved. New replies use a new attempt on the same Task and Bot.

## States and budget

All tasks show exactly Not started, In progress, In Review and Completed in the header, filters and groups. Completed requires the existing coordinator review/accept operation for the exact manifest version. Review, permission/input waits, failures and unknown states display as In Review with their exact reason, last recorded phase and observation time in Next step/details. Legacy and native tasks use the same four groups; underlying records are not migrated.

Active/unconfirmed executions are checked every 30 seconds; native permission waits every 60 seconds. The browser checks the local snapshot every 3 seconds, preserving drafts, open details and scroll position. A stopped service/computer cannot update; reopening the page reads persisted evidence. The worker continues with the page closed and does not wake an ended coordinator chat.

Grok status requests batch up to 20 Bot IDs with all due chunks visited. Changed-history reads are limited to two pages of at most 200 entries per target per reconciliation, followed by bounded validated artifact retrieval only for a settled turn. Histories beyond this supported window become unavailable rather than unbounded scans. Existing manual result commands retain their documented larger recovery scan. Fully collected/reviewed/accepted, archived and undispatched tasks stop frequent polling. Ordinary question/failure waits require native/coordinator action; permissions continue reduced-cadence observation.

Timeouts/errors back off 60/120/300 seconds and pause after three failures. Refresh after repair resumes observation; an overlapping check within five seconds is coalesced. Refresh itself never dispatches a queued reply. No model-generated progress summaries are requested. Status queries use resources; the bounded Grok account trial found no new usage event/visible credit change for one status RPC, not a universal tariff guarantee. Explicit tasks and replies use normal model allowance.

## Persistence and recovery

`tasks.json` remains the authoritative execution/artifact store. `.dashboard-sync.json` stores private queued replies and observation metadata with a separate lock and atomic fsynced writes. Replies carry a task-specific revision covering target, attempt, authorization, decision and artifact manifest. Duplicate IDs return the same record; altered duplicates fail. Dequeue checks this basis again. Stale text is retained for the user to revise explicitly. Never silently rebase it.

Only one worker owns a workspace; task adapters also reserve before any launch/send. Unknown dispatch is not retried. Restart reconciles saved attempts; a crash during dispatch stays unknown until native evidence resolves it. Removing a task stops new dispatch and preserves history; it does not cancel native work. External native clients do not share local locks: avoid using them to send a concurrent instruction; detected native activity or changed sessions block dispatch. This is not a universal exactly-once guarantee across external clients.

Start `serve.py` normally for synchronization. `--no-auto-sync` disables the worker for rollback (saved replies remain queued). The existing coordinator CLI can still explicitly retrieve results. Rollback preserves tasks, artifacts, execution logs and the private queue; never delete reservations to retry. Old services do not understand the new queue, so do not run two versions against one workspace.

## Tiny user trial

Ask the coordinator to create one fresh managed task for each provider, using a dedicated directory for Codex/Claude and an explicit account Bot for Grok:

> Write three weekend activity ideas in Chinese. Each idea is one sentence of at most 20 Chinese characters. Text only; do not browse, use tools, or create external actions.

Watch the page until the task is In Review with an awaiting-review next step. Then reply on that Task:

> Keep items 2 and 3 unchanged. Replace item 1 with an indoor activity and return all three items.

Expect a saved queue receipt, execution evidence when available, then a new version on the same Task and access to v1. Do not manually Refresh during the first check. Fast tasks can finish between observations, so Running may not remain visible. Typical model duration is not guaranteed. Acceptance is a separate content review, not automatic on delivery. This candidate's deterministic tests and simulated UI loops are not a substitute for real-account user acceptance.


## December 5: Desktop observation and version acceptance

The four UI states are Not started, In progress, In Review and Completed. Only a collected, validated delivery enters In Review. Permission waits, unknown observations and stopped execution retain an evidenced business stage with a visible reason; In progress does not mean continuous native execution.

Explicit local legacy records with execution_provider=codex, thread_id and host_id=local now use a read-only Desktop observer. It resolves only that ID through state_5.sqlite, verifies session metadata and correlates task_started/task_complete by turn_id. It reads at most 32 MB per registered transcript every 30 seconds and collects the final answer plus the declared supported artifact (2 MB per artifact). Missing/unsupported evidence remains unknown. Archived/unregistered/remote chats are not discovered. It never sends, resumes or migrates Desktop chats to CLI; Desktop replies remain in their original chat. Native desktop schema changes fail closed and require compatibility verification.

Task details now expose Accept, Request changes, Ask coordinator to review, missing-delivery registration and completion criteria/policy. Accept requires a note and the current version; it records human review without inference. Request changes records feedback without sending or granting permissions; explicitly submit it through the supported reply surface or original Desktop chat. Uploaded local files or supplied text are copied into immutable versioned inbox records. Native adapter deliveries continue through their original validated collector.

Coordinator review is a separate managed read-only Codex CLI reviewer on the pinned CLI version, not a message into an ended Desktop coordinator. It receives the current task criteria and text artifacts (60,000 characters total), returns a structured pass/changes decision, and records its actual reviewer identity. Non-text deliveries use human review. The user can request one review or authorize a policy for new versions; only the dispatch branch launches it. Refresh never launches review. Required human approval cannot be bypassed. Existing records and records without an explicit review policy retain human review; do not retroactively authorize inference. The coordinator should explicitly register criteria and the agreed review policy for new tasks using task_review.py, rather than relying on an implicit default.

Persisted review identity includes task, delivery/attempt and criteria version. Duplicate requests and restarts never relaunch the same reservation. Invalid results, launch uncertainty or a 10-minute unsettled review need attention, with human review available. A timeout does not claim the native process stopped. New artifacts or changed criteria invalidate old approval. For coordinator integration, task_review.py --workspace <workspace> inspect returns task-specific basis; action reads the same JSON contract as the authenticated /review endpoint from stdin. The workflow may submit policy, request_review, changes or accept with the current basis. No generic shell command is accepted by HTTP.

This is local candidate implementation. Isolated provider tests do not establish a new real-account coordinator review or a full three-provider user acceptance trial.

Direct review UI: Reviewed by me — Complete needs no note. Review with Agent accepts one-off instructions alongside saved criteria (or alone); the effective criteria are snapshotted with the current delivery. Neither is required to have been saved as a policy first. A direct request completes on pass unless explicit human-final approval is configured. It does not enable future automatic reviews. Empty instructions plus absent saved criteria show a disabled reason. This supersedes earlier mandatory-note/settings wording.

## MA-014 interactive candidate — December 6

Explicitly enabled independent-workspace sessions use a Codex App Server adapter while retaining the same tasks, reply queue and artifact acceptance. Its local journal drives streaming and approval/cancel controls; observation of active interactive attempts runs at a one-second local cadence and does not invoke models. Native-confirmed cancellation marks the queued reply cancelled rather than delivery-unknown, allowing an explicit next reply on the same native thread. Partial cancelled output is never a completed artifact. Legacy exec/Desktop routes are unchanged. The explicit mock startup mode uses a fictional local protocol process, disables model-based reviews, and cannot silently fall back to real accounts. See [the candidate guide](../electron/README.md) for controls, restart behavior and validation limits.

## December 6 unified status amendment

The current contract is [Task status](../general/task-status.md). Native collection retains immutable output but never submits the whole Task automatically. All providers share explicit start, submit/register and authorized acceptance operations. Existing historical statuses survive upgrade. Chat activity is observed separately; the worker refreshes registered Chat evidence every 30 seconds, and a cache older than 120 seconds displays Unknown. This supersedes earlier automatic Task-state projection rules above.
