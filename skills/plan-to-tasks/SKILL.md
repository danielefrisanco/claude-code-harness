---
name: plan-to-tasks
description: Materialize a saved plan (.harness/plans/PLAN-*.md) into TASK-*.yaml files, one per work item, wired together with depends_on in phase order.
argument-hint: <path to a PLAN-*.md file>
allowed-tools: Bash(python3 *) Bash(git *) Read AskUserQuestion
---

Materialize plan: $ARGUMENTS

Tool: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/task.py"` (`TASK`).

1. Read the plan file at `$ARGUMENTS`. If it doesn't exist or isn't a plan produced by
   `/harness:plan`, say so and stop.
2. For each phase in order, for each work item:
   - `TASK new --title "<item title>" --type <type> --context "<context>" --criteria "<c1>" --criteria "<c2>" ...`
   - Record the returned id against the item's position so later phases can reference earlier ones.
   - If the item declared `depends_on` on an earlier item in the plan, resolve it to the new task id.
     `TASK set` takes scalar `key=value` pairs, not lists — set `depends_on` by editing the task
     file's `depends_on:` list directly with Read/Edit, keeping the field order from `templates/task.yaml`.
3. If `tasks.require_acceptance_criteria` and an item had none, ask the user once (batched across
   all such items) rather than inventing criteria.
4. Commit if `tasks.commit_task_files`: `chore(tasks): create <n> tasks from <plan file>` listing the
   ids in the body, trailer `Task: TASK-000`.
5. Reply with a table: task id, title, phase, depends_on. Point out the first task with no
   unmet dependencies as the suggested starting point (`/harness:refine-task <id>` or
   `/harness:start-task <id>`).
