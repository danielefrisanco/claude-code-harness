---
name: plan
description: Turn an audit report (path under .harness/audits/) or a free-text goal into a phased implementation plan with sequenced work items and draft acceptance criteria. Saves it under .harness/plans/ for /harness:plan-to-tasks.
argument-hint: <path to an AUDIT-*.md file | free-text goal>
allowed-tools: Bash(python3 *) Bash(git *) Bash(mkdir *) Read Write Agent(planner) AskUserQuestion
---

Plan from: $ARGUMENTS

Tool: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/task.py"` (`TASK`).

1. If `$ARGUMENTS` is a path to an existing file under `<behavior.audits_dir>`, read it as the input
   and use its "Recommended next steps" as the primary goal. Otherwise treat `$ARGUMENTS` as a
   free-text goal.
2. Delegate to the `planner` agent (foreground) with that input, `.harness/rules/*.md` context, and
   the project root.
3. If there are open questions: ask them with AskUserQuestion (batch up to 4, most important
   first). If an answer changes the plan materially, re-run the planner once with the answers folded
   in; otherwise fold them in yourself.
4. Show the user the plan's phase/item structure (titles + acceptance criteria only, not the full
   context prose) and confirm before saving, unless they already said to proceed.
5. Save the plan to `<behavior.plans_dir>/PLAN-<next-number>-<slug of title>.md`
   (`TASK config behavior.plans_dir`; number sequentially by existing files in that dir).
6. Commit if `tasks.commit_task_files`: `chore(plan): <title>` with `Task: TASK-000` trailer
   (respect protected-branch rules).
7. Reply with the file path, phase count, and: "Create the tasks with `/harness:plan-to-tasks <path>`."
