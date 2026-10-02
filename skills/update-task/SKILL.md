---
name: update-task
description: Update task fields (status, priority, type, title, branch), add a note, or add acceptance criteria — e.g. block or cancel a task.
argument-hint: <task-id> <field=value ... | note "text" | criteria "text">
allowed-tools: Bash(python3 *) Bash(git *)
---

Update: $ARGUMENTS

Tool: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/task.py"` (`TASK`).
- `field=value` pairs → `TASK set <id> key=value ...` (status ∈ todo|in_progress|review|done|blocked|cancelled)
- `note "text"` → `TASK note <id> "text"`
- `criteria "text"` → `TASK criteria <id> --add "text"`

Setting `status=blocked` or `cancelled` requires a reason: add it as a note (ask if the user gave none).
If `task.py` refuses because the task "lives on branch …", its live copy is on another branch or worktree: offer
`/harness:switch-task <id>` (or, if a background agent holds it, wait for its report) — never bypass the refusal.
Do **not** set `status=done` here — that is what `/harness:complete-task` is for (it runs the checks); tell the user so.
Commit the task file if `tasks.commit_task_files` (`chore(tasks): update <id> — <what>`, `Task: <id>` trailer), respecting branch rules.
Confirm in one line.
