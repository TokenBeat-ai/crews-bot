# Local Electron workspace candidate (MA-014)

The desktop and browser use the same Dashboard, Python service, task registry, reply queue and artifact review. The renderer has no Node API or credential IPC. New interactive Codex sessions use a private App Server adapter; legacy `codex exec` and arbitrary Desktop chats are not migrated.

## Daily-data local candidate

The home page is the existing Dashboard, unchanged. Use the native **Workspace → Codex conversation** menu (browser route `/conversation`) for streaming, approvals and cancellation. No mock data or test controls are injected into the home page. Copied daily records remain references: they cannot dispatch historical native sessions, and no background model review is enabled in this candidate. New managed Codex tasks use the shared registry and reply queue.

## Real Codex route

Validated locally on 2026-12-06 against an existing ChatGPT Pro login and gpt-6-astra: real text deltas, exact command approval deny/accept, native interrupted cancellation and same-thread continuation. These are isolated test results, not acceptance of business tasks or distribution eligibility.

Omit `CREWS_DESKTOP_RUNTIME=mock` to select Codex explicitly at process startup. Requires executable Codex CLI **0.174.0** and an eligible ChatGPT login. The client does not install or reconfigure the CLI. Use an absolute `CREWS_PYTHON` if Finder's PATH cannot find Python; Codex must also be in that process PATH. Default data goes to a separate application user-data workspace. An explicit workspace also isolates Electron's user-data profile beside it.

Account readiness uses account/read, config/read and model/list without starting a model turn. Sending a confirmed task does invoke the chosen runtime. Credentials remain owned by Codex; the product does not read auth.json or copy tokens. Only masked account/route metadata reaches the renderer. API/provider overrides fail closed. Each new turn rechecks the saved identity and native thread/start or thread/resume model/provider response; changes during an active turn stop the connection for reconciliation. There is no API fallback.

Execution starts in a read-only sandbox with approvals routed to the user. Configured MCP servers, apps and web search remain disabled for this bounded candidate. Command/file approvals support **approve once** and **deny**, not persistent policy changes. Permission grants contain only the exact requested fields and use turn scope. Oversized or incomplete requests cannot be approved. Unsupported interaction requests fail closed. Login still uses the official `codex login` flow outside the renderer.

## Streaming, controls and recovery

- Text deltas are persisted before authenticated SSE delivery. Reconnect begins with a full snapshot and monotonic cursor; no model request is made to reconstruct progress. Per-attempt messages are bounded to 60,000 characters and the event tail to 4,096 entries.
- Approval and cancellation controls bind Task, attempt, turn, native request and a unique control ID. Changed duplicates, stale decisions and cross-task requests are rejected. Controls are durably reserved before sending; unresolved delivery is not automatically replayed.
- **Cancellation requested** is separate from **cancelled**. Only native `turn/completed` with `interrupted` confirms cancellation. An unconfirmed interrupt after eight seconds becomes unknown and cannot resume automatically. Partial text stays visible but is not imported as a completed artifact.
- A confirmed cancelled or successfully completed turn can continue through the existing `/reply` queue. It keeps the same native thread, creates a new attempt, preserves prior results and requires current-basis checks. Unknown/failed sessions require reconciliation.
- Closing/reloading the page does not stop the detached runtime. Restarting the HTTP service preserves the exact pending approval and turn. Use **Reconnect local service** after restart to obtain the new HTTP token; saved drafts/output are retained. Refresh only observes and never sends approval or model requests.
- Closing Electron gracefully stops its owned HTTP/observation service. Native attempts may continue. A missing runtime heartbeat is shown as disconnected, not completed or cancelled. A ten-minute unsettled attempt requires reconciliation. This is not a cloud/offline-computer guarantee.

Port 18788 is checked before startup; an occupied port fails rather than attaching to an unknown service. `CREWS_DESKTOP_PORT` selects another isolated port. Same-origin artifact links download through the shared backend without enabling arbitrary new windows.

## Tests and packaging

```sh
python3 -m unittest discover -s dashboard/tests  # from repository root
npm test                                      # from electron/
CREWS_DESKTOP_RUNTIME=mock CREWS_DESKTOP_WORKSPACE=/absolute/path/to/fresh/smoke ./node_modules/.bin/electron test/interactive-smoke.cjs
npm run package
python3 test/packaged-smoke.py  # fresh isolated mock against the packaged app
```

The UI smoke drives the actual Electron renderer and service: submit, streamed pre-approval text, reload/reconnect, approve, reply, cancel, resume, then existing human acceptance. It verifies exact text, one native thread, three attempts and no artifact from cancelled partial output. Use a fresh workspace per test run.

Packaging copies the shared backend/UI into app resources. The local macOS arm64 `.app` remains unsigned/not notarized; Python and real Codex are external prerequisites. No daily installation, publication or auto-update is performed.

## Release gate

Real subscription streaming, command approval/tool effect, cancellation and continuation are verified locally. File-change/permission variants remain protocol-tested only. Quota/login failure, crash recovery, distribution eligibility, signing and cross-machine installation require separate verification. Mock evidence does not establish real model success or user acceptance.

Checked 2026-12-06: [Codex authentication](https://developers.openai.com/codex/auth), [App Server](https://developers.openai.com/codex/app-server), and [Sign in with ChatGPT](https://developers.openai.com/siwc). Commercial/hosted use cannot simply reuse App Server authentication. No application client ID or commercial eligibility has been obtained here. Mobile, cloud, other Coding Plans and lead switching remain outside this slice.

## Internal deterministic fixtures

Mock is retained only for automated regression tests using a fresh explicitly isolated `CREWS_DESKTOP_RUNTIME=mock` workspace. It is not the delivered daily-data candidate. Fixture prompts `[approval]`, `[file]`, `[permissions]`, `[slow]`, `[fail]`, `[no-cancel]` exercise controlled failures without consuming model allowance. Never point these tests at daily records.

## Attach to the existing daily Dashboard

Set `CREWS_DESKTOP_DASHBOARD_URL=http://127.0.0.1:18770/dashboard.html` to open that existing service directly. No workspace is initialized, copied, or launched; closing Electron never stops that service. Browser and Electron then share both the backend and live data. An explicit isolated `CREWS_DESKTOP_WORKSPACE` may still isolate the Electron profile. The Codex conversation menu is disabled in attachment mode because the existing daily service may not provide that candidate feature.

## Standalone integration proposal (documentation only)


## Shared daily workspace mode

The local `crews-bot-desktop/connection.json` under Electron's app-data directory can select an existing `workspace`, `port`, absolute `python`, `codexDirectory`, and `installationRoot`. The latter resolves the current installed release, so browser and Electron launch the same backend. No credentials are stored in this file. Explicit test workspace variables override the local saved connection.

Shared mode requires existing tasks/workflows, verifies `/runtime-info` application/protocol/workspace/Chat/runtime identity, reuses a matching service or starts one if the port is free. A different service is rejected rather than overwritten. Closing Electron leaves this shared service running for browser clients. `.desktop-service.json` preserves Chat capability for the ordinary browser launcher after restart. No workspaces are copied and no model call is needed to open or reconnect. This is a configured local simple version, not a general installer/automatic migration system.
