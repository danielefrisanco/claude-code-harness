
## Harness

This project uses the **harness** plugin for task-driven development.

- Config: `harness.yaml` · rules: `.harness/rules/*.md` (read them before non-trivial work) · tasks: `tasks/`
- Workflow: `/harness:create-task` → `/harness:refine-task` → `/harness:start-task` → work → `/harness:commit` → `/harness:complete-task`
- Bigger or open-ended work: `/harness:audit [area]` → `/harness:plan <audit or goal>` → `/harness:plan-to-tasks <plan>`, then the usual task workflow.
- New dependency? `/harness:add-dependency <pkg>` checks its license against policy first — see `.harness/rules/dependencies.md`.
- Cutting a release: `/harness:release` computes the next semver version from commits, updates the changelog, and tags locally.
- Never read secrets or git-ignored files. Never push. Never commit on protected branches.
- When something is unclear, ask with AskUserQuestion instead of guessing.
- Before ending a session with work in progress, run `/harness:handoff`.
