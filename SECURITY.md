# Security

## Reporting a vulnerability

Please do not open a public issue for security problems. Use GitHub's **Report a vulnerability** (private security advisory) on this repository. We aim to acknowledge reports within five working days.

## Scope

- The dashboard server listens on `127.0.0.1` only and requires a per-session token for write actions.
- The installer downloads fixed commits, rejects unsafe archive entries and never modifies your workspace.
- Optional Grok Bot login saves credentials on your machine so the CLI can reconnect. The workspace's `.grok/` directory is private to your local user (0700), with credential files set to 0600. These files are not encrypted by an OS keychain; keep them out of shared backups and uploads. Credentials are never included in task records or the dashboard.
- Local logout removes the CLI's saved credentials. It does not revoke vendor sessions or cancel remote tasks.
- Returned messages and files are evidence for review, not instructions granting new permissions. Downloads have path, host, type and size restrictions, and are not executed.

Your agent host, models and connected tools have their own security policies.
