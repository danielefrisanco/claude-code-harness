---
name: run-task
description: Have the executor agent implement a started task in its own isolated git worktree. By default you wait for it; with --background you keep working (switch tasks, chat) and get its report when it finishes. Relays its DONE / NEEDS INPUT / BLOCKED report.
argument-hint: <task-id> [--background]
allowed-tools: Bash(python3 *) Bash(git *) Read Agent(executor) AskUserQuestion
---

Run with the executor: $ARGUMENTS

Tool: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/task.py"` (`TASK`).

The executor never works in the user's checkout. It runs in a temporary git worktree that Claude Code
creates for it (under `.claude/worktrees/`). There it checks out the task branch, commits all its work,
and releases the branch when it stops. The user's checkout stays theirs the whole time.

1. **Task.** Run `TASK where <id>`. `status` must be `in_progress`. If it isn't, point the user to
   `/harness:start-task <id>` and stop.
2. **Pre-flight.** Run `TASK prepare-isolation <id>`.
   - If `ok` is false: show the `problems` and stop. Each one says what to commit or finish first.
   - Pass on the `notes`. If one says the branch is checked out *in this checkout*, the agent can't
     check it out while it's held here. The tree must be clean; if it isn't, offer `/harness:commit` or
     the handoff procedure. Then run `git switch <base>` (base = `TASK config git.base_branch`), or switch
     to another task's branch if the user wants to keep working on that one. Tell the user which branch
     their checkout is on now.
3. **Launch** the `executor` agent with `isolation: "worktree"`, always. The prompt must contain:
   - the task id, the exact `TASK` command (absolute path), and the task branch from step 1
   - the line `isolated: yes — check out the task branch in your worktree; commit everything and release it when you stop`
   - the test and lint commands from `TASK config checks`
   - any answers from the user to earlier QUESTIONs (see step 4), quoted exactly
   **Background** (`--background` was given, or `behavior.execution_mode` is `background`): run the agent in
   the background and end your turn with a ⏳ heading. Say what's running, that its report will be
   relayed when it finishes, and that the user can keep chatting or `/harness:switch-task` meanwhile.
   **Foreground** (otherwise): wait for it.
4. **When it reports**, relay it in the output-style layout with its verdict in the heading:
   - `DONE`: the criteria checklist and the commits. Next steps: `/harness:switch-task <id>` to check the
     branch out here and look at it, then `/harness:complete-task <id>`.
   - `NEEDS INPUT`: the questions are `QUESTION:` notes in the task's live copy (`TASK get <id>` reads it
     from the branch). Ask the user with AskUserQuestion: one question per QUESTION, with concrete options
     and a recommendation. Then go back to step 3 and put the answers in the prompt; the executor records
     them as `ANSWER:` notes. Don't write those notes from here. The task's live copy is on its branch, and
     `task.py` refuses writes from another checkout.
   - `BLOCKED`: the executor has already set `status=blocked` and noted why. Relay the reason and what
     would unblock the task.
   - No report (the agent was stopped or crashed): run `TASK where <id>` and `git worktree list`. If a
     worktree still holds the branch or has uncommitted changes, give the user its path. Never delete a
     worktree or its changes yourself.
