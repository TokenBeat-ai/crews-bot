# Project materials contract

This document covers local file selection, task references and file organization.

## Storage and optional Task reference

`WORKSPACE/project-materials/state.json` is a local-only scope, preparation-ticket and index-preview store, protected by a file lock and atomic replacement. Projects have `id` (UUID), `name`, `root` (canonical absolute local directory), `root_identity` (device/inode), `recursive` and `selected_at`.

Tasks remain in existing `tasks.json`. Optional `material_refs` is an append-only array of selection snapshots. Each reference contains `id` (preparation ticket UUID), `project_id`, `project_name`, `root`, `materials`, `file_scope`, `mode`, `created_at`. Each material has `relative_path`, absolute `path`, `sha256` and `size`. `file_scope` is the existing workflow_scope structure: `workflow`, `context` manifests, `output_files`. The selected workflow's exact content fingerprint is in `context`, alongside the original method path. No snapshot of material contents is promised. Taskless projects and projectless legacy Tasks work.

A preparation ticket is linked to one existing Task using `project_materials.link(workspace, ticket_id, task_id, revision)`, or `python3 dashboard/project_materials.py --workspace WORKSPACE link --ticket UUID --task TASK_ID --revision TASKS_SHA256`. This reuses the existing coordinator writer check, Task lock, revision check and backup. It never registers a new Task, dispatches, or accepts. The caller must use its existing authorized Task registration first. Reusing a ticket for a different Task is rejected; a new run creates a new ticket. Link before execution; changed inputs require fresh preparation.

## Selector and preparation API

All UI requests use `POST /materials` with the existing Origin/Host and X-Dashboard-Token protections. Python entry: `project_materials.action(workspace, body)`.

- `{action:"list"}` => projects. With `project_id`, returns scoped inventory, real registered `workflows`, `task_ids`, preparation `tickets`, index `previews`.
- `{action:"preparation",ticket_id}` => saved `{ticket,prompt}` for preparation-page reloads; no dispatch.
- `{action:"select",path,recursive,confirmed:true}` => saved project and inventory. Browser explicitly uses path fallback; no guessed native filesystem path.
- `{action:"prepare",project_id,materials:[relative paths],workflow_id:""|registered ID,mode:"task"|"organize"}` => `{ticket,prompt}`. Reuses workflow_scope.resolve. At most ten UTF-8 md/txt/csv/json inputs including selected method, 100 KB/file, 200 KB/bundle. Selection never dispatches. UI passes the prompt into existing `openInstructions(..., '#run?materials='+ticket.id)`.
- `GET /project-material?project=UUID&file=RELATIVE` serves only the saved scope using descriptor-based no-symlink bounded reads. It does not broaden `/artifact`.

Workflows may reuse `mode:"task"`, its registered workflow ID and material selection. No new selector schema is required. If an agent prepares a method draft before registry insertion, it should use existing Agent preparation with explicit inputs; it must not invent a workflow ID. Keep new method state separate from the material reference, while preserving the existing method input fingerprint when running a registered workflow.

## Agent proposal and confirmation

`mode:"organize"` requests an actual Agent-produced `materials-proposal.json` delivery with `{ticket_id, markdown}`. The Agent reads only selected inputs, classifies purposes, identifies gaps and proposes the index. It uses existing Task delivery registration; no model runs on refresh. Import `{action:"preview",ticket_id,task_id}` verifies the Task's material reference and delivered artifact hash. No arbitrary file import or placeholder-generated classification.

`{action:"review",preview_id,markdown}` saves user edits and returns `diff` and `review_sha256`. `{action:"confirm",preview_id,review_sha256,confirmed:true}` writes only `CREWS-MATERIALS.md`. `{action:"cancel",preview_id}` writes no project file. Existing README and originals are untouched. Unmanaged same-name indexes are rejected. Managed updates compare the preview base, keep prior bytes and a write journal in workspace, then replace atomically. Duplicate confirmation is idempotent; metadata failure after a successful write can recover without rewriting the index.

Index previews and files are not Task acceptance. The project page reads existing Task IDs and opens existing `/artifact` deliveries.

## Revised file-organization contract — 2026-12-17

The current UI uses three steps: Choose folder, Review organization plan, Organize files. The earlier index-only API above is retained for compatibility/history and is not the current organization outcome.

`prepare` with `mode:"structure"` requires a registered `workflow_id` and 1–500 selected ordinary files. Each is bounded to 128 MiB, with 512 MiB total. `context_materials` optionally selects readable text from that same list; existing workflow limits apply (inventory + method leave at most 8 content inputs). An inventory JSON and the original method enter the existing `workflow_scope`; other files are not silently injected. Structure tickets additionally retain source device/inode identities and the selected root identity. Ordinary `mode:"task"` remains compatible.

The actual Agent returns a verified Task delivery:

```json
{"ticket_id":"UUID","kind":"file-organization","operations":[{"source":"brief.txt","destination":"Requirements/brief.txt","reason":"Project requirements"}]}
```

Every selected source appears exactly once; equal paths mean leave in place. No README, deletion, overwrite, source chains/cycles, case-only rename, private configuration, symlink or outside-root paths. A top-level scope can create category folders, but cannot use existing unselected subfolders as destinations. Tracked exact paths remain available after organization without broadening recursive scope.

- `organization-preview` with ticket_id/task_id imports the verified artifact.
- `organization-review` with preview_id/operations validates editable destinations and returns review_sha256.
- `organization-confirm` with preview_id/review_sha256/confirmed applies that exact plan, or resumes its recorded operations.
- `organization-restore` with the same identifiers and confirmation restores original locations, refusing conflicts or changed files.
- `organization-cancel` cancels only an unexecuted plan. Once a journal exists, editing/cancelling is blocked even if a crash left preview metadata stale.

Execution uses macOS renameatx_np(RENAME_EXCL), or Linux renameat2(RENAME_NOREPLACE), with no-follow directory traversal. The workspace journal is durable before mutations; operation outcomes use file identity and byte hashes. Multi-file execution is not a single filesystem transaction. Interrupted operations can be reconciled, partial results are visible, and resume/restore never overwrites newer user files. Restore removes only empty directories whose saved identity proves this plan created them. An interrupted directory creation may leave an empty directory with unknown ownership, which is deliberately retained.

The bundled `workflows/project-file-organization/README.md` can be imported through the existing registry; it is registered only in the isolated preview during this trial. No daily workflow registry changes. Preview/refresh do not invoke a model; the existing local manual Agent handoff is explicit. The current Agent's trial and unit fixtures are recorded separately. No new native dispatch is claimed.

## Simple automatic flow — 2026-12-17 follow-up

The primary UI now contains a folder field and **Organize for me**, followed by the editable source/destination plan and **Confirm organization**. No numbered steps, copy-prompt, load-result or separate review button. Advanced scope/workflow settings, reasons, task details and undo are collapsed. The project is retained in the URL across refreshes.

`organization-start` receives a client UUID request_id, path, recursive/read_text settings, optional registered workflow_id, and confirmed:true. It prepares the scoped inventory using the existing organization module, reserves one automatic proposal request, and starts the existing `codex_cli.execute` app-server adapter with the verified ChatGPT subscription route. No API billing fallback, mock dispatch or automatic native approval is used. Model output is read-only JSON text; the host registers that verified output through the existing Task delivery path. Only a later explicit confirmation moves files.

`organization-status` collects the same existing native task, checks its immutable text artifact hash, validates its JSON file plan, registers materials-proposal.json using deliver_task, and imports the editable preview once. The UI polls this automatically. Existing result artifacts use hash filenames, not result.txt; this flow requires the sole verified text artifact from the output-free native attempt. User edits are reviewed and confirmed with one click; fields are disabled during that operation.

Repeated request IDs are idempotent; another unsettled request for the same folder is rejected. Uncertain dispatch is never silently replayed. A server restart after native reservation is reconciled from that Task. An unresolved start without a Task is shown as interrupted after 90 seconds, not retried. These are proposal transport records attached to existing tickets, not another task system.
