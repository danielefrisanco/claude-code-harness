---
name: audit
description: Audit the codebase (or a path/area) for security issues, dependency/license risk, outdated packages, versioning hygiene, tests and tech debt. Saves a report under .harness/audits/ and commits it.
argument-hint: "[path or area] [focus, e.g. security or dependencies]"
allowed-tools: Bash(python3 *) Bash(git *) Bash(mkdir *) Read Write Agent(auditor)
---

Audit: $ARGUMENTS

Tool: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/task.py"` (`TASK`).

1. Parse `$ARGUMENTS` into an optional scope path (default: whole repo) and an optional focus
   (default: all areas the `auditor` agent covers).
2. Delegate to the `auditor` agent (foreground) with the scope, focus, the project root, and the
   effective `dependencies.*` config (`TASK config dependencies`).
3. Save its report verbatim to `<behavior.audits_dir>/AUDIT-<date>-<slug of scope or "repo">.md`
   (create the directory if needed; `TASK config behavior.audits_dir`).
4. Show the report's **Summary** and **Recommended next steps** sections to the user in full; the
   rest is in the file.
5. If `tasks.commit_task_files` is true and on a non-protected branch:
   `git add <audits_dir>/<file> && git commit -m "chore(audit): <scope or repo> audit" -m "Task: TASK-000"`
   (respect the protected-branch hook; if blocked, tell the user the file exists but is uncommitted).
6. Reply with the file path and: "Turn the findings into a plan with `/harness:plan <path-to-audit>`."
