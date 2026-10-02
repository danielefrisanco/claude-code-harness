---
name: list-tasks
description: Task board across all branches and worktrees — each task's live status and where it lives (this checkout, another worktree such as a background agent's, or just its branch) — optionally filtered by status.
argument-hint: [status]
allowed-tools: Bash(python3 *)
---

Tasks$ARGUMENTS:

```!
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/task.py" board $(test -n "$ARGUMENTS" && echo "--status $ARGUMENTS") 2>&1 || true
```

Show the table as-is in a code block (do not re-read the files). WHERE says where each task's live copy is:
`HERE` (this checkout), `worktree <path>` (another checkout — a background agent or another session),
`branch <name>` (not checked out anywhere), `-` (not started); `+N` = commits ahead of the base branch.
If the user asked a question about the tasks, answer it from the table; only open a task (`task.py get <id>`,
which reads the live copy) when details beyond the table are needed. Flag anything odd under "Needs you":
a `done` task whose branch isn't merged, a worktree with uncommitted changes but no running agent.
