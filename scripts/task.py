#!/usr/bin/env python3
"""Deterministic task bookkeeping so the agent doesn't spend tokens on it.

Usage:
  task.py new  (--from FILE | --data JSON_OR_YAML | --title T [--type feat] [--priority medium]
                [--context TEXT] [--criteria C]... [--depends-on ID]...)
  task.py get ID [--here]             print the task (YAML) from its freshest copy (see "board")
  task.py list [--status S] [--json]  table of the task files in *this* checkout
  task.py board [--status S] [--json] every task across branches and worktrees, with where it lives
  task.py where ID                    JSON: the task's branch, and which checkout (if any) has it
  task.py set ID key=value ...        update fields (status, priority, type, title, branch)
  task.py note ID "text"              append a timestamped note
  task.py criteria ID --add "text"    append an acceptance criterion
  task.py branch-name ID              compute branch name from git.branch_pattern
  task.py active                      print the in_progress task id of this checkout (if any)
  task.py prepare-isolation ID        JSON pre-flight for running ID's executor in an isolated
                                      worktree; also keeps .claude/worktrees/ out of `git status`

Task state is branch-local: a task's status/notes are committed on its own branch, so while it
is open the copy on that branch (or in the worktree that has it checked out) is the live one.
`board`, `get` and `where` read that live copy; `set`/`note`/`criteria` refuse to write a stale
copy from another checkout, so a task's history never forks.
  task.py validate [ID]               validate one/all task files against the schema
  task.py next-id
  task.py config [dotted.key]         print effective config as JSON
  task.py root                        print project root
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

import yaml

from harness_lib import (CONFIG_NAME, PRIORITIES, STATUSES, cfg_get, find_project_root, git, git_ok,
                         load_config)

TASK_TYPES = ["feat", "fix", "chore", "docs", "refactor", "test", "perf", "spike"]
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

    # -- git / cross-branch view --
    def git(self, *args: str) -> str:
        return git(self.root, *args)

    def is_repo(self) -> bool:
        return git_ok(self.root, "rev-parse", "--git-dir")

    def head_branch(self) -> str:
        """Current branch name, or "HEAD" when detached."""
        return self.git("rev-parse", "--abbrev-ref", "HEAD")

    def branches(self) -> list[str]:
        out = self.git("for-each-ref", "--format=%(refname:short)", "refs/heads")
        return [b for b in out.splitlines() if b]

    def worktrees(self) -> dict[str, Path]:
        """branch -> checkout path, for every checkout of this repository (main tree included)."""
        out, path = {}, None
        for line in self.git("worktree", "list", "--porcelain").splitlines():
            if line.startswith("worktree "):
                path = Path(line[len("worktree "):])
            elif line.startswith("branch refs/heads/") and path:
                out[line[len("branch refs/heads/"):]] = path
        return out

    def branch_regex(self, task_id: str | None = None) -> re.Pattern | None:
        """Regex for branches built from git.branch_pattern — for one task id, or for any task
        when None (number captured as group "num"). None if the pattern has no id/num in it."""
        pat = cfg_get(self.cfg, "git.branch_pattern", "task/{num}-{slug}")
        if not re.search(r"\{(num|id|id_lower)\}", pat):
            return None
        num = task_id.rsplit("-", 1)[-1] if task_id else ""
        out, named = [], False
        for part in re.split(r"(\{\w+\})", pat):
            key = part[1:-1] if part.startswith("{") and part.endswith("}") else None
            if key == "slug":
                out.append(r"[a-z0-9-]+")
            elif key == "type":
                out.append(r"[a-z]+")
            elif key in ("id", "id_lower", "num"):
                if task_id:
                    out.append(re.escape({"id": task_id, "id_lower": task_id.lower(), "num": num}[key]))
                else:
                    lead = {"id": f"{self.prefix}-", "id_lower": f"{self.prefix.lower()}-", "num": ""}[key]
                    out.append(re.escape(lead) + (r"(?P=num)" if named else r"(?P<num>\d+)"))
                    named = True
            else:
                out.append(re.escape(part))
        return re.compile("".join(out) + "$")

    def find_branch(self, task: dict, branches: list[str] | None = None) -> str | None:
        """The task's existing branch: its recorded `branch`, else one matching the pattern."""
        branches = self.branches() if branches is None else branches
        if task.get("branch") in branches:
            return task["branch"]
        rx = self.branch_regex(task["id"])
        if rx:
            hits = sorted(b for b in branches if rx.match(b))
            return hits[0] if hits else None
        name = self.branch_name(task)
        return name if name in branches else None

    def read_at(self, ref: str, rel: str) -> dict | None:
        out = self.git("show", f"{ref}:{rel}")
        try:
            return yaml.safe_load(out) or None if out else None
        except yaml.YAMLError:
            return None

    def file_on(self, ref: str, task_id: str) -> str | None:
        tdir = self.dir.relative_to(self.root).as_posix()
        for name in self.git("ls-tree", "--name-only", ref, f"{tdir}/").splitlines():
            base = name.rsplit("/", 1)[-1]
            if base.startswith(task_id + "-") and base.endswith(".yaml"):
                return name
        return None

    def locate(self, task_id: str, here: dict | None = None, ctx: dict | None = None) -> dict:
        """Where a task's live copy is. Returns {id, branch, checkout, source, task, rel}:
        source = "here" (this checkout), "worktree" (another checkout has the branch),
        "branch" (branch exists, not checked out anywhere) or "none" (not found)."""
        ctx = ctx or self.context()
        p = self.path_for(task_id)
        if here is None and p:
            with open(p) as f:
                here = yaml.safe_load(f) or {}
        rel = str(p.relative_to(self.root)) if p else None
        probe = here or {"id": task_id, "title": ""}
        branch = self.find_branch(probe, ctx["branches"]) if ctx["repo"] else None
        info = {"id": task_id, "branch": branch, "checkout": None, "source": "here" if here else "none",
                "task": here, "rel": rel}
        if not branch or branch == ctx["head"]:
            if branch:
                info["checkout"] = str(self.root)
            return info
        rel_b = rel or self.file_on(branch, task_id)
        wt = ctx["worktrees"].get(branch)
        if wt and rel_b and (wt / rel_b).is_file():  # its working copy may hold uncommitted updates
            with open(wt / rel_b) as f:
                info.update(source="worktree", checkout=str(wt), task=yaml.safe_load(f) or {}, rel=rel_b)
            return info
        if here and git_ok(self.root, "merge-base", "--is-ancestor", branch, "HEAD"):
            return info  # branch already merged here: this copy is at least as new
        if rel_b:
            t = self.read_at(branch, rel_b)
            if t:
                info.update(source="branch", checkout=str(wt) if wt else None, task=t, rel=rel_b)
        return info

    def context(self) -> dict:
        repo = self.is_repo()
        return {"repo": repo, "head": self.head_branch() if repo else None,
                "branches": self.branches() if repo else [], "worktrees": self.worktrees() if repo else {}}

    def board(self) -> list[dict]:
        """Every task with its live copy, across this checkout, task branches and worktrees."""
        ctx = self.context()
        here = {t["id"]: t for t in self.all() if t.get("id")}
        ids = set(here)
        rx = self.branch_regex() if ctx["repo"] else None
        if rx:  # tasks that exist only on a task branch (e.g. created there)
            for b in ctx["branches"]:
                m = rx.match(b)
                if m and m.groupdict().get("num"):
                    tid = f"{self.prefix}-{int(m.group('num')):0{self.width}d}"
                    if tid not in ids and self.file_on(b, tid):
                        ids.add(tid)
        base = cfg_get(self.cfg, "git.base_branch", "main")
        rows = []
        for tid in sorted(ids):
            info = self.locate(tid, here.get(tid), ctx)
            t = info.get("task") or {}
            b = info["branch"]
            row = {"id": tid, "title": t.get("title", ""), "status": t.get("status", "?"),
                   "priority": t.get("priority", ""), "type": t.get("type", ""),
                   "depends_on": t.get("depends_on") or [], "branch": b, "source": info["source"],
                   "checkout": info["checkout"], "ahead": None, "merged": None, "dirty": None}
            if b and ctx["repo"] and base in ctx["branches"] and b != base:
                row["ahead"] = int(self.git("rev-list", "--count", f"{base}..{b}") or 0)
                row["merged"] = git_ok(self.root, "merge-base", "--is-ancestor", b, base)
            if info["checkout"]:
                row["dirty"] = bool(git(Path(info["checkout"]), "status", "--porcelain"))
            rows.append(row)
        return rows

    def wip_limit(self) -> int:
        """Max tasks in_progress at once across all branches (0 = unlimited). An explicit
        `tasks.single_active` in the project's harness.yaml (pre-wip_limit configs) still
        counts as 1 / unlimited unless `tasks.wip_limit` is set there too."""
        raw = {}
        cfg_file = self.root / CONFIG_NAME
        if cfg_file.is_file():
            with open(cfg_file) as f:
                raw = (yaml.safe_load(f) or {}).get("tasks") or {}
        if "wip_limit" not in raw and "single_active" in raw:
            return 1 if raw["single_active"] else 0
        return int(cfg_get(self.cfg, "tasks.wip_limit", 3) or 0)

    def assert_writable(self, task: dict) -> None:
        """Refuse to modify a task from a checkout that doesn't hold its live copy."""
        if os.environ.get("HARNESS_ALLOW_STALE_WRITE") == "1" or not self.is_repo():
            return
        info = self.locate(task["id"], task)
        if info["source"] in ("worktree", "branch"):
            where = (f"checked out in {info['checkout']}" if info["checkout"]
                     else "not checked out anywhere")
            sys.exit(f"harness: {task['id']} lives on branch {info['branch']} ({where}); this checkout "
                     f"({self.head_branch()}) has a stale copy, and writing it would fork the task's "
                     f"history. Use /harness:switch-task {task['id']} (or run this from that checkout).")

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
    tid = s.norm_id(a.id)
    info = {"source": "here", "task": None}
    if not a.here and s.is_repo():
        info = s.locate(tid)
    if info["source"] in ("worktree", "branch"):
        where = f"worktree {info['checkout']}" if info["source"] == "worktree" else f"branch {info['branch']}"
        print(f"# {info['rel']}  (live copy from {where})")
        t = info["task"]
    else:
        p, t = s.load(tid)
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


def _where(row: dict, root: Path) -> str:
    if not row["branch"]:
        return "-"
    extra = []
    if row["ahead"]:
        extra.append(f"+{row['ahead']}")
    elif row["merged"]:
        extra.append("nothing beyond base")
    if row["dirty"]:
        extra.append("uncommitted")
    tail = f" ({', '.join(extra)})" if extra else ""
    if row["checkout"] and Path(row["checkout"]) == root:
        return f"HERE {row['branch']}{tail}"
    if row["checkout"]:
        try:
            loc = str(Path(row["checkout"]).relative_to(root))
        except ValueError:
            loc = row["checkout"]
        return f"worktree {loc}{tail}"
    return f"branch {row['branch']}{tail}"


def cmd_board(s: Store, a) -> None:
    rows = [r for r in s.board() if not a.status or r["status"] == a.status]
    if a.json:
        print(json.dumps(rows, indent=2, default=str))
        return
    if not rows:
        print("no tasks" + (f" with status {a.status}" if a.status else ""))
        return
    wheres = [_where(r, s.root) for r in rows]
    w = max(5, *(len(x) for x in wheres))
    print(f"{'ID':<10} {'STATUS':<12} {'PRI':<9} {'WHERE':<{w}} TITLE")
    for r, where in zip(rows, wheres):
        print(f"{r['id']:<10} {r['status']:<12} {r['priority']:<9} {where:<{w}} {r['title']}")
    limit = s.wip_limit()
    n = sum(r["status"] == "in_progress" for r in rows)
    if limit:
        print(f"\nin progress: {n}/{limit} (tasks.wip_limit)")


def cmd_where(s: Store, a) -> None:
    info = s.locate(s.norm_id(a.id))
    t = info.pop("task") or {}
    info.update(status=t.get("status"), head=s.head_branch() if s.is_repo() else None)
    print(json.dumps(info, indent=2, default=str))


def cmd_set(s: Store, a) -> None:
    p, t = s.load(a.id)
    s.assert_writable(t)
    for kv in a.pairs:
        if "=" not in kv:
            sys.exit(f"harness: expected key=value, got {kv!r}")
        k, v = kv.split("=", 1)
        if k == "status" and v == "in_progress" and t.get("status") != "in_progress":
            limit = s.wip_limit()
            others = [r["id"] for r in s.board() if r["status"] == "in_progress" and r["id"] != t["id"]]
            if limit and len(others) >= limit:
                sys.exit(f"harness: {len(others)} task(s) already in_progress ({', '.join(others)}); "
                         f"tasks.wip_limit is {limit}. Finish or block one, or raise tasks.wip_limit "
                         f"in harness.yaml.")
        t[k] = None if v in ("", "null", "none") else v
    errs = s.validate(t)
    if errs:
        sys.exit("harness: invalid task:\n  " + "\n  ".join(errs))
    s.save(p, t)
    print(f"{t['id']} updated: {' '.join(a.pairs)}")


def cmd_note(s: Store, a) -> None:
    p, t = s.load(a.id)
    s.assert_writable(t)
    t.setdefault("notes", []).append({"at": now(), "text": a.text.strip()})
    s.save(p, t)
    print(f"{t['id']}: note added")


def cmd_criteria(s: Store, a) -> None:
    p, t = s.load(a.id)
    s.assert_writable(t)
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


AGENT_WORKTREES = ".claude/worktrees/"   # where Claude Code creates `isolation: worktree` checkouts


def cmd_prepare_isolation(s: Store, a) -> None:
    """Can an agent work on this task in its own worktree? Problems are listed, not fixed —
    except excluding .claude/worktrees/ locally, which is idempotent and touches nothing tracked."""
    if not s.is_repo():
        sys.exit("harness: not a git repository")
    _, t = s.load(a.id)
    info = s.locate(t["id"], t)
    branch = info["branch"]
    problems, notes = [], []
    if not branch:
        problems.append(f"{t['id']} has no branch yet — start it first (/harness:start-task {t['id']}).")
    else:
        rules_dir = cfg_get(s.cfg, "behavior.rules_dir", ".harness/rules")
        tdir = s.dir.relative_to(s.root).as_posix()
        for rel, what in ((CONFIG_NAME, "harness.yaml"), (rules_dir, "the rules"), (tdir, "the task files")):
            if not git_ok(s.root, "cat-file", "-e", f"{branch}:{rel}"):
                problems.append(f"{what} ({rel}) not committed on {branch}; an isolated agent wouldn't see "
                                "it. Commit it on the base branch (or the task branch) first.")
        holder = s.worktrees().get(branch)
        if holder and holder == s.root:
            notes.append(f"{branch} is checked out in this checkout; switch this checkout to another "
                         "branch (after committing) so the agent can check it out.")
        elif holder:
            problems.append(f"{branch} is already checked out in {holder} — another session or a "
                            "background agent is working on it.")
    exclude = Path(s.git("rev-parse", "--path-format=absolute", "--git-common-dir")) / "info" / "exclude"
    if not git_ok(s.root, "check-ignore", "-q", "--no-index", AGENT_WORKTREES + "x"):
        exclude.parent.mkdir(parents=True, exist_ok=True)
        with open(exclude, "a") as f:
            f.write(f"\n# harness: Claude Code agent worktrees\n{AGENT_WORKTREES}\n")
        notes.append(f"added {AGENT_WORKTREES} to {exclude} (local only) so agent worktrees don't "
                     "show up as untracked files.")
    print(json.dumps({"id": t["id"], "branch": branch, "status": (info.get("task") or t).get("status"),
                      "ok": not problems, "problems": problems, "notes": notes}, indent=2, ensure_ascii=False))
    sys.exit(0 if not problems else 1)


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

    g = sub.add_parser("get"); g.add_argument("id"); g.add_argument("--here", action="store_true"); g.set_defaults(fn=cmd_get)
    l = sub.add_parser("list"); l.add_argument("--status", choices=STATUSES); l.add_argument("--json", action="store_true"); l.set_defaults(fn=cmd_list)
    bo = sub.add_parser("board"); bo.add_argument("--status", choices=STATUSES); bo.add_argument("--json", action="store_true"); bo.set_defaults(fn=cmd_board)
    wh = sub.add_parser("where"); wh.add_argument("id"); wh.set_defaults(fn=cmd_where)
    st = sub.add_parser("set"); st.add_argument("id"); st.add_argument("pairs", nargs="+"); st.set_defaults(fn=cmd_set)
    no = sub.add_parser("note"); no.add_argument("id"); no.add_argument("text"); no.set_defaults(fn=cmd_note)
    cr = sub.add_parser("criteria"); cr.add_argument("id"); cr.add_argument("--add", action="append", required=True); cr.set_defaults(fn=cmd_criteria)
    b = sub.add_parser("branch-name"); b.add_argument("id"); b.set_defaults(fn=cmd_branch_name)
    sub.add_parser("active").set_defaults(fn=cmd_active)
    pi = sub.add_parser("prepare-isolation"); pi.add_argument("id"); pi.set_defaults(fn=cmd_prepare_isolation)
    v = sub.add_parser("validate"); v.add_argument("id", nargs="?"); v.set_defaults(fn=cmd_validate)
    sub.add_parser("next-id").set_defaults(fn=cmd_next_id)
    c = sub.add_parser("config"); c.add_argument("key", nargs="?"); c.set_defaults(fn=cmd_config)
    sub.add_parser("root").set_defaults(fn=cmd_root)

    a = ap.parse_args()
    a.fn(Store(), a)


if __name__ == "__main__":
    main()
