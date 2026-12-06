# Coordinator entry and Dashboard recovery

Apply only to an explicit Crews Bot coordinator startup/resume, never to a research
or executor Chat that merely reads these files. Use the registered launcher's
`workspace`, `coordinator_cli` and `url`. Never switch installations to hide errors.

## Host identity and default pin

1. Discover the actual current Chat ID and local host through host context/tools.
   Read `coordinator_entry.py --workspace <workspace> inspect`. Do not infer identity
   from a title, sidebar recency or a Task ID. If identity cannot be verified,
   report unresolved ownership and do not claim coordination.
2. If a different active Chat is registered, verify that exact Chat via the host.
   Link to it; do not rename/pin this Chat or take over. An inaccessible record
   remains unresolved. An explicit authorized handover is the only replacement path.
3. Preserve user titles. Otherwise apply the Skill's startup naming convention.
   Read the current Chat's sidebar membership before changing it. If already pinned,
   record baseline `pinned` and do not move it again. Otherwise request membership in
   `pinned` using `move_thread_to_sidebar_section`, without reordering unrelated items.
   Read back the same identity through `list_threads`. A timeout requires readback
   before any retry. Unsupported tooling or unavailable readback is a fallback,
   never a successful pin. No claim of first position or permanent visibility.
4. Call `resolve` with the inspected revision and a JSON input file:

```json
{
  "revision": 0,
  "identity": {"provider": "codex", "host": "local", "chat_id": "ACTUAL-UUID"},
  "identity_evidence": "actual current host Chat observation",
  "explicit_start": true,
  "pin": {
    "state": "confirmed",
    "baseline": "unpinned",
    "requested_by_product": true,
    "identity": {"provider": "codex", "host": "local", "chat_id": "ACTUAL-UUID"},
    "readback_evidence": "host list observation for this Chat in pinned"
  }
}
```

`pin.state` may be `unsupported`, `unavailable` or `failed`; use the actual baseline
or `unknown`. Set `requested_by_product` only when this operation actually requested
the pin; the first recorded pin baseline is retained separately on repeat startup. These permit one recorded coordinator with a manual pin fallback,
but cannot complete a handover. Use the actual receipt, never fill in fictional
success evidence. Repeat startup resolves the same identity without business work.
The CLI response revision is needed for the next operation.

Managed writes use the host's `CODEX_THREAD_ID`. If the host does not export it,
pass `CREWS_COORDINATOR_CHAT_ID` with the actual verified current Chat ID on each
coordinator command. Never substitute the recorded active ID for the caller's ID.
The write gateways reject missing/retired identities once ownership is registered.
The independent Dashboard service remains an authorized user/observer surface;
it is not another coordinator. This is local cooperating-client concurrency
protection, not protection against arbitrary same-user filesystem writes. Do not
edit tasks.json directly; use registered revision-checked APIs.

## Explicit same-host handover

Do not create another Chat without authorization. The source calls `prepare` using
its identity, current revision, `authorized_handover: true`, actual `target` identity
and a nonempty `scope` describing the state, pending decisions and authorization.
Preserve the returned `pending.id`. Preparation never grants the target write access.

In the target Chat, load the exact workspace and scope and confirm its pin through
the host. Call `acknowledge` with target identity/evidence, current revision,
`handover_id`, `loaded_workspace`, exact `loaded_scope`, `loaded_tasks_revision`
(the pending task digest, verified against the tasks just loaded), and the pin receipt.
Call `commit` with those fields and a fresh pin readback. Only then is the target
active. Revision conflicts/timeouts: inspect first, never blindly replay operations.
If inspect shows the target active and the pending ID in retired history, the
commit succeeded; do not commit or dispatch again. Missing acknowledgment, pin
failure, stale revision or changed task records leaves the source active. If task
records changed, cancel and prepare a new handover from current state. Source can `cancel` the matching
pending ID. Interruption leaves a recoverable pending record.

Current Codex tooling cannot prove that a user did not subsequently re-pin an old
Chat. Therefore **retain all retired/temporary pins**, report that the old Chat's
role ended, and let the user remove unwanted pins. No automatic cleanup or unlimited
future removal authority is implemented. Cleanup cannot reactivate an old writer.

## Explicit Dashboard opening and recovery

After resolving the current coordinator, request the launcher's exact URL with the
host's `open_in_codex` capability.
Discover the actual tool, prefer a verified existing tab if supported, and report
its actual result. `queued` means requested/pending; HTTP service readiness does
not establish panel visibility. Only host observation or user confirmation proves
visible opening. Without tab identity, disclose that deduplication is unverified.

Every startup/resume response includes this entry block, localized to the user:

- **Open Dashboard:** actual launcher URL; actual opening outcome (queued, failed,
  requested but visibility unverified, or visibly observed with evidence).
- **Coordinator:** verified active Chat link; pin result/manual fallback.
- **Where to work:** new work and coordination in the coordinator; specific work in
  its execution Chat; progress, outputs and review on Dashboard. Desktop page
  replies are unsupported; native CLI replies only where the existing UI supports them.

This response can scroll away; it is not a fixed host toolbar. Recover through the
pinned coordinator and explicitly request Open Dashboard or resume Crews Bot.
Do not force reopen after closure, poll for visibility, or promise return-to-Chat
or restart hooks. On stale URLs rerun the registered launcher and use its current
URL; never substitute another workspace. Opening and recovery dispatch no work.
