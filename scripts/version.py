#!/usr/bin/env python3
"""Deterministic semver bookkeeping, source of truth = annotated git tags (SemVer 2.0.0).

Bump is derived from Conventional Commits since the last matching tag:
  breaking change (`type!:` or a `BREAKING CHANGE:` footer)  -> major
  `feat`                                                     -> minor
  anything else release-worthy (fix, perf, ...)              -> patch
  only chore/docs/style/test/ci/build/refactor with no       -> none (nothing to release)
  functional footer

Usage:
  version.py current                        last released version (0.0.0 if none)
  version.py next [--force patch|minor|major]
                                             compute the next version as JSON
                                             {"current","next","bump","commits":[...]}
                                             --force overrides the computed bump
  version.py changelog --version X.Y.Z [--write]
                                             render (and optionally prepend to CHANGELOG.md)
                                             a Keep-a-Changelog section for commits since the last tag
  version.py sync-manifest --version X.Y.Z  update versioning.manifest_file's version field, if configured
  version.py tag --version X.Y.Z [--message M]
                                             create an annotated tag (never pushes)

Never pushes and never deletes/moves tags; those are left to the user (git.allow_push).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

from harness_lib import cfg_get, find_project_root, git, load_config

BUMP_ORDER = {"none": 0, "patch": 1, "minor": 2, "major": 3}
CHANGELOG_SECTIONS = [
    ("feat", "Added"),
    ("fix", "Fixed"),
    ("perf", "Changed"),
    ("refactor", "Changed"),
    ("docs", "Documentation"),
    ("revert", "Reverted"),
    ("chore", None),  # not surfaced in changelog by default
    ("ci", None),
    ("build", None),
    ("style", None),
    ("test", None),
]
COMMIT_RE = re.compile(r"^(?P<type>[a-z]+)(\((?P<scope>[^)]+)\))?(?P<breaking>!)?:\s*(?P<summary>.+)$")


class Ctx:
    def __init__(self) -> None:
        self.root = find_project_root()
        if not self.root:
            sys.exit("harness: not inside a project (no harness.yaml / git root). Run /harness:init first.")
        self.cfg = load_config(self.root)
        self.tag_pattern = cfg_get(self.cfg, "versioning.tag_pattern", "v{version}")
        self.initial_version = cfg_get(self.cfg, "versioning.initial_version", "0.1.0")
        self.changelog_file = self.root / cfg_get(self.cfg, "versioning.changelog_file", "CHANGELOG.md")

    def tag_for(self, version: str) -> str:
        return self.tag_pattern.format(version=version)

    def tag_glob(self) -> str:
        return self.tag_pattern.format(version="*")


def parse_version(tag: str, pattern: str) -> tuple[int, int, int] | None:
    rx = "^" + re.escape(pattern).replace(r"\{version\}", r"(\d+)\.(\d+)\.(\d+)") + "$"
    m = re.match(rx, tag)
    return tuple(int(x) for x in m.groups()) if m else None  # type: ignore[return-value]


def last_tag(ctx: Ctx) -> tuple[str, tuple[int, int, int]] | None:
    tags = git(ctx.root, "tag", "--list", ctx.tag_glob()).splitlines()
    versions = [(t, v) for t in tags if (v := parse_version(t, ctx.tag_pattern))]
    if not versions:
        return None
    versions.sort(key=lambda tv: tv[1])
    return versions[-1]


def commits_since(ctx: Ctx, tag: str | None) -> list[dict]:
    rng = f"{tag}..HEAD" if tag else "HEAD"
    # merge commits only join history; the commits they bring in are listed on their own
    raw = git(ctx.root, "log", "--no-merges", rng, "--format=%H%x01%s%x01%b%x02")
    out = []
    for chunk in filter(None, raw.split("\x02")):
        parts = chunk.strip("\n").split("\x01", 2)
        if len(parts) != 3:
            continue
        sha, subject, body = parts
        m = COMMIT_RE.match(subject.strip())
        breaking = bool(m and m.group("breaking")) or "BREAKING CHANGE:" in body or "BREAKING-CHANGE:" in body
        out.append({
            "sha": sha[:8],
            "subject": subject.strip(),
            "type": m.group("type") if m else None,
            "scope": m.group("scope") if m else None,
            "summary": m.group("summary") if m else subject.strip(),
            "breaking": breaking,
        })
    return out


def compute_bump(commits: list[dict]) -> str:
    bump = "none"
    for c in commits:
        if c["breaking"]:
            bump = "major"
            break
        if c["type"] == "feat":
            bump = "minor" if BUMP_ORDER["minor"] > BUMP_ORDER[bump] else bump
        elif c["type"] in ("fix", "perf", "revert") or c["type"] is None:
            bump = "patch" if BUMP_ORDER["patch"] > BUMP_ORDER[bump] else bump
    return bump


def bump_version(v: tuple[int, int, int], bump: str) -> tuple[int, int, int]:
    major, minor, patch = v
    if bump == "major":
        return (major + 1, 0, 0)
    if bump == "minor":
        return (major, minor + 1, 0)
    if bump == "patch":
        return (major, minor, patch + 1)
    return v


def fmt(v: tuple[int, int, int]) -> str:
    return f"{v[0]}.{v[1]}.{v[2]}"


# ------------------------------------------------------------- commands ---
def cmd_current(ctx: Ctx, a) -> None:
    lt = last_tag(ctx)
    print(fmt(lt[1]) if lt else ctx.initial_version.lstrip("v"))


def cmd_next(ctx: Ctx, a) -> None:
    lt = last_tag(ctx)
    cur = lt[1] if lt else tuple(int(x) for x in ctx.initial_version.lstrip("v").split("."))
    if lt:
        # already-released baseline: bump forward
        commits = commits_since(ctx, lt[0])
        bump = a.force or compute_bump(commits)
        nxt = bump_version(cur, bump) if bump != "none" else cur
    else:
        # first release: everything since the beginning of history counts as the initial cut
        commits = commits_since(ctx, None)
        bump = a.force or "minor"
        nxt = cur
    print(json.dumps({
        "current": fmt(cur) if lt else "none",
        "next": fmt(nxt),
        "bump": bump,
        "commit_count": len(commits),
        "commits": commits,
    }, indent=2))


def render_changelog_section(version: str, commits: list[dict]) -> str:
    date = dt.date.today().isoformat()
    grouped: dict[str, list[str]] = {}
    breaking = [c for c in commits if c["breaking"]]
    for c in commits:
        label = dict(CHANGELOG_SECTIONS).get(c["type"], "Changed")
        if label is None:
            continue
        scope = f"**{c['scope']}:** " if c["scope"] else ""
        grouped.setdefault(label, []).append(f"- {scope}{c['summary']} ({c['sha']})")
    lines = [f"## [{version}] - {date}"]
    if breaking:
        lines.append("### ⚠ BREAKING CHANGES")
        for c in breaking:
            lines.append(f"- {c['summary']} ({c['sha']})")
    order = ["Added", "Changed", "Fixed", "Documentation", "Reverted"]
    for label in order:
        if grouped.get(label):
            lines.append(f"### {label}")
            lines.extend(grouped[label])
    if len(lines) == 1:
        lines.append("_No user-facing changes._")
    return "\n".join(lines) + "\n"


UNRELEASED_RE = re.compile(r"^## \[Unreleased\][^\n]*\n(?P<body>.*?)(?=^## |\Z)", re.M | re.S)


def release_unreleased(text: str, version: str) -> str | None:
    """Keep a Changelog: a non-empty `## [Unreleased]` section becomes the release's section, under a
    fresh empty `## [Unreleased]` heading. Returns None when there are no Unreleased notes."""
    m = UNRELEASED_RE.search(text)
    if not m or not m.group("body").strip():
        return None
    section = f"## [Unreleased]\n\n## [{version}] - {dt.date.today().isoformat()}\n{m.group('body').strip()}\n\n"
    return text[:m.start()] + section + text[m.end():]


def cmd_changelog(ctx: Ctx, a) -> None:
    lt = last_tag(ctx)
    commits = commits_since(ctx, lt[0] if lt else None)
    section = render_changelog_section(a.version, commits)
    existing = ctx.changelog_file.read_text() if ctx.changelog_file.is_file() else ""
    released = release_unreleased(existing, a.version)
    if not a.write:
        if released is not None:
            body = UNRELEASED_RE.search(existing).group("body").strip()
            section = f"## [{a.version}] - {dt.date.today().isoformat()}\n{body}\n" \
                      f"(from the [Unreleased] notes in {ctx.changelog_file.name})\n"
        print(section)
        return
    if released is not None:
        ctx.changelog_file.write_text(released)
        print(f"wrote {ctx.changelog_file.relative_to(ctx.root)} (released the [Unreleased] notes)")
        return
    header = "# Changelog\n\nAll notable changes to this project are documented here.\n" \
             "Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), " \
             "versions follow [SemVer](https://semver.org/).\n\n"
    if ctx.changelog_file.is_file():
        existing = ctx.changelog_file.read_text()
        if existing.startswith("# Changelog"):
            # insert after the intro block (and an empty [Unreleased] heading), before the first
            # release entry, or at the end
            m = re.search(r"\n## (?!\[Unreleased\])", existing)
            idx = m.start() if m else -1
            existing = existing if idx == -1 else existing[:idx] + "\n" + section + "\n" + existing[idx + 1:]
            if idx == -1:
                existing = existing.rstrip() + "\n\n" + section
            new_content = existing
        else:
            new_content = header + section + "\n" + existing
    else:
        new_content = header + section
    ctx.changelog_file.write_text(new_content)
    print(f"wrote {ctx.changelog_file.relative_to(ctx.root)}")


def cmd_sync_manifest(ctx: Ctx, a) -> None:
    manifest = cfg_get(ctx.cfg, "versioning.manifest_file", "")
    if not manifest:
        print("no versioning.manifest_file configured; nothing to sync")
        return
    path = ctx.root / manifest
    if not path.is_file():
        sys.exit(f"harness: versioning.manifest_file {manifest!r} not found")
    text = path.read_text()
    if manifest.endswith(".json"):
        new_text, n = re.subn(r'("version"\s*:\s*")[^"]*(")', rf"\g<1>{a.version}\g<2>", text, count=1)
    elif manifest.endswith((".toml", ".cfg", ".ini")):
        new_text, n = re.subn(r'(?m)^(version\s*=\s*")[^"]*(")', rf"\g<1>{a.version}\g<2>", text, count=1)
    else:
        new_text, n = a.version + "\n", 1  # plain VERSION file
    if not n:
        sys.exit(f"harness: could not find a version field to update in {manifest}")
    path.write_text(new_text)
    print(f"synced {manifest} -> {a.version}")


def cmd_tag(ctx: Ctx, a) -> None:
    tag = ctx.tag_for(a.version)
    existing = git(ctx.root, "tag", "--list", tag)
    if existing:
        sys.exit(f"harness: tag {tag} already exists")
    msg = a.message or f"Release {a.version}"
    r = __import__("subprocess").run(["git", "-C", str(ctx.root), "tag", "-a", tag, "-m", msg],
                                     capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"harness: git tag failed: {r.stderr.strip()}")
    print(f"created tag {tag} (local only; not pushed)")


def main() -> None:
    ap = argparse.ArgumentParser(prog="version.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("current").set_defaults(fn=cmd_current)

    nx = sub.add_parser("next")
    nx.add_argument("--force", choices=["patch", "minor", "major"])
    nx.set_defaults(fn=cmd_next)

    ch = sub.add_parser("changelog")
    ch.add_argument("--version", required=True)
    ch.add_argument("--write", action="store_true")
    ch.set_defaults(fn=cmd_changelog)

    sm = sub.add_parser("sync-manifest")
    sm.add_argument("--version", required=True)
    sm.set_defaults(fn=cmd_sync_manifest)

    tg = sub.add_parser("tag")
    tg.add_argument("--version", required=True)
    tg.add_argument("--message")
    tg.set_defaults(fn=cmd_tag)

    a = ap.parse_args()
    a.fn(Ctx(), a)


if __name__ == "__main__":
    main()
