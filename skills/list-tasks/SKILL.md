---
name: list-tasks
description: List tasks, optionally filtered by status (todo, in_progress, review, done, blocked, cancelled).
argument-hint: [status]
allowed-tools: Bash(python3 *)
---

Tasks$ARGUMENTS:

```!
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/task.py" list $(test -n "$ARGUMENTS" && echo "--status $ARGUMENTS") 2>&1 || true
```

Present the table as-is (do not re-read the files). If the user asked a question about the tasks, answer it from the table;
only open a task file (`task.py get <id>`) when details beyond the table are needed.
