# Grok result receiver

For new direct Bot assignments, use [GROK-CLI.md](GROK-CLI.md). This document describes the earlier optional Routine/callback route.
Status: real Grok result received on 2026-12-02 at 14:45 Hong Kong time, with matching artifact hash; Dashboard Refresh verified. Candidate only, not deployed to the daily installation.

`python3 dashboard/grok_results.py --workspace WORKSPACE --task TASK_ID --port 18784`

This listens only on loopback. A remote Grok computer cannot reach loopback directly. An explicitly approved HTTPS relay must forward only this separate port, never the Dashboard port. The user explicitly authorized the bounded temporary relay on 2026-12-02. No relay is started automatically. Future deployment remains separate from this local candidate.

The process writes `.grok-result-session.json` with mode 0600 containing a short-lived, task-bound bearer capability. This capability permits receipt submission only, not reading tasks, executing commands, accepting work or changing permissions. Do not put it into reports, version control, URLs, or general account credentials. Stop the process to revoke it; it expires after two hours. Remove stale descriptors only after verifying the owning process has exited.

POST `/result` with Authorization Bearer and JSON containing `receipt` and `files`. Receipt follows the existing execution_records schema, source executor_report, exact bound task/attempt/dispatch/provider/agent. Files is an ordered list of `{name,base64}` matching receipt.artifacts manifests `{name,size,sha256,version}`. Reported completion requires an actual artifact. Arbitrary download links and filesystem paths are rejected. The receiver does not execute output or trust external acceptance claims.

Successful receipt import saves content-addressed artifacts and automatically publishes the existing local Dashboard. Its Refresh action also renders saved results; no remote polling is required. New versions require a new review. Duplicate and old observations are quarantined. A busy response can retry the same event; this never resends the task to Grok.

Validation must include a real result sent from Grok's computer, not a local curl or a downloaded file re-uploaded by the coordinator. Preserve proof of receipt, file hash and visible Dashboard result. Until that passes, the result has not been retrieved automatically.

## Coordinator sequence

1. Register the task and verify the existing Routine scope. Start the receiver for that task.
2. Start the approved relay forwarding only receiver port 18784. Bind its exact URL with `python3 dashboard/grok_results.py --workspace WORKSPACE --task TASK_ID --set-public-url https://APPROVED-HOST/result`.
3. Load the existing Routine credential using DIRECT-GROK.md and send. The dispatcher attaches the bound `result_delivery` protocol, URL and short-lived capability to the request; these are not persisted in task records or handoffs. A wrong-task, expired or unconfigured return session blocks a new dispatch.
4. The Routine must POST its receipt and real file bytes directly after execution using crews-result-v1. The receiver saves and publishes automatically. User Refresh shows the returned evidence; no copying or importing is required.
5. Review the actual artifact. Acceptance is a separate coordinator action after user review. Close the relay and receiver when the authorized run ends. Reopen/rebind a fresh session before later runs; a closed relay cannot receive new results. Never resend an ambiguous task to repair a return channel.

The live recovery used the existing completed draft, sent by Grok from its cloud computer directly into the receiver. It did not regenerate the task. The routine's callback instruction is configured separately for future dispatches.
