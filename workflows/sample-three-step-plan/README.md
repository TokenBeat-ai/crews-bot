# WF-SAMPLE-001 | Sample: Three-step plan

Try one fictional task with a coordinator and a separate execution Chat: delegate, review, continue, verify, then find the result and usage on the Dashboard. No invitations are sent and no extra paid services are used. Normal host/model usage may still apply.

## 1. Goal and entry

- **Goal:** experience how the coordinator arranges work in another Chat and brings back a verified result.
- **Entry phrase:** "Try the sample task: Three-step plan."
- **Single method:** section 5. Dashboard prompts point here rather than defining another procedure.

## 2. Fixed inputs

> Organize a 30-minute team sharing session next week. Choose a topic, prepare three key points and draft an invitation. The date and participants are not decided yet.

- **Output:** `runs/<task-id>/plan.md` inside the user's workspace, or the already confirmed output location.
- **Language:** English throughout this sample: replies, task title, next steps, evidence, review notes and output. Dashboard interface text stays English. Preserve unrelated existing user content.
- **Labels:** title the task "Sample: Three-step plan", set `is_example: true`, and label the output "Sample plan — Fictional materials".
- **Unknowns:** keep dates, names and owners as `TBD`.
- **Tools:** local file access; separate-Chat creation/contact where available. Usage viewing reuses the existing local collector and Dashboard.

## 3. Parameters

Reuse the confirmed brief, output location and permissions. The fictional brief above is the default. One task and one execution Chat are enough; do not add a second sample.

## 4. Before starting

Explain: "Arrange and review the work here, follow its execution in a separate Chat, and find progress and results on the Dashboard."

Check the actual host's creation, contact and resume capabilities. Reuse existing authorization; if separate-Chat creation is not authorized, ask only for that missing choice. Do not repeat an already confirmed checklist. If the capability is unavailable, offer a manual hand-off, or current-Chat execution only if the user chooses it. State "Current-Chat sample" for that fallback; never claim independent execution occurred.

## 5. Steps

1. **Arrange and register.** Check for an existing matching sample before creating anything. On the supported authorized path, create one execution Chat and obtain its real ID/link before drafting. On timeout, reconcile the receipt before retrying. The coordinator registers one task with status `running`, `work_type: "Planning"`, the sample label, output path and actual execution link; in Codex use `execution_provider: "codex"` and the executor's `thread_id`, not the installation/coordinator Chat ID. Follow [task links](../../general/getting-started.md#4-language-and-data). Re-render the Dashboard and show the execution link. If creation fails, report the failure and next action without inventing a link or silently drafting here.
2. **Delegate the draft.** Pass this workflow, the task ID, confirmed brief, output location and scope to the executor. It writes exactly three steps, each with an action, owner placeholder and completion criterion. Only the executor writes the plan; only the coordinator writes task records.
3. **Return for review.** The coordinator reads the actual plan, checks the three steps and sample label, and sets status `review` with next step "Review the sample plan". Show the output link and ask for feedback in the coordinator Chat. A worker message alone is not proof of delivery.
4. **Apply feedback and offer continuation.** Have the executor update the same file and record the review result. After approval, set status `waiting`, next step "Choose Continue now or Continue later". Ask "Continue now to finish the sample, or continue later?" Approval alone is not final completion. Do not require waiting until tomorrow or continue without the user's choice.
5. **Resume and verify.** On explicit continuation, reuse the same task and execution Chat, read the saved plan, and add a short invitation draft without sending it. If the executor cannot be resumed, report the limitation and arrange an explicit recovery rather than claiming success. The coordinator verifies all three steps, review notes and invitation draft in the saved file, then sets status `done` with real `verified_at` and English evidence. Missing output or unfinished work remains incomplete.
6. **Show the result and usage.** Open the existing Dashboard. In Tasks, point out this sample's status, next step, **Open task** and **Open output**. In **Token Usage**, locate the same task. Reuse existing applicable usage consent; otherwise obtain consent for this sample's source before configuring collection through the existing supported setup. Use **Refresh dashboard** when authorized collection is configured. A browser reload alone does not collect usage. Check the resulting card: show actual saved usage/model evidence, or explain the specific unavailable/not-collected/error state and the next supported action. Do not repeatedly refresh an unsupported source or expand to unrelated Chats. If setup or collection is broken, report it separately; do not build or repair the Token system as part of this sample.

## 6. Usage and recovery boundaries

- A linked task is not proof that usage was collected. Missing values stay unknown, never zero; model identity must come from execution evidence, not the model picker.
- A shared installation/coordinator Chat includes other work. Do not call its cumulative usage this sample's exact cost, sum coordinator and executor values without proven boundaries, or duplicate shared-source usage. Explain cumulative scope when relevant. Cost availability is not required to finish the sample.
- If interrupted, resume the same task from its saved step; do not register another sample. Show recorded state honestly, not as live monitoring.
- Usage failure does not undo a verified plan or hide the task. Report artifact completion and usage availability separately.

## 7. Acceptance

- The supported path has a real separate execution Chat and a coordinator review/return path; a fallback is clearly labelled.
- The English sample plan has three steps with completion criteria, review notes and an unsent invitation draft.
- The same task survives review, waiting and continuation. The coordinator verifies the file before recording completion.
- The user can find the task's execution Chat and output on the existing Dashboard, and receives either real usage evidence or an honest explanation of its absence.
- No external messages, invitations, purchases, web searches, extra paid services or unrelated task changes occur.
