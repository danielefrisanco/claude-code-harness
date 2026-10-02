---
name: start-task
description: Start working on a task — verifies preconditions, creates the task branch from the base branch, marks the task in_progress and briefs the work (in this session, or hands it to the executor agent in an isolated worktree — waiting or in the background — depending on behavior.execution_mode).
argument-hint: <task-id>
allowed-tools: Bash(python3 *) Bash(git *) Read Agent(executor) AskUserQuestion
---

Start task: $ARGUMENTS

Tool: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/task.py"` (`TASK`).

State:
```!
git status --porcelain=v1 --branch 2>&1 | head -20; echo "--- active:"; python3 "${CLAUDE_PLUGIN_ROOT}/scripts/task.py" active 2>&1 || true
```

Preconditions (check these yourself before calling `TASK set status=in_progress`, so the user gets a clear
explanation instead of a raw hook denial — the hook enforces all three of these hard, it will not budge):
- Task exists and status is `todo` or `blocked` (`TASK get <id>`). If it has no acceptance criteria, run
  `/harness:refine-task` first — `tasks.gates.require_acceptance_criteria_before_start` will block the start otherwise.
- `depends_on` tasks are all `done` (check with `TASK list --json`). If not, tell the user which ones and stop —
  `tasks.gates.require_dependencies_done` blocks starting with unmet dependencies; it is not a suggestion.
  If the dependency is genuinely stale, the user can remove it from the task file, not bypass the gate.
- Fewer than `tasks.wip_limit` tasks are `in_progress` across all branches and worktrees (`TASK board`
  shows the count; the `TASK set` call enforces it). If the limit is reached, tell the user which tasks
  are in flight and stop — finishing one, `/harness:switch-task`, or raising the limit is their call.
- Working tree is clean. If dirty, ask the user: stash, commit elsewhere, or abort.

Steps:
1. `base=$(TASK config git.base_branch)`; `branch=$(TASK branch-name <id>)`; `prev=$(git rev-parse --abbrev-ref HEAD)`.
2. `git checkout <base> && git pull --ff-only` (skip pull if no remote). Then `git checkout -b <branch>`.
   If the branch already exists, `git checkout <branch>` instead.
3. `TASK set <id> status=in_progress branch=<branch>` and `TASK note <id> "started on <branch>"`.
4. If `tasks.commit_task_files`: `git add tasks/ && git commit -m "chore(tasks): start <id>" -m "Task: <id>"`.
5. Read `.harness/rules/*.md` (all of them, once) and the task file. Print a compact brief: goal, criteria, plan, rules that matter here.
6. Execution (`behavior.execution_mode`, or the user's explicit wish for this task):
   - `main` (default): continue in this session. Follow the executor procedure
     (`${CLAUDE_PLUGIN_ROOT}/agents/executor.md`, not isolated) yourself, with one difference — you *can* ask the
     user directly, so ask when something is unclear instead of writing QUESTION notes.
   - `subagent` / `background`: the executor works in its own worktree, so release the branch here first —
     `git switch <prev>` (the branch this checkout was on before step 2) — then follow `/harness:run-task <id>`
     (with `--background` for `background`).
