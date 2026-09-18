---
name: task
description: Show one task in full (status, criteria, plan, notes, branch).
argument-hint: <task-id>
allowed-tools: Bash(python3 *) Bash(git *)
---

```!
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/task.py" get $ARGUMENTS 2>&1 || true
```

Summarise in ≤ 8 lines: status/branch, the criteria with what is known about each, last note, and the obvious next command.
If the task is in progress, also show `git log --oneline <base>..HEAD` for its branch.
