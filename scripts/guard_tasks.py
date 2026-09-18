#!/usr/bin/env python3
"""PreToolUse guard for Bash: enforce task status-transition gates from harness.yaml.

Triggers when a Bash command invokes `task.py set <id> status=<value>` (however it's chained
with other commands) and blocks the change unless the gates below are satisfied. This is a hard
guardrail, not a rule the agent is trusted to remember — the same reasoning as `guard_git.py`.

Gates (all configurable under `tasks.gates` in harness.yaml):
  - enforce_state_machine:      only transitions listed in `allowed_transitions` are permitted
                                 (default: must pass through `review` before `done`).
  - require_acceptance_criteria_before_start: `todo|blocked -> in_progress` needs a non-empty
                                 acceptance_criteria list.
  - require_dependencies_done:  `-> in_progress` needs every id in `depends_on` to be `status: done`.
  - require_review_pass:        `-> done` needs the task to be coming from `review` with a note
                                 matching "REVIEW: PASS" (written by /harness:complete-task after
                                 the reviewer agent's verdict), when `behavior.review_required` is true.

Best-effort: if the task file can't be found or parsed, the hook does not block — `task.py` itself
will report a clearer error (e.g. "task not found").
"""
from __future__ import annotations

import re
import shlex
from pathlib import Path

import yaml

from harness_lib import allow, cfg_get, deny, find_project_root, is_harness_project, load_config, read_hook_input

DEFAULT_TRANSITIONS = {
    # in_progress -> done is state-machine-legal (needed when behavior.review_required is false);
    # when review *is* required, the require_review_pass gate below still forces going through
    # `review` first, regardless of what's allowed here.
    "todo": ["in_progress", "blocked", "cancelled"],
    "in_progress": ["review", "done", "blocked", "cancelled", "todo"],
    "review": ["done", "in_progress", "blocked", "cancelled"],
    "blocked": ["todo", "in_progress", "cancelled"],
    "done": [],
    "cancelled": [],
}


def find_task_file(root: Path, cfg: dict, task_id: str) -> Path | None:
    tdir = root / cfg_get(cfg, "tasks.dir", "tasks")
    prefix = cfg_get(cfg, "tasks.id_prefix", "TASK")
    width = int(cfg_get(cfg, "tasks.id_width", 3))
    raw = task_id.strip().upper()
    if raw.isdigit():
        norm = f"{prefix}-{int(raw):0{width}d}"
    elif not raw.startswith(prefix + "-"):
        norm = f"{prefix}-{raw}"
    else:
        norm = raw
    if not tdir.is_dir():
        return None
    for p in sorted(tdir.glob(f"{norm}-*.yaml")):
        return p
    p = tdir / f"{norm}.yaml"
    return p if p.is_file() else None


def load_task(p: Path) -> dict | None:
    try:
        with open(p) as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return None


def extract_set_calls(cmd: str) -> list[tuple[str, dict]]:
    """Find every `... task.py set <id> key=value ...` invocation in a (possibly chained) command."""
    try:
        tokens = shlex.split(cmd, posix=True)
    except ValueError:
        return []
    segments, cur = [], []
    for t in tokens:
        if t in ("&&", "||", ";", "|"):
            segments.append(cur); cur = []
        else:
            cur.append(t)
    segments.append(cur)

    calls = []
    for seg in segments:
        if not any(t.endswith("task.py") for t in seg) or "set" not in seg:
            continue
        i = seg.index("set")
        rest = seg[i + 1:]
        if not rest:
            continue
        task_id = rest[0]
        pairs = {k: v for kv in rest[1:] if "=" in kv for k, v in [kv.split("=", 1)]}
        if pairs:
            calls.append((task_id, pairs))
    return calls


def main() -> None:
    data = read_hook_input()
    if data.get("tool_name") != "Bash":
        allow()
    cmd = (data.get("tool_input", {}) or {}).get("command", "") or ""
    if "task.py" not in cmd or "set" not in cmd:
        allow()
    root = find_project_root(data.get("cwd"))
    if not is_harness_project(root):
        allow()
    cfg = load_config(root)

    for task_id, pairs in extract_set_calls(cmd):
        new_status = pairs.get("status")
        if not new_status:
            continue
        p = find_task_file(root, cfg, task_id)
        if not p:
            continue
        task = load_task(p)
        if task is None:
            continue
        cur_status = task.get("status", "todo")
        if cur_status == new_status:
            continue
        tid = task.get("id", task_id)

        transitions = cfg_get(cfg, "tasks.gates.allowed_transitions", DEFAULT_TRANSITIONS)
        allowed_next = transitions.get(cur_status, [])
        if cfg_get(cfg, "tasks.gates.enforce_state_machine", True) and new_status not in allowed_next:
            deny(f"{tid}: '{cur_status}' -> '{new_status}' is not an allowed transition "
                 f"(allowed from '{cur_status}': {allowed_next or 'none, terminal'}). "
                 "Edit tasks.gates.allowed_transitions in harness.yaml if this is wrong.")

        if new_status == "in_progress":
            if cfg_get(cfg, "tasks.gates.require_acceptance_criteria_before_start", True) \
                    and not task.get("acceptance_criteria"):
                deny(f"{tid}: cannot start — no acceptance_criteria. "
                     "Run /harness:refine-task first, or add criteria with `task.py criteria <id> --add ...`.")
            if cfg_get(cfg, "tasks.gates.require_dependencies_done", True):
                unmet = []
                for dep in task.get("depends_on") or []:
                    dp = find_task_file(root, cfg, dep)
                    dt = load_task(dp) if dp else None
                    if not dt or dt.get("status") != "done":
                        unmet.append(dep)
                if unmet:
                    deny(f"{tid}: cannot start — depends_on not done yet: {unmet}. "
                         "Finish those tasks first, or remove the dependency if it's stale.")

        if new_status == "done" and cfg_get(cfg, "tasks.gates.require_review_pass", True) \
                and cfg_get(cfg, "behavior.review_required", True):
            notes = task.get("notes") or []
            passed = any(isinstance(n, dict) and re.search(r"review\s*:?\s*pass", n.get("text", ""), re.I)
                        for n in notes)
            if cur_status != "review" or not passed:
                deny(f"{tid}: cannot mark done — needs a passed review first. "
                     "Use /harness:complete-task, which runs the reviewer agent and records the verdict. "
                     "If you're intentionally skipping review for this project, set behavior.review_required: false.")

    allow()


if __name__ == "__main__":
    main()
