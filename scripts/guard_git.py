#!/usr/bin/env python3
"""PreToolUse guard for Bash: enforce git rules from harness.yaml.

- blocked_commands regexes (force push, --no-verify, reset --hard, ...)
- no push unless git.allow_push
- no commit on protected branches unless git.allow_commit_on_protected
- commit message format (conventional types, subject length, task reference)
- new branch names must follow git.branch_pattern
"""
from __future__ import annotations

import re
import shlex

from harness_lib import (active_task_id, allow, cfg_get, deny, find_project_root, git,
                         is_harness_project, load_config, read_hook_input)


def commit_message(tokens: list[str]) -> str | None:
    """All -m/--message values joined (git joins them as paragraphs); None if editor / -F."""
    parts = []
    for i, t in enumerate(tokens):
        if t in ("-m", "--message") and i + 1 < len(tokens):
            parts.append(tokens[i + 1])
        elif t.startswith("-m") and len(t) > 2 and not t.startswith("--"):
            parts.append(t[2:])
        elif t.startswith("--message="):
            parts.append(t.split("=", 1)[1])
    return "\n\n".join(parts) if parts else None


def check_commit(cfg, msg: str | None, active_id: str | None) -> str | None:
    if msg is None:
        return "commit without -m (editor / -F) is not allowed; pass the message with -m."
    subject = msg.strip().splitlines()[0] if msg.strip() else ""
    fmt = cfg_get(cfg, "git.commit.format", "conventional")
    max_len = int(cfg_get(cfg, "git.commit.max_subject_length", 72))
    if len(subject) > max_len:
        return f"commit subject is {len(subject)} chars; max is {max_len}."
    if fmt == "conventional":
        types = "|".join(map(re.escape, cfg_get(cfg, "git.commit.types", [])))
        if not re.match(rf"^({types})(\([^)]+\))?!?: \S", subject):
            return (f"commit subject must be Conventional Commits: '<type>(<scope>): <summary>' "
                    f"with type in [{types.replace('|', ', ')}]. Got: {subject!r}")
    if cfg_get(cfg, "git.commit.require_task_ref", True):
        prefix = cfg_get(cfg, "tasks.id_prefix", "TASK")
        if not re.search(rf"\b{re.escape(prefix)}-\d+\b", msg):
            hint = f' e.g. trailer "Task: {active_id}"' if active_id else ""
            return f"commit message must reference a task id ({prefix}-NNN){hint}. Use /harness:commit."
    return None


def main() -> None:
    data = read_hook_input()
    if data.get("tool_name") != "Bash":
        allow()
    cmd = (data.get("tool_input", {}) or {}).get("command", "") or ""
    root = find_project_root(data.get("cwd"))
    cfg = load_config(root)

    for pat in cfg_get(cfg, "git.blocked_commands", []):
        if re.search(pat, cmd):
            deny(f"command matches git.blocked_commands pattern /{pat}/. "
                 "If you really need this, ask the user to run it themselves.")

    if not re.search(r"\bgit\b", cmd):
        allow()
    # only enforce workflow rules inside a harness project
    if not is_harness_project(root):
        allow()

    try:
        tokens = shlex.split(cmd, posix=True)
    except ValueError:
        tokens = cmd.split()

    # split on shell separators and inspect every git invocation
    segments, cur = [], []
    for t in tokens:
        if t in ("&&", "||", ";", "|"):
            segments.append(cur); cur = []
        else:
            cur.append(t)
    segments.append(cur)

    branch = git(root, "rev-parse", "--abbrev-ref", "HEAD")
    protected = cfg_get(cfg, "git.protected_branches", [])
    active_id = active_task_id(root)

    for seg in segments:
        if not seg or seg[0] != "git":
            # allow `git -C dir ...`
            continue
        args = [a for a in seg[1:] if not a.startswith("-C")]
        if not args:
            continue
        sub = args[0]

        if sub == "push" and not cfg_get(cfg, "git.allow_push", False):
            deny("pushing is disabled (git.allow_push=false). Tell the user the branch is ready to push.")

        if sub == "commit":
            if branch in protected and not cfg_get(cfg, "git.allow_commit_on_protected", False):
                deny(f"committing on protected branch '{branch}' is not allowed. "
                     "Start a task (/harness:start-task) or create a branch first.")
            why = check_commit(cfg, commit_message(args), active_id)
            if why:
                deny(why)

        # new branch creation must follow the pattern
        new_branch = None
        if sub == "checkout" and "-b" in args:
            new_branch = args[args.index("-b") + 1] if args.index("-b") + 1 < len(args) else None
        elif sub == "switch" and ("-c" in args or "--create" in args):
            flag = "-c" if "-c" in args else "--create"
            new_branch = args[args.index(flag) + 1] if args.index(flag) + 1 < len(args) else None
        elif sub == "branch" and len(args) > 1 and not args[1].startswith("-"):
            new_branch = args[1]
        if new_branch:
            pat = cfg_get(cfg, "git.branch_pattern", "task/{num}-{slug}")
            rx = "^" + re.escape(pat).replace(r"\{id\}", r"[A-Z]+-\d+").replace(r"\{id_lower\}", r"[a-z]+-\d+") \
                                     .replace(r"\{num\}", r"\d+").replace(r"\{slug\}", r"[a-z0-9-]+") \
                                     .replace(r"\{type\}", r"[a-z]+") + "$"
            if not re.match(rx, new_branch):
                deny(f"branch '{new_branch}' does not follow git.branch_pattern '{pat}'. "
                     "Use /harness:start-task, or `task.py branch-name <id>`.")

        if sub in ("rebase", "merge") and branch in protected and not cfg_get(cfg, "git.allow_commit_on_protected", False):
            deny(f"'{sub}' while on protected branch '{branch}' is not allowed; ask the user to do it.")

    allow()


if __name__ == "__main__":
    main()
