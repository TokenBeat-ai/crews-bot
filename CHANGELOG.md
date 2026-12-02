# Changelog

Versions use dates: `YYYY.MM.DD.N`.

## 2026.12.02.1

- Experimental Grok Bot executor support under a Codex coordinator: independent account login, Bot lookup, registered-task dispatch, and on-demand result/attachment retrieval through Dashboard Refresh.
- Separate delivery from local acceptance; preserve message reservations, artifact versions and explicit historical delivery associations.
- Keep existing Codex token usage collection. Grok task-level token/model/cost data remains unavailable.
- Document remote data flow, local credential storage and private-protocol limits.

## Unreleased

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
