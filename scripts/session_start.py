#!/usr/bin/env python3
"""SessionStart: inject a compact briefing (active task here, tasks in flight on other branches or
worktrees, last progress entry, rules pointer)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from harness_lib import cfg_get, find_project_root, git, is_harness_project, load_config, read_hook_input

data = read_hook_input()
root = find_project_root(data.get("cwd"))
if not is_harness_project(root):
    sys.exit(0)
cfg = load_config(root)
task_py = Path(__file__).parent / "task.py"


def run(*args: str) -> str:
    return subprocess.run([sys.executable, str(task_py), *args], capture_output=True, text=True, cwd=root).stdout.strip()


lines = ["[harness] This project uses the harness plugin. Rules: "
         f"{cfg_get(cfg, 'behavior.rules_dir')}/*.md — config: harness.yaml. "
         "Use /harness:* skills for the task workflow. Never read secrets; ask when unclear."]
active = run("active")
try:
    board = json.loads(run("board", "--json") or "[]")
except json.JSONDecodeError:
    board = []
if active:
    lines.append(f"Active task in this checkout: {active} (branch: {git(root, 'rev-parse', '--abbrev-ref', 'HEAD')}). "
                 "Run /harness:resume to pick it up.")
elsewhere = [r for r in board if r.get("status") in ("in_progress", "review") and r.get("id") != active]
if elsewhere:
    def where(r: dict) -> str:
        if r.get("checkout"):
            dirty = ", uncommitted changes" if r.get("dirty") else ""
            return f"worktree {r['checkout']}{dirty}"
        return f"branch {r.get('branch')}"
    lines.append("In flight elsewhere (each lives on its own branch; /harness:switch-task <id> to go there): "
                 + "; ".join(f"{r['id']} {r['status']} — {where(r)}" for r in elsewhere[:6]))
if not active:
    n = sum(r.get("status") == "todo" for r in board)
    lines.append(f"No active task in this checkout. {n} task(s) in todo — /harness:list-tasks.")
prog = root / cfg_get(cfg, "behavior.progress_file", ".harness/progress.md")
if prog.is_file():
    tail = prog.read_text().strip().splitlines()[-8:]
    if tail:
        lines.append("Last progress entry:\n" + "\n".join(tail))
print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                         "additionalContext": "\n".join(lines)}}))
