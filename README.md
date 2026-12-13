# Harness

A Claude Code plugin for **task-driven development**: tasks are YAML files tracked in git, the workflow is a
set of `/harness:*` skills, guardrails are enforced by hooks (not by hoping the model behaves), and four
small agents split the work so the main context stays lean.

```
harness/
├── .claude-plugin/plugin.json      # plugin manifest (+ marketplace.json to install from this folder)
├── harness.example.yaml            # ALL defaults — copy to your project as harness.yaml and override what you like
├── output-styles/harness.md        # "harness:Harness" output style: terminal-first replies (status heading, Needs you last)
├── skills/                         # /harness:<name>
│   ├── init            set up a project (config, tasks/, rules, progress log, CLAUDE.md snippet)
│   ├── create-task     tasks/TASK-NNN-slug.yaml from a yaml/json file, inline yaml/json, or free text
│   ├── refine-task     task-writer agent grounds the task in the codebase, asks you the open questions
│   ├── start-task      preconditions → branch from base → status in_progress → work (here or via executor)
│   ├── switch-task     commit + note the current task, check out another one (or start it) — never stashes
│   ├── run-task        executor agent in its own git worktree; foreground, or --background while you keep working
│   ├── commit          Conventional Commit with task trailer, explicit staging, hook-checked
│   ├── complete-task   tests + lint → reviewer agent PASS/FAIL → done → progress log → commit
│   ├── handoff         progress note + log entry + commit so the next session resumes instantly
│   ├── resume          read active task, notes, git log; propose next step
│   ├── list-tasks      task board across all branches and worktrees (live status + where each task lives)
│   ├── task / update-task
│   ├── rules           show / edit harness.yaml and .harness/rules/*.md
│   ├── audit           auditor agent → security/license/version/test/tech-debt report in .harness/audits/
│   ├── plan            planner agent → phased plan (from an audit or free text) in .harness/plans/
│   ├── plan-to-tasks   materialize a plan's work items into TASK-*.yaml, wired with depends_on
│   ├── add-dependency  license_check.py verdict on a candidate library before it's installed
│   └── release         semver bump from Conventional Commits, changelog, local git tag (no push)
├── agents/
│   ├── explorer        haiku, read-only: find things without polluting the main context
│   ├── task-writer     sonnet, read-only: drafts spec + open questions
│   ├── executor        inherits model: implements one task, commits, records notes; asks instead of guessing
│   ├── reviewer        sonnet, read-only: verdict against acceptance criteria + rules
│   ├── auditor         sonnet, read-only: security/dependency-license/version/test/tech-debt audit
│   └── planner          sonnet, read-only: audit/goal → phased plan with sequenced work items
├── hooks/hooks.json
├── scripts/
│   ├── task.py           deterministic task bookkeeping CLI (new/get/board/where/set/note/criteria/branch-name/
│   │                     prepare-isolation/validate/config) — reads each task's live copy across branches/worktrees
│   ├── version.py        deterministic semver CLI (current/next/changelog/sync-manifest/tag) — tags are the source of truth
│   ├── license_check.py  resolves a package's SPDX license (PyPI/npm/crates.io) and classifies it against dependencies policy
│   ├── guard_secrets.py  PreToolUse: blocks reading/grepping/editing secrets & git-ignored files, env dumps
│   ├── guard_git.py      PreToolUse: blocked commands, no push, no commits on protected branches, message format, branch names
│   │                     (each git call judged in the checkout it acts on — `cd <dir> &&`, `git -C <dir>`)
│   ├── post_edit.py      PostToolUse: optional formatter on edited files
│   ├── session_start.py  SessionStart: compact briefing (active task, tasks in flight elsewhere, last progress)
│   └── stop_check.py     Stop: reminder if a task is in progress with uncommitted changes
├── rules/              default rules copied into each project's .harness/rules/ (edit them there; includes dependencies.md)
└── templates/          task.yaml, CLAUDE.snippet.md, progress.md
```

## Install

Requirements: Claude Code ≥ 2.1, Python 3.10+, PyYAML (`pip install pyyaml` or `apt install python3-yaml`), git.

```bash
# install permanently — this repo is its own marketplace
claude plugin marketplace add danielefrisanco/claude-code-harness   # or a local clone's path
claude plugin install harness@harness

# or try a local clone for one session
git clone https://github.com/danielefrisanco/claude-code-harness.git
claude --plugin-dir ./claude-code-harness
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

### Several tasks at once, and background work

A task's state (status, notes) is committed **on its own branch**, so while it's open, the copy on that
branch is the live one. `main` still shows it as `todo` until the branch merges. The harness works with
that instead of hiding it:

```
/harness:list-tasks                       board across all branches + worktrees: live status, WHERE it lives
                                           (HERE / worktree <path> / branch <name>), commits ahead of base
/harness:switch-task TASK-002             commit + note what you have on TASK-001, check out TASK-002 (or
                                           start it if it's todo). Both stay in_progress; nothing is stashed
/harness:run-task TASK-003 --background   executor agent works on TASK-003 in its own git worktree
                                           (.claude/worktrees/…) while you keep going; ⏳ → report when done
/harness:run-task TASK-003                same isolation, but you wait for the report
```

- **Isolation:** the executor always runs in a temporary worktree that Claude Code creates
  (`isolation: worktree`). It switches to the task branch there, commits everything (even unfinished work,
  with a message that says so), then runs `git switch --detach` to free the branch. It never touches your
  checkout. `task.py prepare-isolation <id>` checks beforehand that the branch has `harness.yaml`, the rules
  and the task file committed, and that no other checkout holds the branch.
- **No forked task history:** `task.py set/note/criteria` refuse to write a task whose live copy is on
  another branch or worktree, and point you to `/harness:switch-task`. `task.py get` reads the live copy
  wherever it is.
- **Limits:** `tasks.wip_limit` (default 3) caps how many tasks are `in_progress` at once, counted across
  all branches. Dependencies (`depends_on`) count as done only once they're done *on the branch you start
  from*, i.e. merged into the base.
- **Questions from a background run:** the executor can't ask you directly. It writes `QUESTION:` notes and
  reports `NEEDS INPUT`, the main session asks you, and a re-run records your answers as `ANSWER:` notes.

Task file:

```yaml
id: TASK-001
title: Add a /health endpoint returning build sha
type: feat                   # feat | fix | chore | docs | refactor | test | perf | spike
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

A `spike` is a time-boxed study or prototype whose deliverable is findings and a recommendation, not
shipped code. Its findings go in a committed doc, `docs/spikes/<id>-<slug>.md`, named in its acceptance
criteria; the reviewer judges that doc and does not require code or test changes. `spike` is a task type
only: commits on a spike task use `docs`, `chore` or `test`.

`git log -- tasks/TASK-001-*.yaml` is the task's full history.

## Auditing, planning and releasing

For work that's bigger than one task, or that starts from "what shape is this codebase in" rather
than a known task:

```
/harness:audit [area]                    auditor agent → .harness/audits/AUDIT-...md
                                          (security, dependency licenses, outdated/vulnerable packages,
                                           versioning hygiene, test coverage, tech debt)
/harness:plan <audit path | goal>        planner agent → .harness/plans/PLAN-...md
                                          (phased, sequenced work items with draft acceptance criteria)
/harness:plan-to-tasks <plan path>       TASK-*.yaml per work item, wired with depends_on
   ... then the normal /harness:refine-task → start-task → commit → complete-task loop ...
```

Adding a library goes through a license check first, against the allow/review/disallow lists in
`harness.yaml` → `dependencies.*` (default: permissive licenses — MIT/Apache-2.0/BSD/ISC/… — are
pre-approved; anything else needs your explicit sign-off):

```
/harness:add-dependency <package> [pypi|npm|cargo]
```

Cutting a release is deterministic, not vibes: `version.py` reads git tags as the source of truth,
computes the next [SemVer](https://semver.org/) version from Conventional Commits since the last tag
(`feat`→minor, `fix`/`perf`→patch, `type!:`/`BREAKING CHANGE:`→major), and writes a
[Keep a Changelog](https://keepachangelog.com/) entry:

```
/harness:release [patch|minor|major]     compute next version, update CHANGELOG.md, tag locally (never pushes)
```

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
| Task status transitions follow a state machine (e.g. `done` only from `review`) | `tasks.gates.allowed_transitions`, `.enforce_state_machine` |
| Can't start a task (`-> in_progress`) with empty acceptance criteria | `tasks.gates.require_acceptance_criteria_before_start` |
| Can't start a task whose `depends_on` aren't all `done` | `tasks.gates.require_dependencies_done` |
| Can't mark a task `done` without a recorded reviewer PASS | `tasks.gates.require_review_pass`, `behavior.review_required` |
| Can't start more than `wip_limit` tasks at once (counted across all branches/worktrees) | `tasks.wip_limit` |
| Can't write a task from a checkout that only has a stale copy of it (`task.py` refuses) | — |

Everything else (coding style, when to ask, definition of done) is in `.harness/rules/*.md`, which the agents read and you can edit freely.

## Configuration

`harness.yaml` in the project root; any key missing falls back to [harness.example.yaml](harness.example.yaml).
Hooks re-read it on every tool call, so edits apply immediately. `/harness:rules` shows the effective config.

Most useful knobs: `git.base_branch`, `git.commit.types`, `git.commit.require_task_ref`, `checks.test_command`,
`checks.format_on_edit`, `tasks.wip_limit`, `behavior.execution_mode` (`main` = work in your session,
`subagent` = executor in an isolated worktree while you wait, `background` = same while you keep working),
`behavior.review_required`, `models.*`, `versioning.*` (tag pattern, changelog, optional manifest file to sync),
`dependencies.*` (allowed/review/disallowed licenses, optional vuln scan command).

## Readable replies: the Harness output style

The plugin ships an output style, `harness:Harness`, made for the Claude Code terminal. In the terminal,
`##` headings and `**bold**` render bold, `` `code` `` is drawn in the accent color, and emoji keep their
color. Blockquotes render dim. The style uses those signals only for what you need to read:

```
## ✅ TASK-004 implemented — ready for review

**Done**
- `GET /health` returns build sha (`api/health.py`)
- 3 tests added · `pytest -q` → 48 passed

**Next**
- `/harness:complete-task TASK-004`

## ❓ Needs you
1. **Expose the sha publicly?** It reveals the deployed version.
   → Recommend **yes**: it's already in the footer.
```

Progress notes between tool calls stay one plain line, and anything that needs your decision is always in
the final **Needs you** section. `/harness:init` offers to turn the style on for the project
(`"outputStyle": "harness:Harness"` in `.claude/settings.json`). You can also pick it for yourself in
`/config` → Output style. It takes effect from the next session.

## Not an MCP server

This is a plugin (markdown + Python hooks); there is no daemon. Background work is a Claude Code background
agent in its own git worktree (see above). If you later want the task operations available to other
clients, wrap `scripts/task.py` in a small MCP server — the CLI is already the single source of truth.
