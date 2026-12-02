# Manual Codex and Grok execution

Use the existing Dashboard and one Codex coordinator. `execution_records.py` is a local coordinator tool; it never contacts Grok, sends a task, calls a model or discovers unregistered work. The existing Refresh dashboard action still collects explicitly configured local Codex usage. Grok progress changes only after a local import.

Only the coordinator runs write commands. Keep `tasks.json` as the sole authority and never edit it outside the common `.dashboard.lock` and SHA-256 revision protocol while tools are active. A lock conflict requires waiting for the writer; an abandoned lock requires checking that its writer has exited. Do not blindly delete locks. `inspect` returns the revision; every write requires that exact revision. Writes create the same `.dashboard-backup.json` as the existing dashboard and atomically replace records. External receipt input cannot invoke review, accept or decide.

## Register and prepare

Copy `examples/manual-execution/register.json` and replace the fictional fields. Keep real unknown IDs null. `agent_id` is a local identity; `bot_id`, `session_id` and `run_id` represent different remote objects. A request ID is not a run ID. Use a safe manual locator when no verified session link is available. This release accepts the Grok product entry `https://x.ai/bot` and explicit Codex `codex://threads/<UUID>` session links; arbitrary Bot sharing/deep links remain unsupported. Registration does not assert an account connection. Both providers use manual handoff here; existing native Codex tasks retain their original flow.

```sh
python3 dashboard/execution_records.py --tasks "$WORKSPACE/tasks.json" inspect
python3 dashboard/execution_records.py --tasks "$WORKSPACE/tasks.json" register --revision <revision-from-inspect> --input register.json
python3 dashboard/execution_records.py --tasks "$WORKSPACE/tasks.json" handoff --task DEMO-GROK
```

Copy the complete handoff into the separate executor conversation and attach only authorized inputs/method copies. Preparing or copying does not mean sent. Record `sent` only after the human has sent it, and `started` only after an actual observation. Do not resend an unknown dispatch. A second attempt requires a new attempt/dispatch, `checkpoint`, `external_actions` and `acknowledge_prior_may_continue: true`. Prior records remain and new files use separate staging. One unresolved dispatch per known session is enforced.

## Bring back progress and files

Use `progress.json` as the envelope, setting the actual observation time and source (`manual_user`, `executor_report`, or `historical_replay`). Use the explicit local `target_task` plus receipt task/attempt/dispatch/provider/agent IDs. A mismatch is quarantined without updating state. Unknown fields, including permission claims, are quarantined. Duplicate IDs, older observations and regressive phases cannot overwrite current evidence. Provenance remains a manual claim, never cryptographic authentication.

```sh
python3 dashboard/execution_records.py --tasks "$WORKSPACE/tasks.json" import --revision <latest-revision> --input progress.json
```

For delivery, place the approved downloaded file under `WORKSPACE/inbox/DEMO-GROK/A1/result.txt`, set phase `reported_complete`, and add:

```json
"artifacts": [{"name":"result.txt", "sha256":"<actual-sha256>", "size":112, "version":"v1"}]
```

Names are plain filenames. Supported types: txt, md, csv, json, pdf, png, jpg; at most 20 files, 2 MiB each. The importer does not fetch URLs or follow redirects. Absolute paths, traversal, symlinks and hash/size mismatches are rejected. Validated bytes are retained in per-attempt content-addressed storage. Older versions remain available for audit. Files are delivered as downloads, never executed as HTML. The coordinator must still inspect content against the business acceptance criteria.

## Review and acceptance

Run `inspect` for the current artifact_version and revision. Review input:

```json
{"target_task":"DEMO-GROK", "artifact_version":"<from-inspect>", "reviewer":"Codex coordinator", "note":"Opened the file and checked all acceptance requirements"}
```

```sh
python3 dashboard/execution_records.py --tasks "$WORKSPACE/tasks.json" review --revision <latest-revision> --input review.json
python3 dashboard/execution_records.py --tasks "$WORKSPACE/tasks.json" accept --revision <revision-returned-by-review> --input review.json
```

Only local acceptance creates done. Replacing the delivered artifact requires re-import, review and acceptance. A changed or unreadable retained file is shown as needing review on refresh, and cannot pass acceptance. A receipt saying only done is insufficient. Unknown/disconnected states stay unknown; stop_requested is not stopped.

Optional receipt `decision` contains id, positive integer version, question, recommendation and impact. Local `decide` input contains target_task, decision_id, decision_version and response. Stale responses are refused; a response does not expand authorization. Resolve pending decisions before accepting.

Finally use Refresh dashboard. Both providers appear on the same page. With no new Grok receipt, its observation time and state remain unchanged. Removing an execution card archives its full record in `archived_tasks` and does not stop remote work or delete artifacts. Prior dispatch IDs remain reserved.

## Upgrade and rollback

This schema adds `execution` to managed tasks and preserves legacy fields. No automatic migration of historical executor identities is performed. Unknown old executors remain unconfirmed. Back up the installation pointer and complete workspace while writers and the local server are stopped. Test a fixed candidate release against an isolated workspace first. Do not replace the daily install during development.

On rollback, stop all new writers, preserve the current workspace including receipts and artifacts, then switch the program pointer back. Old versions must use a separate copy of the last pre-upgrade workspace: never let an old writer mutate the new execution records. To return to the candidate, restore its pointer and preserved new workspace. UI rollback does not cancel any remote task. Release acceptance and actual business value remain separate MA-006 gates.
