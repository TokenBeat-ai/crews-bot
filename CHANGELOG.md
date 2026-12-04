# Changelog

Versions use dates: `YYYY.MM.DD.N`.

## 2026.12.02.1

- Grok Bot executor support under a Codex coordinator: independent account login, Bot lookup, registered-task dispatch, and on-demand result/attachment retrieval through Dashboard Refresh.
- Separate delivery from local acceptance; preserve message reservations, artifact versions and explicit historical delivery associations.
- Keep existing Codex token usage collection. Grok task-level token/model/cost data remains unavailable.
- Document remote data flow, local credential storage and private-protocol limits.

## Unreleased

- Support Claude Code as a task executor under a Codex coordinator, using native background sessions with isolated working directories and persistent task/session identities.
- Request an attached macOS Terminal on dispatch; return execution receipts and retrieve status, bounded results and versioned artifacts without duplicate dispatch.
- Preserve native permission checks, explicit acceptance and safe continuation; show permission waits and unknown observations truthfully.
- Add registered Claude transcript model/token snapshots, duplicate-message protection and consistent Details/Statistics totals. Unknown model pricing remains unavailable.
- Document the supported CLI versions and limits; update the public landing page and three-executor social preview. Dashboard reply integration remains separate.

- Route the English Three-step plan sample through a separate execution Chat when supported and authorized, with coordinator review and continuation now or later.
- Guide sample users to existing task, output and usage views without adding a second sample or collector.
- Restore cost estimates for freshly verified cumulative snapshots previously blocked by a retained source-change warning; keep reset and incomplete-model guards.
- Document usage-snapshot rollback compatibility. Multi-Thread task aggregation and multi-model cost allocation remain unsupported.

## 2026.11.25.1

First public release.

- Coordinator method, workflow authoring guide and getting-started guide.
- Local dashboard: tasks, workflows and getting started.
- Sample workflow: Three-step plan, covering plan, review, pause and next-day continuation with fictional materials.
- Installer with fixed versions, separate workspace, update and rollback. Works without a GitHub account for public repositories.
- Host support matrix: Codex fully supported; Cursor, Claude Code, Grok Build, Hermes and OpenClaw in development.
