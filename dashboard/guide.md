# Crews Bot Dashboard guide

## Tasks
View saved status, next steps, evidence and outputs. Refresh reloads saved task records and collects token usage for registered task-linked Chats when configured. It does not check live task progress or call a model. Your agent verifies completion. Removing a task from the dashboard does not stop execution or delete output.

## Workflows
Choose Prepare to run to use an existing method. Workflow names, descriptions, categories and contents remain in their original language. All workflows you create or import are kept alongside the built-in sample.

## Getting started
Try a sample task: Three-step plan, describe a workflow, or import a workflow. Saving a method does not start a task. Edit the prefilled prompt, copy it, and send it to your agent. Edits apply only to this request.

## Language
The interface uses English. The built-in Three-step plan sample uses English for replies, task records, review notes and deliverables as well. Other work follows the user's requested language. Existing personal tasks and workflows are not translated or overwritten.

## Token Usage
Details shows saved token counts, models used and standard API rate estimates. Statistics groups available values by task or task type. Missing values are excluded from the corresponding total and percentage; valid zero values remain zero. Multiple tasks linked to the same Chat do not multiply its usage.

Refresh dashboard explicitly collects and saves the latest usage when a local source configuration is present. Browser reload only reads the saved page. Collection is local and does not call a model. Estimates use the bundled Standard/short-context price table; they are not account charges. Mixed-model usage without a reliable allocation, missing model data and unknown prices remain unpriced.
