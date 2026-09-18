---
name: add-dependency
description: Check a candidate library's license (and basic maintenance signal) against the project's dependency policy before adding it. Use before installing anything new.
argument-hint: "<package name> [ecosystem pypi|npm|cargo] [version]"
allowed-tools: Bash(python3 *) Bash(git log *) Read AskUserQuestion
---

Check dependency: $ARGUMENTS

Tool: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/license_check.py"` (`LIC`).

1. Parse the package name; infer the ecosystem from the project (a `package.json` → npm, a
   `pyproject.toml`/`requirements*.txt` → pypi, a `Cargo.toml` → cargo) unless given explicitly.
2. `LIC check <package> --eco <ecosystem> [--version <v>]`.
3. Act on the verdict:
   - `allowed`: tell the user the license and that it's pre-approved; proceed to add it the normal
     way for the ecosystem (respecting "no new dependency without asking" in `coding.md` — this
     check is necessary but not sufficient, still confirm the addition itself with the user).
   - `review_required`: explain the specific license's obligations in plain terms (see
     `.harness/rules/dependencies.md`) and ask the user with AskUserQuestion whether to proceed,
     pick an alternative, or vendor just what's needed instead.
   - `disallowed`: tell the user it's on the disallowed list and why that list exists; do not add it
     unless they explicitly override, in which case note in the commit body that this was an
     explicit exception to policy.
   - `unknown`: the registry lookup failed or returned nothing resolvable — say so plainly (don't
     guess a license) and ask the user how to proceed, or try again with an explicit `--version`.
4. Reply with the verdict, the resolved license, and the next step. Keep it short.
