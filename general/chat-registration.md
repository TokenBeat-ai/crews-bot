# Derived Chat registration — required workflow rule

This rule applies when the coordinator, primary Chat, planning Chat, executor or any other managed Chat initiates an authorized child Chat. It is an agent workflow obligation, not a host event interceptor. Manually created host chats and old conversations which have not reloaded instructions are not automatically discovered. Creation must still be authorized and supported by the host.

## Before creation

1. Resolve the registered installation and its current release; read this rule and dashboard/TASK-CHATS.md. Use the existing workspace, never a guessed or test workspace. Confirm the origin Chat's exact provider/namespace/ID and Task from saved records; do not infer identity from titles.
2. Same goal/stage/continuation: reuse the Task. Distinct independent goal: register a new Task using the existing coordinator task-registration flow, preserving all unrelated records. Record the originating Task and Chat in association evidence; this is provenance, not an automatic parent-Task usage rollup. Resolve material ambiguity before creation.
3. When `coordinator-entry.json` has an active owner, designate that coordinator as the registration writer; creators/descendants return their actual creation receipt for registration and must not impersonate the active ID. For unregistered legacy workspaces, designate one registration writer: normally the creator if it has workspace access and the relationship API; otherwise the coordinator. Include the handoff below in the child prompt. Do not ask the child to duplicate the creator's registration.
4. Keep the current primary unless the user explicitly requests transferring primary responsibility. Never rewrite thread_id/native attempt bindings just to change the primary.

## After creation

1. Use the actual returned native ID and verified name. An accepted async creation request without an ID is pending, not registered. Inspect that creation's result before retrying; never duplicate a Chat due to uncertain creation or registration.
2. Read tasks.json revision with execution_records.py inspect, then use its relationships operation=link. Include provider, host namespace, kind, id, name if known, purpose, role, association evidence, and context provenance. Include origin/predecessor only when evidenced. Never claim a fork has fresh independent context.
3. Reference/planning Chats may be primary without gaining execution control. For an explicitly requested primary handoff, link first then use operation=primary with the linked namespaced key and a fresh revision. Preserve old links and outputs. Native dispatch continues to use the execution adapter's own binding.
4. On a revision conflict, reread and reconcile the same ID; don't overwrite concurrent changes. A repeated link must not duplicate the relationship. See dashboard/TASK-CHATS.md for the existing CLI JSON contract.
5. Publish with publish_snapshot.py using the registered workspace's explicit paths, and verify the rendered Task chat_view contains the returned ID/name, the intended primary, and prior history. Report Task ID, Chat name/link, primary changed or unchanged, registration verified or pending. No verified render means no claim that Dashboard registration succeeded.
6. A new Chat is not automatically authorized for usage collection. Record ownership, independence and collection permission only with actual evidence and existing user authorization. Shared/fork/missing sources remain subject to reconciliation; don't add fake flags to make totals look complete.

If tools or workspace access are unavailable, give the coordinator the creation receipt, Task ID, intended relationship and primary choice, explicitly marked registration pending. Resume registration using that same Chat when access returns. Do not silently leave an orphan or claim completion.

## Required child handoff

Pass this concrete block with resolved values, not bare placeholders:

```text
This work is managed by Crews Bot.
Installation root: <registered root>
Workspace: <absolute workspace>
Task ID: <existing or newly registered Task ID>
Origin Chat: <provider / namespace / verified ID>
Purpose and authorized scope: <actual assignment>
Registration writer for this Chat: <creator or coordinator; not both>
Primary choice: <keep current, or explicitly authorized transfer>
Before you create/fork/hand off another Chat, resolve installation.json.current
and read general/chat-registration.md, general/task-status.md and dashboard/TASK-CHATS.md there.
Apply the same registration rule to descendants and pass this block onward.
Report partial results to the designated whole-task writer; that writer must use
dashboard/deliver_task.py and verify its published receipt before claiming Task delivery.
Creation is not registration. Report pending registration if you cannot verify it.
```

The creator must provide this block during creation; relying on the child to remember its parent's context is insufficient. Existing chats need one explicit reload of the current rule before testing. No historical task migration, rename or primary change is required to adopt the rule.

Task progress follows [task-status.md](task-status.md) for every Task. Pass this rule and the designated whole-task status writer to child Chats; report partial deliveries to that writer.
