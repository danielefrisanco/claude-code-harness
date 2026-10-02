---
name: init
description: Set up the harness in the current project (harness.yaml, tasks/, .harness/rules, progress log, CLAUDE.md snippet).
disable-model-invocation: true
allowed-tools: Bash(git *) Bash(python3 *) Bash(mkdir *) Bash(cp *) Bash(cat *) Bash(ls *) Read Write Edit AskUserQuestion
---

Set up the harness in the project at the current working directory.

Current state:
```!
pwd; echo "--- git:"; git rev-parse --show-toplevel 2>&1 || true; echo "--- existing:"; ls -a harness.yaml tasks .harness CLAUDE.md 2>&1 || true
```

Steps (skip any that already exist; never overwrite user files without asking):
1. If not a git repository: ask the user whether to run `git init` (the harness needs git). Stop if they decline.
2. Copy `${CLAUDE_PLUGIN_ROOT}/harness.example.yaml` to `./harness.yaml`. Then ask the user, in one AskUserQuestion, for
   the few values that matter most: base branch name (detect current default branch and propose it), test command,
   lint command. Update `harness.yaml` accordingly; leave everything else at defaults.
3. Create `tasks/` with a `.gitkeep`, and `.harness/rules/` populated by copying `${CLAUDE_PLUGIN_ROOT}/rules/*.md`
   (these are the project's editable copies, including `dependencies.md` — the license/versioning policy).
   Create `.harness/progress.md` from `${CLAUDE_PLUGIN_ROOT}/templates/progress.md`, and empty
   `.harness/audits/` and `.harness/plans/` directories (each with a `.gitkeep`) for `/harness:audit` and `/harness:plan`.
4. Append `${CLAUDE_PLUGIN_ROOT}/templates/CLAUDE.snippet.md` to `./CLAUDE.md` (create it if missing) — show the user what will be added first.
5. Output style. The plugin ships one called `harness:Harness`. It lays out replies for the terminal: a status
   heading, short Done/Next, and anything the user must decide in a final "Needs you" section. Ask with
   one AskUserQuestion:
   - **For this project** (recommended): set `"outputStyle": "harness:Harness"` in `.claude/settings.json`.
     Read the file first and merge the key in; create the file if it's missing; keep every other key.
     Teammates get the style too, and each person can still override it in `/config`.
   - **Just me**: tell the user to pick it in `/config` → Output style. That choice is saved to their
     git-ignored `.claude/settings.local.json`, which the harness's secret guard won't let you edit.
   - **No**.
   The style applies from the next session (`/clear` or a restart).
6. Validate: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/task.py" config tasks` must print JSON.
7. Commit the setup on the current branch is allowed this once **only if** the user agrees: `chore(harness): initialise harness [TASK-000]`.
   (The commit hook requires a task ref; `TASK-000` is the conventional id for harness setup commits.)
   Tell the user why it matters. Executors in `/harness:run-task` and `--background` runs work in their own git
   worktree, and they only see `harness.yaml`, `.harness/rules/` and `tasks/` if those are committed.
8. Summarise in 5 lines: what was created, how to edit rules, and the workflow
   (`/harness:create-task` → `/harness:refine-task` → `/harness:start-task` → `/harness:commit` → `/harness:complete-task`;
   `/harness:switch-task` to move between tasks, `/harness:run-task <id> --background` to hand one off).
