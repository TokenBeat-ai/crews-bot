# Unified Task status from linked Chat activity

Current rule, approved 2026-12-06; supersedes explicit whole-task submission as a prerequisite for In Review. Applies equally to one or many Chats, without role classification. Primary Chat only controls default navigation.

| Observation | Task state |
|---|---|
| Work has never started | Not Started (`waiting`) |
| Any linked Chat Running | In Progress (`running`) |
| Work has started and all linked Chats Idle | In Review (`review`), automatically |
| User or authorized Agent accepts the current result | Completed (`done`) |
| No Running, but any Chat Unknown or no usable observations | Preserve the saved Task state and explain uncertainty |

Completed stays Completed while there is no new work. A new Running Chat reopens it; after all Chats become Idle it enters In Review. A new native turn observed already finished after acceptance also goes to In Review. Preserve delivery and acceptance history. Never mark Completed based on Idle alone.

In Review means execution is idle and results await inspection. It does not assert successful execution, complete artifacts, or acceptance. An interrupted or failed turn may also need review. Keep its diagnostics available.

## Delivery and acceptance

Register actual updated results as part of the Agent's normal finish step using dashboard/deliver_task.py, or the existing submit/register API. Collection, registration and Task state are separate: absent registration cannot block the automatic transition to In Review. Never fabricate a result or reuse a previous acceptance silently.

The acceptance action still verifies the current result version, artifacts, native pending decisions and human-required policy. It refreshes activity and rejects acceptance if any Chat is Running. In Review alone does not authorize acceptance. Use explicit start before revisions when possible; native activity also updates status automatically, so missed Agent instructions cannot leave an all-Idle Task In Progress.

The local worker records activity transitions without model calls. Unknown evidence stays Unknown. Existing chats should reload this rule; automatic state transitions do not depend on that reload. Preserve CSS, Chat identities/relationships, usage accounting and history.

## Manual completion — current clarification

When a Task is In Review and no linked Chat is Running, the user can Mark as complete without a registered delivery manifest or file. The API saves a task_confirmation acceptance receipt with the user, time, Task revision and available version identity. Missing delivery files do not invalidate this human decision. Existing result/history records are retained. Refresh does not auto-accept. Running is rechecked at action time. Automated Agent review continues to require its own evidence and authorized policy.
