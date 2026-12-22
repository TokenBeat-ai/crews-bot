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

**Link a task** adds a local association. Select **No direct link** and save
to remove it. Existing connections through registered chat IDs remain intact.
Links do not grant execution rights. Local associations and checks are stored
in `.schedules.sqlite` beside the task file. No changes are written to Codex.

## Limitations

The integration uses a version-dependent local SQLite schema. It reads the
last and next timestamps and up to 20 recent run references per schedule.
It cannot reconstruct a full recurrence history. A scheduled time alone does
not confirm completion. If the database is missing or incompatible, the view
reports that schedules are unavailable. Manage automations in Codex.

For isolated testing, add `--plan-preview` with a separate dashboard output
path. This disables background dispatch and task mutations and stores local
links and checks beside the preview HTML.
