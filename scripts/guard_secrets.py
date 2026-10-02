#!/usr/bin/env python3
"""PreToolUse guard: block reading/editing/grepping secret files and env dumps.

Applies to Read, Edit, Write, MultiEdit, Glob, Grep, NotebookEdit and Bash.
Configured by `secrets:` in harness.yaml. Runs even when the project has no
harness.yaml (plugin defaults apply) so secrets are protected everywhere.
"""
from __future__ import annotations

import os
import re
import shlex
from pathlib import Path

from harness_lib import (allow, cfg_get, deny, find_project_root, git_ignored, load_config,
                         matches_any, nested_checkout_root, read_hook_input, rel_to)

FILE_TOOLS = {"Read", "Edit", "Write", "MultiEdit", "NotebookEdit", "Glob", "Grep"}
READERS = {"cat", "less", "more", "head", "tail", "bat", "grep", "rg", "ag", "sed", "awk", "cut",
           "sort", "uniq", "wc", "strings", "xxd", "hexdump", "od", "base64", "source", ".",
           "cp", "scp", "rsync", "tee", "vim", "vi", "nano", "code", "python", "python3", "node",
           "jq", "yq", "openssl", "curl", "wget", "tar", "zip", "gzip", "diff"}
ENV_DUMP = re.compile(r"(^|[;&|]\s*)(env|printenv|set|export|declare\s+-x|typeset\s+-x)\s*($|[;&|>])")
ENV_ECHO = re.compile(r"\becho\b[^;&|]*\$\{?[A-Z0-9_]*(KEY|TOKEN|SECRET|PASS|PASSWORD|PWD|CREDENTIAL|AUTH)[A-Z0-9_]*\}?", re.I)


def path_blocked(root, cfg, path: str, cwd: str | None = None) -> str | None:
    p = Path(path).expanduser()
    if not p.is_absolute():
        p = Path(cwd or os.getcwd()) / p
    # a file inside a worktree nested in the project (e.g. .claude/worktrees/<agent>) is judged
    # against that checkout's own .gitignore, not the main checkout's
    root = nested_checkout_root(root.resolve() if root else None, p.resolve()) or root
    rel = rel_to(root, str(p))
    if matches_any(rel, cfg_get(cfg, "secrets.allow_globs", [])):
        return None
    hit = matches_any(rel, cfg_get(cfg, "secrets.deny_globs", []))
    if hit:
        return f"'{rel}' matches secrets.deny_globs pattern '{hit}'"
    if cfg_get(cfg, "secrets.respect_gitignore", True) and root \
            and not matches_any(rel, cfg_get(cfg, "secrets.gitignore_exceptions", [])) \
            and git_ignored(root, rel):
        return f"'{rel}' is git-ignored (secrets.respect_gitignore=true)"
    return None


def main() -> None:
    data = read_hook_input()
    tool = data.get("tool_name", "")
    inp = data.get("tool_input", {}) or {}
    root = find_project_root(data.get("cwd"))
    cfg = load_config(root)

    if tool in FILE_TOOLS:
        candidates = [inp.get(k) for k in ("file_path", "path", "notebook_path") if inp.get(k)]
        if tool == "Glob" and inp.get("pattern"):
            candidates.append(inp["pattern"])
        for c in candidates:
            why = path_blocked(root, cfg, c, data.get("cwd"))
            if why:
                deny(f"{why}. Secrets are off-limits; use placeholder values instead. "
                     f"Edit secrets.allow_globs in harness.yaml if this is a false positive.")
        allow()

    if tool == "Bash":
        cmd = inp.get("command", "") or ""
        if cfg_get(cfg, "secrets.block_env_dump", True):
            if ENV_DUMP.search(cmd):
                deny("dumping the environment (env/printenv/set/export) may expose secrets. "
                     "Query a single non-secret variable instead, e.g. `echo \"$HOME\"`.")
            if ENV_ECHO.search(cmd):
                deny("echoing a variable that looks like a secret is not allowed.")
        try:
            tokens = shlex.split(cmd, posix=True)
        except ValueError:
            tokens = cmd.split()
        # any path-like token that hits a deny glob is blocked, regardless of command
        for tok in tokens:
            t = tok.lstrip("<>@=")
            if not t or t.startswith("-") or len(t) > 300:
                continue
            if "/" in t or "." in t:
                why = path_blocked(root, cfg, t, data.get("cwd"))
                if why:
                    deny(f"{why} (in command: {cmd[:120]!r})")
        allow()

    allow()


if __name__ == "__main__":
    main()
