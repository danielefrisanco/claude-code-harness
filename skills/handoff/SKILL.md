---
name: handoff
description: Write a handoff before ending a session, when context is getting long, or before switching to another task — progress note in the task, entry in the progress log, and a commit — so the next session can resume without re-discovering anything.
allowed-tools: Bash(git *) Bash(python3 *) Read Edit Write
---

Write a handoff for the current work.

```!
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/task.py" active 2>&1 || true; git status --porcelain=v1 --branch 2>&1 | head -20; git log --oneline -5 2>&1
```

1. If there are uncommitted changes: commit them via the `/harness:commit` procedure as a WIP-but-valid commit
   (e.g. `feat(scope): partial — <what works>`), or if the code is broken, note that clearly instead of committing broken tests silently.
2. `TASK note <id> "handoff: DONE: ... | NEXT: ... | BLOCKERS/QUESTIONS: ..."` (one note, concise but complete — file paths, decisions taken, dead ends).
3. Append to `behavior.progress_file`: `## <date time> — <id> handoff` + the same three bullets.
4. Commit: `chore(tasks): handoff <id>` with the task trailer.
5. Reply with the three bullets so the user sees them too.
