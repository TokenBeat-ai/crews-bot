# Dashboard review · Batch 13

Open three separate tabs at the same window size and zoom. The letter appears in the browser tab title only. There is no wrapper, toolbar, or layout switcher between designs.

## From a checkout of this branch

Run `python3 previews/b13/build.py` from the repository root. Open the three resulting HTML files in `previews/b13/dist/`. The files work offline. No installation, account, running server, or personal workspace is required.

## From an existing main checkout

Keep the current checkout intact and add a separate worktree.

```sh
git fetch origin refs/heads/design/b13-ui-comparison
git worktree add --detach ../crews-ui-review FETCH_HEAD
cd ../crews-ui-review
python3 previews/b13/build.py
```

## Review tasks

1. Find the exhibition captions awaiting review. Open the current and previous documents. Which one includes the photographer credit?
2. Find the linked Chats. Return to the same task and check whether your filter and position survived.
3. Open Schedule and follow the caption check back to its task. Locate the caption workflow under Resources.
4. In Usage, open Statistics and compare token counts. Repeat the task review at a narrow width.

Record the first place you hesitated, any lost context and the version you would use daily. Choose separately for wide and narrow windows if needed. Use the same zoom and one full-size tab at a time. In C, clicking a task title opens detail. Expand still works inline. Split view is optional on wide screens.

| Tab | Presentation |
| --- | --- |
| A | Original dashboard at d6b7ec2 |
| B | 13.3 · table styling |
| C | 13.4 · task cards and detail navigation |

All three use the same fictional records and read-only responses. All usage amounts and rates are illustrative. The dates are fixed so stale indicators may appear. External navigation, real dispatch, native app actions and persistent writes are unavailable. The builder uses the public dashboard template in this checkout. It does not read the installed dashboard, tokens, or user files.
