---
name: commit
description: Commit current changes following the project's commit rules (Conventional Commits type/scope, subject length, task trailer) on the active task branch. Stages only relevant files.
argument-hint: [summary or type(scope): summary]
allowed-tools: Bash(git *) Bash(python3 *) Read AskUserQuestion
---

Commit with message hint: $ARGUMENTS

```!
git status --porcelain=v1 --branch 2>&1 | head -40; echo "--- active:"; python3 "${CLAUDE_PLUGIN_ROOT}/scripts/task.py" active 2>&1 || true; echo "--- format:"; python3 "${CLAUDE_PLUGIN_ROOT}/scripts/task.py" config git.commit 2>&1 || true
```

1. If on a protected branch or no active task: say so and stop (unless the user explicitly wants a task-less commit — then it still needs a task ref; `TASK-000` is the id for harness/setup chores).
2. Review `git diff` of the changes. Group: if the changes are clearly two unrelated things, propose two commits.
3. Stage explicitly by path (`git add <paths>`). Never stage files matching `secrets.deny_globs`. Ask before staging untracked files that look accidental (logs, build output, editor files).
4. Compose the message: `<type>(<scope>): <summary>` where type is from `git.commit.types` (prefer the task's `type`;
   a `spike` task is not a commit type, so use `docs`, `chore` or `test` for it),
   scope = the module/area touched, summary in imperative mood, ≤ `max_subject_length`. Body: bullets only if the *why* is not obvious.
   Trailer from `git.commit.trailer` (e.g. `Task: TASK-007`). Use `-m` flags; never open an editor, never `--no-verify`.
5. Run the commit. If the hook blocks it, fix the message/branch per the reason — do not bypass.
6. Reply with the short SHA and subject only.
