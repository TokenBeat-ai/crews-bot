# Direct Grok Bot submission

For new direct Bot assignments, use [GROK-CLI.md](GROK-CLI.md). This document describes the earlier optional Routine/callback route.
The coordinator sends a registered task to an existing Grok Bot Routine and immediately publishes the same Dashboard. The user does not copy the task. This route is distinct from observing remote progress or retrieving output. Those capabilities are not automatically implied by submission.

## Setup for an authorized existing Routine

The saved Routine must match the task's allowed IDs and instructions. Verify its owner/session in the official client. Do not create keys or enable broad schedules by inference. The CLI supports an explicit allow-list of task IDs; the remote Routine must also be configured for that scope. A product entry link does not prove connection identity.

Start a process-local credential session from the program release:

```sh
python3 dashboard/grok_dispatch.py --workspace "$WORKSPACE" serve \
  --connection research-routine --agent grok-manual \
  --allow-task T20261202-GROK-PLAN --approved-host api2.cursor.sh \
  --session-id <verified-conversation-id>
```

Open the returned loopback setup URL. Copy the **existing** Routine endpoint and key directly from its client UI into the password fields. Do not paste secrets into chat, shell arguments or logs. Loading the form sends no task. Secrets remain only in this process, expiring after two hours or process exit; a local session token is stored mode 0600 for the coordinator CLI. This release does not silently install persistent credential storage. Restart requires reloading the existing credential; ordinary tasks within the configured scope need no user copy/paste while the session is available.

`--public-dns` is an explicit fallback for local fake-IP DNS: resolve only the approved vendor hostname through DNS-over-HTTPS, pin a public destination IP, retain original-host TLS verification. It never changes system DNS/proxy settings or disables certificate checks. No HTTP redirects or request retries are followed.

## Submit the saved task

```sh
python3 dashboard/execution_records.py --tasks "$WORKSPACE/tasks.json" inspect
python3 dashboard/grok_dispatch.py --workspace "$WORKSPACE" send \
  --task T20261202-GROK-PLAN --revision <current-tasks-revision>
```

The payload comes only from the registered task/handoff, not arbitrary CLI text. A durable dispatch reservation and payload/endpoint hashes are written before networking, with the same task lock/revision protocol. HTTP 200 becomes `sent`/`submitted`; it never becomes completed. Known rejection responses become blocked. Timeouts, ambiguous responses, interrupted sending or uncertain results stay unknown; invoking the same dispatch again makes no new request. Changed input/target under an existing dispatch is rejected. Native Bot/run IDs remain unknown unless independently verified.

Every send publishes the local Dashboard before/after submission where possible. A local snapshot watcher updates an open Tasks/Token page when its saved snapshot changes. It calls only `/snapshot-status`, not Grok and not the usage collector. The existing Refresh dashboard button retains its Codex usage behavior. If publication fails, retry rendering only; never resend the request.

Remote responses are not logged; only HTTP status, bounded byte count, digest and timestamps persist. Credentials never enter task records or handoffs. The loopback setup route requires the session token and same origin; the CLI route requires the protected local session token. This is trusted single-user coordinator access, not an Internet callback service.

## Recovery and limits

If a process dies, a saved sending record already means outcome uncertain and reserves its dispatch permanently. Inspect the actual Bot conversation to reconcile it. Clear a stale local session descriptor only after confirming its exact process has exited; reload credentials into a new process, but do not repeat an uncertain dispatch. A new attempt requires an explicit reconciliation/authorization decision, isolated files and a new dispatch ID. Local disable or process exit stops future submissions, not remote work already submitted.

The current transport sends the first `draft` operation. Multi-turn revision/continuation uses the same business task and must receive its own explicitly authorized delivery identity and remote Routine scope before a future transport extension. Do not bypass the user's review/Continue now gate. Receipt import/review/accept remain separate coordinator operations documented in MANUAL-EXECUTION.md.

The daily installation and globally registered skill are not updated by developing this candidate. Candidate instructions are wired in its own skill/router; deploy only after acceptance, preserving later local changes and new workspace evidence on rollback.
