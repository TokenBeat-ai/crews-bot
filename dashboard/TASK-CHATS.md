# Task–Chat relationships and usage reconciliation (TM-010)

A Task retains explicit `chat_links` and an optional `primary_chat`. Each link has
provider, host/account namespace, kind (`chat` or `bot_locator`), native ID,
purpose, association evidence, context (`unknown`, `fresh`, `fork`, `handoff`),
optional origin/predecessor, status/reason and output references. A valid UUID
alone is not proof that an inaccessible native conversation exists; coordinators
must supply actual association evidence. No title lookup or transcript discovery
is performed. Native Projects/cwd remain separate from business relationships.

The Dashboard can link an explicitly identified conversation and change the
primary pointer. These operations do not dispatch, accept results or create
attempts. Reference/planning links can be the primary opening link; this never grants execution control. Managed
Claude ownership checks include archived Tasks. Grok locators are unresolved
coverage, not precise Chat counts. Provider-specific dispatch guards remain.
The primary Chat is independent from the native execution binding. Changing it
preserves queued replies to their original execution target. Reply validation
continues to check attempt, dispatch, target, authorization, results and decisions.
A change to the actual execution basis makes an old queued reply stale.

Task titles come from the saved Task title. Chat display names are read from the
exact registered local Codex ID (native name, then native title); other or missing
native names fall back to an explicitly registered `name`, then “Name unavailable”.
Names do not establish identity, modify Task records, or authorize collection.
Purpose is separate metadata; raw IDs remain in relationship details.


## Coordinator operations

Use `execution_records.py --tasks <isolated tasks.json> inspect` to obtain the
revision. Write a JSON request, then run:

```
python3 dashboard/execution_records.py --tasks WORKSPACE/tasks.json relationships --revision REVISION --input REQUEST.json
```

Request examples (replace IDs/evidence with verified values):

```json
{"target_task":"TASK-ID","operation":"link","link":{"provider":"codex","host":"local","kind":"chat","id":"11111111-1111-1111-1111-111111111111","purpose":"Research","evidence":"Explicit user-supplied native ID","role":"reference","context":"unknown"}}
```

`operation: migrate` materializes known legacy primary/A/B/planning IDs and
existing execution bindings idempotently. `operation: primary` requires the
namespaced `key` returned in `chat_view`. Writes share the existing Task lock and
revision check, preserve unrelated fields and retain a pre-write backup. Ordinary
refresh only derives the view; it does not migrate live data. Relinking updates
supplied fields and retains other recorded metadata. No unlink/delete operation
is provided in this slice; inaccessible references retain their reasons.

## Measurement contract

`chat_usage.py` computes one projection consumed by both detail and Statistics.
Relationship identity and snapshot source identity are separate; aliases and
shared sources are deduplicated. Independent, exclusive observations can sum only
with explicit evidence in the link's `usage` metadata:

```json
{"authorized":true,"attribution":"exclusive","independent":true,"evidence":"Verified Task ownership and non-overlap evidence reference"}
```

Do not set these flags merely because a Chat has a different ID. Inherited fork
history, unknown attribution/overlap, shared/archived references, stale/failed
observations and missing values are excluded from totals and remain visible.
The included subtotal is distinct from a verified total. Chat coverage is not
Token completeness. API estimates are not bills; missing model/rates remain
unknown and estimates obey the same inclusion decisions.

The existing Codex allowlist remains authoritative. Dynamic task selection keeps
legacy primary authorization but requires `usage.authorized: true` for additional
links; static allowlists still pin exact source paths and Task IDs. Remote
namespaces are not read with the local adapter. Claude's existing bound transcript
collector now stores per-session observations alongside its legacy Task snapshot;
no new adapter or arbitrary cwd traversal is added. Existing single-session saved
observations remain readable. Unbound/missing Claude sources and unsupported Grok
usage remain explicitly unavailable. No live model or paid call is required.

## Integration and rollback

This branch includes an isolated snapshot of the uncommitted Batch 5 baseline.
Integrate only the TM-010 delta relative to that baseline into the final Batch 5
branch. Do not merge the baseline snapshot over newer Batch 5 edits. Shared files:
execution_records, sync_state, sync_worker, render_dashboard, serve, template,
usage_snapshot and claude_usage. Retain Batch 5 queue/native guards and the user's
local compact-layout overlay. Ship chat_ui.js, task_chats.py and chat_usage.py with
the candidate package. Verify both templates before changing an installation.

Run all Dashboard tests and the V1/V2 matrix in an isolated workspace first.
Recheck three-provider replies, permission waits, late/duplicate receipts,
artifact versions, four statuses, single-Chat observations and legacy migration
against the integrated code. Real native account loops and final user acceptance
are separate gates. Back up task data and snapshot files before an authorized
migration; rollback must not discard replies/results produced after that backup.
Keep the previous immutable release and restore only through an explicit rollout
plan. Never point a development server at the daily workspace.

## Existing interface preservation

User requirement (2026-12-05): preserve the approved daily interface. Do not
redesign existing styles without explicit user approval. Tasks remain one row
per Task; preserve existing navigation, Workflow rows, usage rows, Statistics
charts and controls. Add only Task–Chat relationship details and the records /
usage explanations required by TM-010, within existing expandable details.
Compare against the current daily release before integration; preserve subsequent
Batch 5 interface fixes as well. Scope new CSS to new relationship/source details.
