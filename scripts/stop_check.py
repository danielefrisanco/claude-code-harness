#!/usr/bin/env python3
"""Stop: if a task is in progress and the tree is dirty, remind (not block) to commit/handoff."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from harness_lib import find_project_root, git, is_harness_project, read_hook_input

data = read_hook_input()
if data.get("stop_hook_active"):
    sys.exit(0)
root = find_project_root(data.get("cwd"))
if not is_harness_project(root):
    sys.exit(0)
active = subprocess.run([sys.executable, str(Path(__file__).parent / "task.py"), "active"],
                        capture_output=True, text=True, cwd=root).stdout.strip()
if active and git(root, "status", "--porcelain"):
    print(json.dumps({"systemMessage": f"[harness] {active} is in progress with uncommitted changes. "
                                       "Consider /harness:commit or /harness:handoff before leaving."}))
