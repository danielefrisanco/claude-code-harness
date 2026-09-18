"""Shared helpers for harness scripts: project discovery, config loading, path matching.

No dependencies beyond PyYAML. Every script in this folder imports this module.
"""
from __future__ import annotations

import fnmatch
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml

PLUGIN_ROOT = Path(os.environ.get("CLAUDE_PLUGIN_ROOT") or Path(__file__).resolve().parent.parent)
CONFIG_NAME = "harness.yaml"
STATUSES = ["todo", "in_progress", "review", "done", "blocked", "cancelled"]
PRIORITIES = ["low", "medium", "high", "critical"]


# ---------------------------------------------------------------- project ---
def find_project_root(start: str | Path | None = None) -> Path | None:
    """Walk up from `start` looking for harness.yaml; fall back to the git root."""
    cur = Path(start or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()).resolve()
    for p in [cur, *cur.parents]:
        if (p / CONFIG_NAME).is_file():
            return p
    try:
        out = subprocess.run(["git", "-C", str(cur), "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, check=True).stdout.strip()
        return Path(out) if out else None
    except Exception:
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
