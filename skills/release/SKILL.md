---
name: release
description: Compute the next semantic version from Conventional Commits since the last tag, update CHANGELOG.md (and an optional manifest file), and create a local annotated git tag. Never pushes.
argument-hint: [patch|minor|major to force the bump]
allowed-tools: Bash(python3 *) Bash(git *) Read Edit AskUserQuestion
---

Release: $ARGUMENTS

Tool: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/version.py"` (`VER`).

1. Preconditions: working tree clean (`git status --porcelain`), current branch is
   `git.base_branch` or the user explicitly wants to tag from elsewhere — ask if not on base.
2. `VER next $(test -n "$ARGUMENTS" && echo "--force $ARGUMENTS")` — this prints the current
   version, computed next version, bump reason, and the commit list behind it.
3. If `bump` is `none` and no `--force` was given: tell the user there's nothing release-worthy
   since the last tag (only chore/docs/etc.) and stop — don't tag.
4. Show the user: current → next version, the bump reason, and the commit list. Confirm before
   writing anything, unless they already said to proceed without asking.
5. `VER changelog --version <next> --write` to prepend the Keep a Changelog section. If CHANGELOG.md has
   `## [Unreleased]` notes, they become the release's section instead of one generated from commits.
6. If `versioning.manifest_file` is set (`TASK config versioning.manifest_file`):
   `VER sync-manifest --version <next>`.
7. Stage exactly the changelog (and manifest file, if any) and commit:
   `git commit -m "chore(release): v<next>" -m "Task: TASK-000"` — this must be on a non-protected
   branch; if blocked, report why and stop (do not use `--no-verify`).
8. `VER tag --version <next>` to create the annotated tag on the commit just made.
9. Reply with: new version, tag name, changelog excerpt, and remind that pushing the tag/branch is
   the user's step (`git push && git push --tags`) since `git.allow_push` is false by default.
