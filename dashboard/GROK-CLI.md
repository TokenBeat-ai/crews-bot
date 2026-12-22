# Direct Grok Bot CLI

Tested platform: macOS. Windows and Linux account/runtime behavior have not been validated.

This client connects directly to the private Grok Bot backend. It does not use desktop clicks, a Routine, a public callback or a community CLI binary. Protocol compatibility is not guaranteed by the vendor. Use one local trusted coordinator and an authorized account.

## Connect once

From the current program release, with WORKSPACE pointing at the intended workspace:

```sh
python3 dashboard/grok_cli.py --workspace "$WORKSPACE" login
# Open the returned URL and complete the normal account verification.
python3 dashboard/grok_cli.py --workspace "$WORKSPACE" login --finish
python3 dashboard/grok_cli.py --workspace "$WORKSPACE" bots
```

The dedicated workspace `.grok/` directory is mode 0700. Credential and pending-login files are mode 0600, written atomically under an exclusive lock. Credentials are local plaintext protected by filesystem permissions, not an OS keychain. Exclude this directory from Git, backups intended for sharing, and report bundles. Neither task records nor the Dashboard contain credentials. No installed application credentials are borrowed. A browser or email check may be required again by the provider. Access tokens refresh before subsequent requests after 15 minutes; a rejected login requires reconnecting. Never print credentials or pass them as shell arguments.

`auth-status` checks the local credential session and refreshes it when due. `logout` removes this workspace's local credential file; it does not revoke vendor sessions or cancel remote tasks. There is no unattended first-login promise.

## Coordinator workflow

Codex remains the coordinator and default executor. Only an explicit Grok Bot assignment authorizes remote dispatch. Read the chosen workflow and check its dependencies; send the necessary approved instructions and inputs, not inaccessible local paths. A Bot description helps selection but does not prove connector access.

1. Register the business task with `execution_records.py register`, including its bounded handoff, authorization and acceptance criteria. Use provider `grok_bot`. Keep unknown session/run IDs empty.
2. Choose the exact Bot UUID from `bots`; do not guess from a display name.
3. Inspect the current task revision and send once:

```sh
python3 dashboard/execution_records.py --tasks "$WORKSPACE/tasks.json" inspect
python3 dashboard/grok_cli.py --workspace "$WORKSPACE" send \
  --task TASK_ID --bot BOT_UUID --revision TASKS_REVISION
```

4. Click **Refresh dashboard**, or run:

```sh
python3 dashboard/grok_cli.py --workspace "$WORKSPACE" result --task TASK_ID
python3 dashboard/grok_cli.py --workspace "$WORKSPACE" refresh
```

Both retrieve the registered message's responses and attachments, save validated evidence and publish the existing Dashboard. Each invocation performs a bounded read, not an always-on monitor. Browser reload alone and the saved-snapshot watcher do not query Grok. Codex local usage refresh is retained.

5. Verify downloaded files against the task's acceptance criteria. Use the existing `execution_records.py review` and `accept` operations with current revisions and artifact versions. Remote success remains reported completion, never local acceptance. New result versions invalidate earlier review.

## Recovery and limits

A durable message UUID and payload hash are stored before sending. Repeated sends are refused, including after a crash or uncertain response. Use `result` to reconcile the original message. Do not delete its reservation or create a replacement dispatch merely because a send timed out. Account failures leave missing progress unknown. No receipt changes authorization.

Only explicitly registered direct-CLI tasks are refreshed. Existing UI/webhook tasks are not guessed or silently migrated. This version targets the selected Bot's main conversation; separate-session routing and task input-file uploads are not included. It permits one unresolved direct task per Bot. Existing external work is not automatically cancelled or managed.

Results are associated through the client message UUID and server turn ID. Attachments resolve only from the matching turn and Bot asset root, then download from the explicitly allowed HTTPS storage host without redirects. Maximum result bundle: 2 MiB and 10 supported files (txt, md, csv, json, pdf, png, jpg). Unsupported or changed endpoints fail closed. Signed URLs are transient and never published. Substantive text-only deliveries with a matching completion settlement or the requested CREWS_RESULT marker can become a local result file for review; a bare done message cannot. Returned attachments enter review even if the short-lived live settlement has expired. This proves delivery, not that the remote Bot has stopped; the coordinator still checks acceptance. Saved settlement evidence is retained across later reads.

Refresh scans at most 20 registered tasks and 4,000 transcript entries per task. Large histories or files require a future scoped extension. Task-level Grok token/model/cost attribution remains unavailable. No hard cancellation, remote app restart, generic agent framework or automatic acceptance is added.

## Historical and asynchronous deliveries

Some long-running tasks deliver under a different server turn ID. The coordinator must verify the original task/attempt/dispatch and the relevant delivery evidence before adding explicit related turn IDs to the local binding. This is not automatic discovery; no general migration command is shipped. Unrelated messages in the same Bot are excluded. Revisions with the same remote filename retain the newest delivered file for review.

## Automatic observation and replies

See [SYNCHRONIZATION.md](SYNCHRONIZATION.md). The service uses bounded status-first observation and a separate explicit reply queue. Only a successful correlated settlement plus validated output produces Awaiting review. A missing settlement or intermediate file is not completion.

## Text skills from Coordinator

After explicit dispatch confirmation, the selected SKILL.md text is sent to
the chosen Bot as part of the bounded message. No local skill paths, companion
files or tool grants are attached automatically. The send record fingerprints
the full message. The Bot does not need to publish its own skill inventory.

An isolated preview can use an existing authorized test connection by setting
CREWS_GROK_AUTH_WORKSPACE to its workspace directory for the server process.
The connection uses that directory's normal token refresh and storage. Leave
this unset for the default workspace account.
