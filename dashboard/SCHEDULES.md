# Schedule

## Enable the local view

Use this optional feature on a private, single-account installation. It reads
schedule names, timing, status and conversation references from the local
Codex database. Anyone with access to the dashboard can see those details.
The data source covers the local database, including schedules outside the
current project. Keep the database, dashboard and workspace private.

1. In your Crews Bot installation, create an empty file named
   `workspace/.schedule-enabled`.
2. Restart the dashboard using its standard launcher. It looks for
   `sqlite/codex.db` under `CODEX_HOME`, which defaults to `~/.codex`.
   If starting [the server directly](README.md#run-it), append
   `--schedules-db /path/to/codex.db` to the command instead.
3. Open **Schedule** next to Tasks. Use **Refresh dashboard** to update the
   list. To disable the view, remove the marker or omit the flag and restart.

## Review scheduled work

**Today** uses the server's local date. Upcoming occurrences appear first,
earliest first. Earlier runs follow, most recent first. The list stays empty
when nothing is scheduled. Checking an item affects only that occurrence.

**All Schedules** lists each rule once, with paused and undated rules last.
A Heartbeat returns to its original chat. A Cron starts a separate chat for
each run. Expand **Recent runs** to open an available run.

**Linked Chat** opens the conversation. **Linked Task** appears only when
the exact chat ID belongs to a registered task. Open the task from that row
or check its status, agent, dates and next step when available.

When no chat is linked, choose **Link a Chat** and select a known conversation
or paste a local Codex chat link. **Unlink** removes only that local reference.
The dashboard reads chat names from local Codex state when available.
The association does not redirect runs, change permissions or edit Codex.
Local links and checks are stored in `.schedules.sqlite` beside the task file.

Upgrading from the original Schedule release keeps legacy direct task links
in the database but no longer displays them. Link the relevant chat if needed.
The dashboard never guesses which chat to use from the task title.

## Limitations

The integration uses a version-dependent local SQLite schema. It reads the
last and next timestamps and up to 20 recent run references per schedule.
It cannot reconstruct a full recurrence history. A scheduled time alone does
not confirm completion. If the database is missing or incompatible, the view
reports that schedules are unavailable. Manage automations in Codex.

For isolated testing, add `--plan-preview` with a separate dashboard output
path. This disables background dispatch and task mutations and stores local
links and checks beside the preview HTML.
