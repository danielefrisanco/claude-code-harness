---
name: rules
description: Show or change the harness configuration (harness.yaml) and the project rules (.harness/rules/*.md). Validates the config after edits.
argument-hint: [show | <what to change>]
disable-model-invocation: true
allowed-tools: Bash(python3 *) Bash(cat *) Bash(ls *) Read Edit AskUserQuestion
---

Request: $ARGUMENTS

Config (effective, defaults merged):
```!
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/task.py" config 2>&1 || true; echo "--- rules:"; ls "$(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/task.py" config behavior.rules_dir 2>/dev/null || echo .harness/rules)" 2>&1 || true
```

- `show` / empty: summarise the config in a compact table grouped by section (tasks, git, secrets, checks, behavior, models)
  and list the rule files. Mention which values differ from the plugin defaults (`${CLAUDE_PLUGIN_ROOT}/harness.example.yaml`).
- A change request: edit **`harness.yaml` in the project** (never the plugin's example file) or the relevant `.harness/rules/*.md`.
  Keep comments. If the request is ambiguous (e.g. "make commits stricter"), ask what exactly.
  After editing, run `task.py config` to validate it still parses and echo the changed keys.
- Reminder to include when relevant: hooks read `harness.yaml` on every tool call, so changes apply immediately; rule files are
  read by agents at the start of each task.
