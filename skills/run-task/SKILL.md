---
name: run-task
description: Autonomously execute an already-started task with the executor agent (isolated context). Relays its DONE / NEEDS INPUT / BLOCKED report.
argument-hint: <task-id>
allowed-tools: Bash(python3 *) Bash(git *) Read Agent(executor) AskUserQuestion
---

Run task $ARGUMENTS with the executor agent.

Tool: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/task.py"` (`TASK`).

1. `TASK get <id>` — status must be `in_progress` and `git rev-parse --abbrev-ref HEAD` must equal its `branch`.
   If not, tell the user to run `/harness:start-task <id>` first and stop.
2. Delegate to `executor` (foreground) with: the task id, the exact `TASK` command, the project root
   (`TASK root`), and the test/lint commands from `TASK config checks`.
3. When it returns:
   - `NEEDS INPUT`: read the QUESTION notes from the task and ask the user with AskUserQuestion; append answers as
     `TASK note <id> "ANSWER: ..."` and re-run the executor.
   - `BLOCKED`: `TASK set <id> status=blocked`, note the reason, report.
   - `DONE`: report the summary and suggest `/harness:complete-task <id>`.
