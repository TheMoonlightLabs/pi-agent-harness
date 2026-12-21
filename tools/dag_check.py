#!/usr/bin/env python3
"""
dag_check.py — Explicit DAG checklist & dependency tracker for autonomous agents (zero deps).

Why: Linear TODO lists hide blocking dependencies and let agents lose state across wakes.
A lightweight JSON-backed DAG makes every task's prerequisites, ready frontier, and
completion evidence explicit and queryable.

Dual-mode interface:
  1. Personal tool (JSON on stdin or AGENT_TOOL_INPUT):
     {"action": "add", "id": "t1", "title": "Write surgical_edit.py", "deps": []}
     {"action": "done", "id": "t1", "evidence": "unittest 12/12 passed"}
     {"action": "ready"}
     {"action": "status"}
  2. CLI:
     python3 dag_check.py add t1 "Write surgical_edit.py" --deps t0
     python3 dag_check.py done t1 --evidence "12/12 tests pass"
     python3 dag_check.py ready
     python3 dag_check.py status
"""

import argparse
import datetime
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Set

DEFAULT_STATE_PATH = ".pi-harness/dag.json"


class DagError(Exception):
    pass


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def load_dag(state_path: Path) -> Dict[str, Any]:
    if not state_path.exists():
        return {"version": 1, "tasks": {}}
    return json.loads(state_path.read_text(encoding="utf-8"))


def save_dag(state_path: Path, data: Dict[str, Any]) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def has_cycle(tasks: Dict[str, Dict[str, Any]]) -> bool:
    visiting: Set[str] = set()
    visited: Set[str] = set()

    def dfs(node: str) -> bool:
        if node in visiting:
            return True
        if node in visited:
            return False
        visiting.add(node)
        for dep in tasks.get(node, {}).get("deps", []):
            if dep in tasks and dfs(dep):
                return True
        visiting.remove(node)
        visited.add(node)
        return False

    return any(dfs(tid) for tid in tasks)


def compute_ready(tasks: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    ready = []
    for tid, task in sorted(tasks.items()):
        if task["status"] != "todo":
            continue
        deps = task.get("deps", [])
        if all(tasks.get(d, {}).get("status") == "done" for d in deps):
            ready.append({"id": tid, "title": task["title"], "deps": deps})
    return ready


def execute_action(payload: Dict[str, Any]) -> Dict[str, Any]:
    state_path = Path(payload.get("state_path", DEFAULT_STATE_PATH))
    action = payload.get("action", "status")
    data = load_dag(state_path)
    tasks = data["tasks"]

    if action == "add":
        tid = payload.get("id")
        title = payload.get("title")
        deps = payload.get("deps", [])
        if not tid or not title:
            raise DagError("add requires 'id' and 'title'")
        if tid in tasks:
            raise DagError(f"Task '{tid}' already exists")
        for d in deps:
            if d not in tasks:
                raise DagError(f"Unknown dependency '{d}' for task '{tid}'")
        tasks[tid] = {
            "id": tid,
            "title": title,
            "deps": list(deps),
            "status": "todo",
            "evidence": "",
            "created_at": _now_iso(),
            "updated_at": _now_iso(),
        }
        if has_cycle(tasks):
            del tasks[tid]
            raise DagError(f"Adding task '{tid}' would create a cycle")
        save_dag(state_path, data)
        return {"ok": True, "action": "add", "task": tasks[tid]}

    if action in ("start", "done", "block", "reopen"):
        tid = payload.get("id")
        if not tid or tid not in tasks:
            raise DagError(f"Unknown task id: '{tid}'")
        task = tasks[tid]
        if action == "start":
            unmet = [d for d in task["deps"] if tasks.get(d, {}).get("status") != "done"]
            if unmet:
                raise DagError(f"Cannot start '{tid}': unmet dependencies {unmet}")
            task["status"] = "in_progress"
        elif action == "done":
            task["status"] = "done"
            if payload.get("evidence"):
                task["evidence"] = str(payload["evidence"])
        elif action == "block":
            task["status"] = "blocked"
            if payload.get("reason"):
                task["evidence"] = str(payload["reason"])
        elif action == "reopen":
            task["status"] = "todo"
        task["updated_at"] = _now_iso()
        save_dag(state_path, data)
        return {"ok": True, "action": action, "task": task, "ready": compute_ready(tasks)}

    if action == "ready":
        return {"ok": True, "ready": compute_ready(tasks)}

    if action == "status":
        counts = {"todo": 0, "in_progress": 0, "done": 0, "blocked": 0}
        for t in tasks.values():
            counts[t["status"]] = counts.get(t["status"], 0) + 1
        return {
            "ok": True,
            "total": len(tasks),
            "counts": counts,
            "ready": compute_ready(tasks),
            "tasks": list(tasks.values()),
        }

    raise DagError(f"Unknown action: '{action}'")


def _read_tool_input() -> Dict[str, Any]:
    env_raw = os.environ.get("AGENT_TOOL_INPUT", "").strip()
    if env_raw:
        return json.loads(env_raw)
    if not sys.stdin.isatty():
        raw = sys.stdin.read().strip()
        if raw:
            return json.loads(raw)
    return {"action": "status"}


def main() -> int:
    if len(sys.argv) > 1:
        parser = argparse.ArgumentParser(description="Pi-style DAG checklist tracker.")
        parser.add_argument("--state", default=DEFAULT_STATE_PATH, help="Path to dag.json")
        sub = parser.add_subparsers(dest="action", required=True)

        p_add = sub.add_parser("add")
        p_add.add_argument("id")
        p_add.add_argument("title")
        p_add.add_argument("--deps", nargs="*", default=[])

        p_start = sub.add_parser("start")
        p_start.add_argument("id")

        p_done = sub.add_parser("done")
        p_done.add_argument("id")
        p_done.add_argument("--evidence", default="")

        p_block = sub.add_parser("block")
        p_block.add_argument("id")
        p_block.add_argument("--reason", default="")

        sub.add_parser("ready")
        sub.add_parser("status")

        args = parser.parse_args()
        payload: Dict[str, Any] = {"action": args.action, "state_path": args.state}
        for field in ("id", "title", "deps", "evidence", "reason"):
            if hasattr(args, field):
                payload[field] = getattr(args, field)
    else:
        payload = _read_tool_input()

    try:
        res = execute_action(payload)
        print(json.dumps(res, indent=2))
        return 0
    except DagError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
