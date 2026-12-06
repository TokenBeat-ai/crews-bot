# Managed Codex CLI text tasks

This adapter creates explicit CLI sessions for Dashboard continuation. It does not migrate an arbitrary existing Desktop chat. See [SYNCHRONIZATION.md](SYNCHRONIZATION.md) for support limits, observations, permissions and recovery.

A coordinator supplies a private local JSON request with `task_id`, `attempt_id`, `dispatch_id`, `title`, `goal`, `authorization`, `acceptance`, and `cwd` (an existing dedicated execution directory outside the Dashboard workspace). Optional `executable` selects an installed CLI; the adapter checks the pinned version. Browser requests cannot select commands, paths, executables or credentials.

```sh
python3 dashboard/codex_cli.py run --workspace <workspace> --request <private-request.json> --revision <tasks-sha256>
python3 dashboard/codex_cli.py result --workspace <workspace> --task <task-id>
```

The run command durably reserves a dispatch, starts a detached CLI helper and returns without waiting for completion. It is model work, so use it only for an explicit user task. The service collects events and publishes state/results automatically. The result command only reads existing local evidence; it never starts a process/model to query progress. A process start or thread ID alone is not Running. A successful final turn plus bounded text and exit evidence produces an immutable artifact awaiting review.

Dashboard replies resume the exact saved session after validating the current artifact manifest and authorization. Initial supported shell access is read-only, with no automatic approval or sandbox bypass. Work requiring unsupported native interaction stops for coordinator repair. No auto retry or silent replacement conversation is allowed. Native output/session schemas beyond the pinned route fail unavailable. Local `.codex-runs/` request/log/exit files are private execution evidence and must not be published.

## Independent workspace interactive route (MA-014 candidate)

New opt-in workspace tasks use `interactive_codex.py` over the Codex 0.174.0 App Server protocol. `codex_cli.py` routes only attempts explicitly marked `transport=app-server` to this adapter. Existing exec sessions retain the original route. The interactive route reuses the execution registry, artifact imports, reply queue and human review, adding a private per-attempt stream/control journal. It supports streamed agent text, exact one-time approvals, native-confirmed cancellation and same-thread continuation after successful completion or confirmed interruption. Unknown settlement is never retried. See [Electron workspace](../electron/README.md) for local mock instructions, supported scopes and the remaining real-account release gates.
