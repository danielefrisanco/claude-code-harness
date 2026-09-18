#!/usr/bin/env python3
"""Deterministic task bookkeeping so the agent doesn't spend tokens on it.

Usage:
  task.py new  (--from FILE | --data JSON_OR_YAML | --title T [--type feat] [--priority medium]
                [--context TEXT] [--criteria C]... [--depends-on ID]...)
  task.py get ID                      print the task (YAML)
  task.py list [--status S] [--json]  table of tasks
  task.py set ID key=value ...        update fields (status, priority, type, title, branch)
  task.py note ID "text"              append a timestamped note
  task.py criteria ID --add "text"    append an acceptance criterion
  task.py branch-name ID              compute branch name from git.branch_pattern
  task.py active                      print the in_progress task id (if any)
  task.py validate [ID]               validate one/all task files against the schema
  task.py next-id
  task.py config [dotted.key]         print effective config as JSON
  task.py root                        print project root
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

import yaml

from harness_lib import PRIORITIES, STATUSES, cfg_get, find_project_root, load_config

TASK_TYPES = ["feat", "fix", "chore", "docs", "refactor", "test", "perf"]
REQUIRED = ["id", "title", "status"]
FIELD_ORDER = ["id", "title", "type", "status", "priority", "created", "updated", "branch",
               "depends_on", "context", "acceptance_criteria", "plan", "notes"]


def today() -> str:
    return dt.date.today().isoformat()


def now() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M")


class Store:
    def __init__(self) -> None:
        self.root = find_project_root()
        if not self.root:
            sys.exit("harness: not inside a project (no harness.yaml / git root). Run /harness:init first.")
        self.cfg = load_config(self.root)
        self.dir = self.root / cfg_get(self.cfg, "tasks.dir", "tasks")
        self.prefix = cfg_get(self.cfg, "tasks.id_prefix", "TASK")
        self.width = int(cfg_get(self.cfg, "tasks.id_width", 3))

    # -- io --
    def files(self) -> list[Path]:
        return sorted(self.dir.glob(f"{self.prefix}-*.yaml")) if self.dir.is_dir() else []

    def path_for(self, task_id: str) -> Path | None:
        task_id = self.norm_id(task_id)
        for p in self.files():
            if p.name.startswith(task_id + "-") or p.stem == task_id:
                return p
        return None

    def norm_id(self, raw: str) -> str:
        raw = raw.strip().upper()
        if raw.isdigit():
            return f"{self.prefix}-{int(raw):0{self.width}d}"
        if not raw.startswith(self.prefix + "-"):
            raw = f"{self.prefix}-{raw}"
        return raw

    def load(self, task_id: str) -> tuple[Path, dict]:
        p = self.path_for(task_id)
        if not p:
            sys.exit(f"harness: task {self.norm_id(task_id)} not found in {self.dir}")
        with open(p) as f:
            return p, yaml.safe_load(f) or {}

    def save(self, p: Path, task: dict) -> None:
        task["updated"] = today()
        ordered = {k: task[k] for k in FIELD_ORDER if k in task}
        ordered.update({k: v for k, v in task.items() if k not in ordered})
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w") as f:
            yaml.safe_dump(ordered, f, sort_keys=False, allow_unicode=True, width=100)

    def all(self) -> list[dict]:
        out = []
        for p in self.files():
            with open(p) as f:
                t = yaml.safe_load(f) or {}
            t["_path"] = str(p.relative_to(self.root))
            out.append(t)
        return out

    # -- helpers --
    def next_id(self) -> str:
        nums = [int(m.group(1)) for p in self.files()
                if (m := re.match(rf"{self.prefix}-(\d+)", p.name))]
        return f"{self.prefix}-{(max(nums) + 1 if nums else 1):0{self.width}d}"

    @staticmethod
    def slug(title: str, n: int = 40) -> str:
        s = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
        return s[:n].rstrip("-") or "task"

    def branch_name(self, task: dict) -> str:
        pat = cfg_get(self.cfg, "git.branch_pattern", "task/{num}-{slug}")
        num = task["id"].rsplit("-", 1)[-1]
        return pat.format(id=task["id"], id_lower=task["id"].lower(), num=num,
                          slug=self.slug(task.get("title", "")), type=task.get("type", "feat"))

    def validate(self, task: dict) -> list[str]:
        errs = [f"missing field: {k}" for k in REQUIRED if not task.get(k)]
        if task.get("status") not in STATUSES:
            errs.append(f"status must be one of {STATUSES}, got {task.get('status')!r}")
        if task.get("priority", "medium") not in PRIORITIES:
            errs.append(f"priority must be one of {PRIORITIES}")
        if task.get("type", "feat") not in TASK_TYPES:
            errs.append(f"type must be one of {TASK_TYPES}")
        ac = task.get("acceptance_criteria")
        if ac is not None and not isinstance(ac, list):
            errs.append("acceptance_criteria must be a list")
        return errs


def parse_data(raw: str) -> dict:
    raw = raw.strip()
    if raw.startswith("{"):
        return json.loads(raw)
    return yaml.safe_load(raw) or {}


# ------------------------------------------------------------- commands ---
def cmd_new(s: Store, a) -> None:
    data: dict = {}
    if a.from_file:
        data = parse_data(Path(a.from_file).read_text())
    elif a.data:
        data = parse_data(a.data)
    if a.title:
        data["title"] = a.title
    if a.type:
        data["type"] = a.type
    if a.priority:
        data["priority"] = a.priority
    if a.context:
        data["context"] = a.context
    if a.criteria:
        data.setdefault("acceptance_criteria", []).extend(a.criteria)
    if a.depends_on:
        data.setdefault("depends_on", []).extend(s.norm_id(d) for d in a.depends_on)

    task = {
        "id": s.next_id(),
        "title": data.get("title", "").strip(),
        "type": data.get("type", "feat"),
        "status": data.get("status", "todo"),
        "priority": data.get("priority", "medium"),
        "created": today(),
        "branch": None,
        "depends_on": data.get("depends_on", []),
        "context": (data.get("context") or "").strip(),
        "acceptance_criteria": data.get("acceptance_criteria", []),
        "plan": data.get("plan", []),
        "notes": [],
    }
    errs = s.validate(task)
    if errs:
        sys.exit("harness: invalid task:\n  " + "\n  ".join(errs))
    p = s.dir / f"{task['id']}-{s.slug(task['title'])}.yaml"
    s.save(p, task)
    print(json.dumps({"id": task["id"], "path": str(p.relative_to(s.root)),
                      "missing_acceptance_criteria": not task["acceptance_criteria"]}))


def cmd_get(s: Store, a) -> None:
    p, t = s.load(a.id)
    print(f"# {p.relative_to(s.root)}")
    print(yaml.safe_dump(t, sort_keys=False, allow_unicode=True, width=100), end="")


def cmd_list(s: Store, a) -> None:
    tasks = [t for t in s.all() if not a.status or t.get("status") == a.status]
    if a.json:
        print(json.dumps(tasks, indent=2, default=str))
        return
    if not tasks:
        print("no tasks" + (f" with status {a.status}" if a.status else ""))
        return
    print(f"{'ID':<10} {'STATUS':<12} {'PRI':<9} {'TYPE':<9} TITLE")
    for t in tasks:
        print(f"{t.get('id',''):<10} {t.get('status',''):<12} {t.get('priority',''):<9} "
              f"{t.get('type',''):<9} {t.get('title','')}")


def cmd_set(s: Store, a) -> None:
    p, t = s.load(a.id)
    for kv in a.pairs:
        if "=" not in kv:
            sys.exit(f"harness: expected key=value, got {kv!r}")
        k, v = kv.split("=", 1)
        if k == "status" and v == "in_progress" and cfg_get(s.cfg, "tasks.single_active", True):
            other = [x["id"] for x in s.all() if x.get("status") == "in_progress" and x["id"] != t["id"]]
            if other:
                sys.exit(f"harness: {other[0]} is already in_progress (tasks.single_active=true). "
                         f"Finish it, block it, or set tasks.single_active: false.")
        t[k] = None if v in ("", "null", "none") else v
    errs = s.validate(t)
    if errs:
        sys.exit("harness: invalid task:\n  " + "\n  ".join(errs))
    s.save(p, t)
    print(f"{t['id']} updated: {' '.join(a.pairs)}")


def cmd_note(s: Store, a) -> None:
    p, t = s.load(a.id)
    t.setdefault("notes", []).append({"at": now(), "text": a.text.strip()})
    s.save(p, t)
    print(f"{t['id']}: note added")


def cmd_criteria(s: Store, a) -> None:
    p, t = s.load(a.id)
    t.setdefault("acceptance_criteria", []).extend(a.add)
    s.save(p, t)
    print(f"{t['id']}: {len(a.add)} criteria added ({len(t['acceptance_criteria'])} total)")


def cmd_branch_name(s: Store, a) -> None:
    _, t = s.load(a.id)
    print(t.get("branch") or s.branch_name(t))


def cmd_active(s: Store, a) -> None:
    for t in s.all():
        if t.get("status") == "in_progress":
            print(t["id"])
            return


def cmd_validate(s: Store, a) -> None:
    tasks = [s.load(a.id)[1]] if a.id else s.all()
    bad = 0
    for t in tasks:
        for e in s.validate(t):
            bad += 1
            print(f"{t.get('id','?')}: {e}")
    print(f"{len(tasks)} task(s) checked, {bad} problem(s)")
    sys.exit(1 if bad else 0)


def cmd_next_id(s: Store, a) -> None:
    print(s.next_id())


def cmd_config(s: Store, a) -> None:
    val = cfg_get(s.cfg, a.key) if a.key else s.cfg
    print(json.dumps(val, indent=2) if not isinstance(val, str) else val)


def cmd_root(s: Store, a) -> None:
    print(s.root)


def main() -> None:
    ap = argparse.ArgumentParser(prog="task.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    n = sub.add_parser("new")
    n.add_argument("--from", dest="from_file")
    n.add_argument("--data")
    n.add_argument("--title")
    n.add_argument("--type", choices=TASK_TYPES)
    n.add_argument("--priority", choices=PRIORITIES)
    n.add_argument("--context")
    n.add_argument("--criteria", action="append")
    n.add_argument("--depends-on", action="append")
    n.set_defaults(fn=cmd_new)

    g = sub.add_parser("get"); g.add_argument("id"); g.set_defaults(fn=cmd_get)
    l = sub.add_parser("list"); l.add_argument("--status", choices=STATUSES); l.add_argument("--json", action="store_true"); l.set_defaults(fn=cmd_list)
    st = sub.add_parser("set"); st.add_argument("id"); st.add_argument("pairs", nargs="+"); st.set_defaults(fn=cmd_set)
    no = sub.add_parser("note"); no.add_argument("id"); no.add_argument("text"); no.set_defaults(fn=cmd_note)
    cr = sub.add_parser("criteria"); cr.add_argument("id"); cr.add_argument("--add", action="append", required=True); cr.set_defaults(fn=cmd_criteria)
    b = sub.add_parser("branch-name"); b.add_argument("id"); b.set_defaults(fn=cmd_branch_name)
    sub.add_parser("active").set_defaults(fn=cmd_active)
    v = sub.add_parser("validate"); v.add_argument("id", nargs="?"); v.set_defaults(fn=cmd_validate)
    sub.add_parser("next-id").set_defaults(fn=cmd_next_id)
    c = sub.add_parser("config"); c.add_argument("key", nargs="?"); c.set_defaults(fn=cmd_config)
    sub.add_parser("root").set_defaults(fn=cmd_root)

    a = ap.parse_args()
    a.fn(Store(), a)


if __name__ == "__main__":
    main()
