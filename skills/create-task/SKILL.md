---
name: create-task
description: Create a new task file in tasks/ from a YAML/JSON file path, inline YAML/JSON, or a free-text description. Commits the task file.
argument-hint: <path.yaml|path.json | inline yaml/json | free text>
allowed-tools: Bash(python3 *) Bash(git *) Read AskUserQuestion
---

Create a task from: $ARGUMENTS

Tool: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/task.py"` (call it `TASK` below). Schema/template: `${CLAUDE_PLUGIN_ROOT}/templates/task.yaml`.

1. Decide the input kind:
   - **File path** ending in .yaml/.yml/.json → `TASK new --from <path>`
   - **Inline YAML/JSON** (starts with `{` or contains `title:`) → `TASK new --data '<text>'`
   - **Free text** → derive `--title` (imperative, ≤ 70 chars), `--type`, `--context` (the user's words, lightly cleaned).
     Extract acceptance criteria only if the user stated verifiable outcomes; do **not** invent them.
2. If the resulting task has no acceptance criteria and `tasks.require_acceptance_criteria` is true
   (`TASK config tasks.require_acceptance_criteria`): ask the user one AskUserQuestion — "How will we know this is done?" —
   with 2–3 concrete proposals derived from the description plus Other. Add answers with `TASK criteria <id> --add "..."`.
   If the user says "later", leave it empty and suggest `/harness:refine-task <id>`.
3. If `tasks.commit_task_files` is true and the working tree has no other staged changes:
   `git add tasks/<file> && git commit -m "chore(tasks): create <id> <short title>" -m "Task: <id>"`.
   If you are on a protected branch and the hook blocks the commit, tell the user the file is created but uncommitted — do not work around the hook.
4. Reply with the task id, path, and a one-line next step.
