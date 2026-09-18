---
name: refine-task
description: Refine a task into an unambiguous spec — the task-writer agent explores the codebase and drafts context, acceptance criteria and a plan; open questions are asked to the user, then the task file is updated.
argument-hint: <task-id> [extra notes]
allowed-tools: Bash(python3 *) Bash(git *) Read Agent(task-writer) AskUserQuestion
---

Refine task: $ARGUMENTS

Tool: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/task.py"` (`TASK`).

1. `TASK get <id>` — load the current task. Any text after the id in the arguments is extra user notes.
2. Delegate to the `task-writer` agent (foreground). Give it: the full task YAML, the user's extra notes, the project root,
   and the instruction to return the YAML deliverable + OPEN QUESTIONS exactly as its definition specifies.
3. If there are open questions: ask them with AskUserQuestion (batch up to 4 per call, most important first).
   If an answer changes the spec materially, you may run the task-writer once more with the answers; otherwise fold them in yourself.
4. Show the user the final spec as a short diff-style summary (title / criteria / plan) and ask for a yes/no confirmation
   unless they already said to proceed without confirmation.
5. Write it: use `TASK set <id> title=... type=... priority=...` for scalar fields, `TASK criteria <id> --add ...` for criteria.
   For `context` and `plan`, edit the YAML file directly (keep the field order) — they are multi-line.
   If a split was suggested and the user agreed, create the extra tasks with `TASK new --data ...` and add `depends_on`.
6. Commit if `tasks.commit_task_files`: `chore(tasks): refine <id>` with `Task: <id>` trailer (respect protected-branch rules).
7. Reply: what changed, remaining open points, and "ready for /harness:start-task <id>" if it is.
