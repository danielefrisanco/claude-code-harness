---
name: resume
description: Resume work in a fresh session — reads the active task, its notes, the progress log tail and recent git history, then proposes the next concrete step.
allowed-tools: Bash(git *) Bash(python3 *) Read
---

```!
cd "$(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/task.py" root 2>/dev/null || pwd)"; id=$(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/task.py" active 2>/dev/null); echo "ACTIVE: ${id:-none}"; test -n "$id" && python3 "${CLAUDE_PLUGIN_ROOT}/scripts/task.py" get "$id"; echo "--- branch/status:"; git status --porcelain=v1 --branch | head -15; echo "--- log:"; git log --oneline -8; echo "--- progress tail:"; tail -n 15 "$(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/task.py" config behavior.progress_file 2>/dev/null || echo .harness/progress.md)" 2>/dev/null || true
```

From the above (do not re-read files already shown):
- If there is an active task: state where it stands (criteria done/pending from notes), then read `.harness/rules/*.md`
  once and propose the single next step. Ask before doing anything destructive or ambiguous.
- If there is none: show `task.py list --status todo` and ask which to start (recommend by priority and dependencies).
- If the branch does not match the task's `branch`, flag it before anything else.
