# Changelog

All notable changes to this project are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versions follow [SemVer](https://semver.org/).

## [Unreleased]

## [0.3.0] - 2026-12-13
### Added
- `spike` task type: a time-boxed study or prototype whose deliverable is findings and a recommendation in
  `docs/spikes/<id>-<slug>.md`, not shipped code. The reviewer judges the findings doc and does not require
  code or test changes. Commits on a spike task use `docs`, `chore` or `test`; `spike` is not a commit type.
- Communication rules: never assume (check in code, docs or by running it, else say it's unverified or ask),
  and split long commands given to the user over lines with trailing backslashes.
### Fixed
- `version.py` skips merge commits: a merged PR no longer shows up as a changelog entry or counts as a patch bump.
- `version.py changelog --write` releases a hand-written `## [Unreleased]` section as the new version (Keep a
  Changelog) instead of adding a generated section above it; an empty `[Unreleased]` heading stays on top.

## [0.2.0] - 2026-10-02
### Added
- add terminal output style and parallel/background task work (3c36d6cf)
- enforce task status gates with a hook, not just prose (70f92c98)
- add audit/plan/release workflow, semver versioning, and dependency license policy (caf0a58f)
