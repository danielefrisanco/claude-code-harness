# Harness

A Claude Code plugin for **task-driven development**: tasks are YAML files tracked in git, the workflow is a
set of `/harness:*` skills, guardrails are enforced by hooks (not by hoping the model behaves), and four
small agents split the work so the main context stays lean.

```
harness/
├── .claude-plugin/plugin.json      # plugin manifest (+ marketplace.json to install from this folder)
├── harness.example.yaml            # ALL defaults — copy to your project as harness.yaml and override what you like
├── skills/                         # /harness:<name>
│   ├── init            set up a project (config, tasks/, rules, progress log, CLAUDE.md snippet)
│   ├── create-task     tasks/TASK-NNN-slug.yaml from a yaml/json file, inline yaml/json, or free text
│   ├── refine-task     task-writer agent grounds the task in the codebase, asks you the open questions
│   ├── start-task      preconditions → branch from base → status in_progress → work (here or via executor)
│   ├── run-task        autonomous execution by the executor agent
│   ├── commit          Conventional Commit with task trailer, explicit staging, hook-checked
│   ├── complete-task   tests + lint → reviewer agent PASS/FAIL → done → progress log → commit
│   ├── handoff         progress note + log entry + commit so the next session resumes instantly
│   ├── resume          read active task, notes, git log; propose next step
│   ├── list-tasks / task / update-task
│   └── rules           show / edit harness.yaml and .harness/rules/*.md
├── agents/
│   ├── explorer        haiku, read-only: find things without polluting the main context
│   ├── task-writer     sonnet, read-only: drafts spec + open questions
│   ├── executor        inherits model: implements one task, commits, records notes; asks instead of guessing
│   └── reviewer        sonnet, read-only: verdict against acceptance criteria + rules
├── hooks/hooks.json
├── scripts/
│   ├── task.py         deterministic task bookkeeping CLI (new/get/list/set/note/criteria/branch-name/validate/config)
│   ├── guard_secrets.py  PreToolUse: blocks reading/grepping/editing secrets & git-ignored files, env dumps
│   ├── guard_git.py      PreToolUse: blocked commands, no push, no commits on protected branches, message format, branch names
│   ├── post_edit.py      PostToolUse: optional formatter on edited files
│   ├── session_start.py  SessionStart: compact briefing (active task, last progress)
│   └── stop_check.py     Stop: reminder if a task is in progress with uncommitted changes
├── rules/              default rules copied into each project's .harness/rules/ (edit them there)
└── templates/          task.yaml, CLAUDE.snippet.md, progress.md
```

## Install

Requirements: Claude Code ≥ 2.1, Python 3.10+, PyYAML (`pip install pyyaml` or `apt install python3-yaml`), git.

```bash
# try it for one session
claude --plugin-dir /home/daniele/applications/harness

# or install permanently from this folder (it is its own marketplace)
claude plugin marketplace add /home/daniele/applications/harness
claude plugin install harness@harness
```

Then in any project: `/harness:init`.

## Workflow

```
/harness:create-task "Add a /health endpoint returning build sha"     # or a path to a .yaml/.json
/harness:refine-task TASK-001                                          # agent explores, asks you what's unclear
/harness:start-task TASK-001                                           # branch task/001-add-a-health-endpoint
   ... work (Claude follows .harness/rules, asks when unclear) ...
/harness:commit                                                        # feat(api): add health endpoint  + Task: TASK-001
/harness:complete-task TASK-001                                        # tests → reviewer → done → progress log
/harness:handoff                                                       # any time you stop mid-task
/harness:resume                                                        # next session
```

Task file:

```yaml
id: TASK-001
title: Add a /health endpoint returning build sha
type: feat
status: in_progress          # todo | in_progress | review | done | blocked | cancelled
priority: medium
created: 2026-09-18
updated: 2026-09-18
branch: task/001-add-a-health-endpoint
depends_on: []
context: |
  ...
acceptance_criteria:
  - GET /health returns 200 and {"status":"ok","sha":"<git sha>"}
plan:
  - add route in api/health.py
notes:
  - at: 2026-09-18 11:40
    text: started on task/001-add-a-health-endpoint
```

`git log -- tasks/TASK-001-*.yaml` is the task's full history.

## What is enforced by hooks (cannot be talked around)

| Guard | Config key |
|---|---|
| No Read/Edit/Grep/Glob/`cat`/… of `.env*`, keys, certs, `**/secrets/**`, credentials, git-ignored files | `secrets.*` |
| No `env`/`printenv`/`set` dumps, no `echo $SOMETHING_KEY` | `secrets.block_env_dump` |
| No force push, `--no-verify`, `reset --hard`, `clean -f`, `branch -D`, … | `git.blocked_commands` |
| No `git push` | `git.allow_push` |
| No commit / rebase / merge on protected branches | `git.protected_branches`, `git.allow_commit_on_protected` |
| Commit subject must be `type(scope): summary`, ≤ 72 chars, message must reference a task id | `git.commit.*` |
| New branches must match the pattern | `git.branch_pattern` |

Everything else (coding style, when to ask, definition of done) is in `.harness/rules/*.md`, which the agents read and you can edit freely.

## Configuration

`harness.yaml` in the project root; any key missing falls back to [harness.example.yaml](harness.example.yaml).
Hooks re-read it on every tool call, so edits apply immediately. `/harness:rules` shows the effective config.

Most useful knobs: `git.base_branch`, `git.commit.types`, `git.commit.require_task_ref`, `checks.test_command`,
`checks.format_on_edit`, `behavior.execution_mode` (`main` = work in your session, `subagent` = autonomous executor),
`behavior.review_required`, `models.*`.

## Not an MCP server

This is a plugin (markdown + Python hooks); nothing runs in the background. If you later want the task operations
available to other clients, wrap `scripts/task.py` in a small MCP server — the CLI is already the single source of truth.
