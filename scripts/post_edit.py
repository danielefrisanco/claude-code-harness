#!/usr/bin/env python3
"""PostToolUse (Edit|Write): run checks.format_on_edit on the touched file, if configured."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from harness_lib import cfg_get, find_project_root, is_harness_project, load_config, read_hook_input


def main() -> None:
    data = read_hook_input()
    path = (data.get("tool_input", {}) or {}).get("file_path")
    root = find_project_root(data.get("cwd"))
    if not path or not is_harness_project(root):
        return
    cfg = load_config(root)
    cmd = cfg_get(cfg, "checks.format_on_edit", "")
    exts = cfg_get(cfg, "checks.format_extensions", []) or []
    if not cmd or (exts and Path(path).suffix not in exts):
        return
    r = subprocess.run(cmd.replace("{file}", f'"{path}"'), shell=True, cwd=root,
                       capture_output=True, text=True)
    if r.returncode != 0:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": f"[harness] formatter failed on {path}:\n{(r.stderr or r.stdout)[-800:]}"}}))


if __name__ == "__main__":
    main()
