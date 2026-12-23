---
name: my-day
description: Record, find, reschedule or cancel personal to-dos and calendar time, including one-off or recurring plans. Use for My Day, calendar entries, deadlines and recurring plans. Works independently of agent automation.
---

# Personal planning

Use this skill for personal time and commitments. The caller can be a person or any agent acting on a specific user request. No task, chat, agent runtime, background job or automation is required. Never use a scheduled agent to maintain calendar coverage.

Only a separate explicit request for an Agent to perform a specified action on a schedule authorizes creation of an Agent Schedule. A date, repetition, calendar event or deadline alone does not. Ask if execution intent is unclear. Saving plans never executes work or sends invitations.

Run this skill's scripts/plan.py with JSON on stdin. It resolves its registered workspace from installation.json. Alternatively supply --database PATH for a separate personal SQLite store. Use the same target throughout. Keep the supplied text as data. Use local Hong Kong dates and times.

- Read {"op":"view"} to get rev. For availability use {"op":"range","start":"2027-04-01","end":"2027-04-07"} (inclusive). Report only relevant results.
- Submit {"op":"capture","rev":0,"text":"tomorrow 15:00 collect a parcel\nread a book"} with the actual revision. Normalize speech and text into short lines, preserving deadlines and unknown durations. Give explicit dates for relative start dates. Do not infer execution or guess a duration.
- For a recurring event use {"op":"series","rev":0,"name":"Practice","date":"2027-04-01","start":"09:00","end":"09:30","repeat":"custom","days":[0,2,4]}. Modes are daily, weekdays, weekly, monthly and custom. Monday is 0. Weekly and monthly use the first date. Missing month dates are skipped. End time is optional. No expiry is implied. For a series edit include its existing uid and the full revised fields. Reuse the UID, preserve exceptions.
- Cancel one occurrence with {"op":"skip","rev":1,"uid":"...","date":"2027-04-02"}. Only use {"op":"remove_series","rev":1,"uid":"..."} for an explicit entire-series cancellation. Ask which scope if unclear. Undo the latest action only if requested with {"op":"undo","rev":2}.
- Verify the response and read back the relevant dates. On conflict preserve existing entries. Do not retry stale writes blindly. Never upload local data.
