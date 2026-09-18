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
Do **not** set `status=done` here — that is what `/harness:complete-task` is for (it runs the checks); tell the user so.
Commit the task file if `tasks.commit_task_files` (`chore(tasks): update <id> — <what>`, `Task: <id>` trailer), respecting branch rules.
Confirm in one line.
