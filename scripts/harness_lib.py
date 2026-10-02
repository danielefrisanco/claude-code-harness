"""Shared helpers for harness scripts: project discovery, config loading, path matching.

No dependencies beyond PyYAML. Every script in this folder imports this module.
"""
from __future__ import annotations

import fnmatch
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

import yaml

PLUGIN_ROOT = Path(os.environ.get("CLAUDE_PLUGIN_ROOT") or Path(__file__).resolve().parent.parent)
CONFIG_NAME = "harness.yaml"
STATUSES = ["todo", "in_progress", "review", "done", "blocked", "cancelled"]
PRIORITIES = ["low", "medium", "high", "critical"]


# ---------------------------------------------------------------- project ---
def git_toplevel(path: str | Path) -> Path | None:
    """Root of the checkout (main tree or linked worktree) containing `path`, or None."""
    try:
        out = subprocess.run(["git", "-C", str(path), "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, check=True).stdout.strip()
        return Path(out) if out else None
    except Exception:
        return None


def find_project_root(start: str | Path | None = None) -> Path | None:
    """Walk up from `start` looking for harness.yaml, never past the enclosing checkout's root.

    The boundary matters for git worktrees nested inside the project (e.g. the
    `.claude/worktrees/<name>` checkouts that background agents run in): each one is its own
    project root, so its branch, task files and .gitignore are the ones that apply — not the
    main checkout's. Falls back to the checkout root when there is no harness.yaml.
    """
    cur = Path(start or os.getcwd()).resolve()
    if not cur.exists() and os.environ.get("CLAUDE_PROJECT_DIR"):
        cur = Path(os.environ["CLAUDE_PROJECT_DIR"]).resolve()
    top = git_toplevel(cur)
    for p in [cur, *cur.parents]:
        if (p / CONFIG_NAME).is_file():
            return p
        if top and p == top:
            break
    return top


def nested_checkout_root(root: Path | None, abs_path: Path) -> Path | None:
    """If `abs_path` is inside a git checkout nested in `root` (a linked worktree such as
    `.claude/worktrees/x`, or a submodule), return that checkout's root; else None."""
    if not root:
        return None
    try:
        abs_path.relative_to(root)
    except ValueError:
        return None
    for p in [abs_path, *abs_path.parents]:
        if p == root:
            return None
        if (p / ".git").exists():
            return p
    return None


def is_harness_project(root: Path | None) -> bool:
    return bool(root) and (root / CONFIG_NAME).is_file()


# ----------------------------------------------------------------- config ---
def _deep_merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(root: Path | None = None) -> dict:
    """Defaults from the plugin's harness.example.yaml, overridden by the project's harness.yaml."""
    with open(PLUGIN_ROOT / "harness.example.yaml") as f:
        cfg = yaml.safe_load(f) or {}
    if root and (root / CONFIG_NAME).is_file():
        with open(root / CONFIG_NAME) as f:
            cfg = _deep_merge(cfg, yaml.safe_load(f) or {})
    return cfg


def cfg_get(cfg: dict, dotted: str, default=None):
    cur = cfg
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    return cur


# ------------------------------------------------------------------ paths ---
def glob_match(rel_path: str, pattern: str) -> bool:
    """fnmatch with `**` semantics: a pattern without `/` matches the basename anywhere."""
    rel_path = rel_path.replace(os.sep, "/")
    while rel_path.startswith("./"):
        rel_path = rel_path[2:]
    name = rel_path.rsplit("/", 1)[-1]
    if "/" not in pattern:
        return fnmatch.fnmatch(name, pattern)
    # translate ** to regex
    regex = re.escape(pattern).replace(r"\*\*/", "(?:.*/)?").replace(r"\*\*", ".*").replace(r"\*", "[^/]*").replace(r"\?", "[^/]")
    return re.fullmatch(regex, rel_path) is not None or re.fullmatch(regex, "/" + rel_path) is not None


def matches_any(rel_path: str, patterns: list[str]) -> str | None:
    for p in patterns or []:
        if glob_match(rel_path, p):
            return p
    return None


def rel_to(root: Path | None, path: str) -> str:
    p = Path(path).expanduser()
    if not p.is_absolute():
        p = Path(os.getcwd()) / p
    try:
        return str(p.resolve().relative_to(root.resolve())) if root else str(p)
    except ValueError:
        return str(p.resolve())


def git_ignored(root: Path | None, path: str) -> bool:
    if not root:
        return False
    try:
        r = subprocess.run(["git", "-C", str(root), "check-ignore", "-q", "--", path],
                           capture_output=True, text=True)
        return r.returncode == 0
    except Exception:
        return False


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True).stdout.strip()


def git_ok(root: Path, *args: str) -> bool:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True).returncode == 0


def active_task_id(root: Path | None) -> str | None:
    """Id of the task currently in_progress, via task.py (None if none / not a project)."""
    if not root:
        return None
    try:
        r = subprocess.run([sys.executable, str(Path(__file__).parent / "task.py"), "active"],
                           capture_output=True, text=True, cwd=root)
        return r.stdout.strip() or None
    except Exception:
        return None


# ------------------------------------------------------------------ shell ---
_SEPARATORS = ("&&", "||", ";", "|", "&")
_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
# git's global options that take a separate value (`git -C dir`, `git -c k=v`, ...)
_GIT_OPTS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env"}


def command_segments(cmd: str, cwd: str | Path | None) -> list[tuple[Path, list[str]]]:
    """Split a shell command on `&& || ; | &` into argv lists, each paired with the directory
    it runs in — following `cd <dir>` segments, so `cd ../wt && git commit` is attributed to
    `../wt`. Leading `VAR=value` assignments and subshell parentheses are stripped."""
    try:
        tokens = shlex.split(cmd, posix=True)
    except ValueError:
        tokens = cmd.split()
    here = Path(cwd or os.getcwd())
    segments: list[tuple[Path, list[str]]] = []
    cur: list[str] = []

    def flush() -> None:
        nonlocal here
        argv = [t.strip("()") for t in cur if t.strip("()")]
        while argv and _ASSIGNMENT.match(argv[0]):
            argv = argv[1:]
        if not argv:
            return
        if argv[0] in ("cd", "pushd"):
            target = argv[1] if len(argv) > 1 and argv[1] != "-" else None
            if target or len(argv) == 1:
                here = (here / os.path.expanduser(target or "~")).resolve()
            return
        segments.append((here, argv))

    for t in tokens:
        if t in _SEPARATORS:
            flush()
            cur = []
        else:
            cur.append(t)
    flush()
    return segments


def git_invocations(cmd: str, cwd: str | Path | None) -> list[tuple[Path, list[str]]]:
    """Every `git ...` call in a shell command as (directory it acts on, args after the global
    options). Honors `cd`, `git -C <dir>` and skips `-c k=v`/`--git-dir=...` style options."""
    out = []
    for here, argv in command_segments(cmd, cwd):
        if argv[0] != "git":
            continue
        target, args, i = here, argv[1:], 0
        while i < len(args) and args[i].startswith("-"):
            if args[i] == "-C" and i + 1 < len(args):
                target = (target / os.path.expanduser(args[i + 1])).resolve()
                i += 2
            elif args[i] in _GIT_OPTS_WITH_VALUE and i + 1 < len(args):
                i += 2
            else:
                i += 1
        out.append((target, args[i:]))
    return out


# ------------------------------------------------------------------ hooks ---
def read_hook_input() -> dict:
    try:
        return json.load(sys.stdin)
    except Exception:
        return {}


def deny(reason: str, event: str = "PreToolUse") -> None:
    """Block a tool call with a clear reason. Exit 2 = always blocks; stderr is shown to Claude."""
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": event,
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }))
    print(f"[harness] BLOCKED: {reason}", file=sys.stderr)
    sys.exit(2)


def allow() -> None:
    sys.exit(0)
