---
name: switch-task
description: Switch this checkout from the current task to another one. Commits and notes the current work (never stashes), then checks out the target's branch, or starts it if it's still todo. Both tasks stay in_progress on their own branches.
argument-hint: <task-id>
allowed-tools: Bash(python3 *) Bash(git *) Read Edit Write AskUserQuestion
---

Switch to task: $ARGUMENTS

Tool: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/task.py"` (`TASK`).

State:
```!
git status --porcelain=v1 --branch 2>&1 | head -20; echo "--- active here:"; python3 "${CLAUDE_PLUGIN_ROOT}/scripts/task.py" active 2>&1 || true; echo "--- board:"; python3 "${CLAUDE_PLUGIN_ROOT}/scripts/task.py" board 2>&1 || true
```

Every task keeps its state on its own branch, so switching doesn't change any status. The task you
leave stays `in_progress`, and the board (`TASK board`) still shows it and where it is.

1. **Target.** Run `TASK where <id>`.
   - `status` is `done` or `cancelled`: tell the user and stop.
   - `checkout` is a *different* directory from this one: another session or a background agent has it
     checked out. Don't touch it. Tell the user the path. If it's a background run, they'll get its report
     when it finishes. To work there by hand, they can open a terminal in that directory and run `claude`.
     Stop.
   - `checkout` is this directory: you're already on it. Go to step 4.
2. **Park the current work** (only if this checkout is on a task branch, i.e. `TASK active` printed an id):
   - Tree dirty: follow the `/harness:handoff` procedure (`${CLAUDE_PLUGIN_ROOT}/skills/handoff/SKILL.md`).
     That means a valid commit of the work in progress, a `handoff:` note, and a progress-log entry. **Never
     `git stash`.** A stash is invisible to the task history, to the board and to other checkouts, and it's
     easy to lose.
   - Tree clean but this session did work the notes don't record yet: write just the `handoff:` note and
     commit it (`chore(tasks): handoff <id>`).
   - Otherwise there's nothing to park.
   - If this checkout is on the base branch or another non-task branch with uncommitted changes, ask the
     user what to do with them (commit on a branch, stash themselves, or abort). Don't decide for them.
3. **Go to the target.**
   - It has a branch: `git switch <branch>`.
   - It has no branch (status `todo`): follow `/harness:start-task <id>`. Its preconditions, gates and
     `tasks.wip_limit` apply. If the WIP limit blocks it, tell the user which tasks are in progress and
     stop. Raising the limit or finishing a task is their call.
4. **Brief.** Follow the `/harness:resume` procedure for the task that's now active here. End with the
   "From → To" line (`TASK-003 (paused, committed) → TASK-005`) and the next step.
