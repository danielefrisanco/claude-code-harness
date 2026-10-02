---
name: complete-task
description: Complete a task — runs test/lint commands, has the reviewer agent check the diff against the acceptance criteria and rules, then marks the task done, logs progress and commits. Refuses on FAIL.
argument-hint: <task-id>
allowed-tools: Bash(python3 *) Bash(git *) Read Edit Agent(reviewer) AskUserQuestion
---

Complete task: $ARGUMENTS

Tool: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/task.py"` (`TASK`).

1. `TASK where <id>`: status must be `in_progress` or `review`, and `checkout` must be this checkout (current
   branch = its `branch`). If it's checked out in another worktree, a background executor may still be running —
   stop and say so; if it's only on its branch, offer `/harness:switch-task <id>` first.
   Working tree must be clean — if not, tell the user to `/harness:commit` first (offer to do it).
2. Run `checks.test_command` and `checks.lint_command` (from `TASK config checks`) if set. On failure: stop, show the output,
   keep the task `in_progress`.
3. If `behavior.review_required`: `TASK set <id> status=review`, then delegate to the `reviewer` agent (foreground) with
   the task id, base branch (`TASK config git.base_branch`), and the test/lint commands. Show its verdict block to the user verbatim.
   - `FAIL`: leave status `review`, add `TASK note <id> "REVIEW: FAIL — <one-line summary>"`, and propose fixes. Stop.
   - `PASS`: `TASK note <id> "REVIEW: PASS — <one-line summary>"` (the status-gate hook requires this exact
     note before `status=done` is allowed — see `tasks.gates.require_review_pass`). Then continue.
4. `TASK set <id> status=done`; `TASK note <id> "done — <how criteria were verified, 1–2 lines>"`.
   If this is blocked, the reason is printed by the hook — do not work around it; it means step 3 was skipped or its note is missing.
5. Append to `behavior.progress_file`:
   `## <date> — <id> done: <title>` + 2–4 bullets (what changed, commits, anything the user must do e.g. push/PR).
6. `git add tasks/ <progress_file> && git commit -m "chore(tasks): complete <id>" -m "Task: <id>"`.
7. Reply: done, branch name, `git log --oneline <base>..HEAD`, and remind that pushing/merging is the user's step
   (`git.allow_push` is false by default).
