#!/usr/bin/env python3
"""SessionStart: inject a compact briefing (active task, last progress entry, rules pointer)."""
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
if active:
    lines.append(f"Active task: {active} (branch: {git(root, 'rev-parse', '--abbrev-ref', 'HEAD')}). "
                 "Run /harness:resume to pick it up.")
else:
    todo = run("list", "--status", "todo")
    n = max(0, len(todo.splitlines()) - 1) if not todo.startswith("no tasks") else 0
    lines.append(f"No active task. {n} task(s) in todo — /harness:list-tasks.")
prog = root / cfg_get(cfg, "behavior.progress_file", ".harness/progress.md")
if prog.is_file():
    tail = prog.read_text().strip().splitlines()[-8:]
    if tail:
        lines.append("Last progress entry:\n" + "\n".join(tail))
print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                         "additionalContext": "\n".join(lines)}}))
