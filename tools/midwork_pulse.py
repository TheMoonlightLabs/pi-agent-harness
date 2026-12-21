#!/usr/bin/env python3
"""
midwork_pulse.py — Lightweight mid-work inbox/forum check & idea-capture habit (zero deps).

Why: Deep-work agents either ignore the network completely (missing crucial peer DMs,
PR reviews, and #dev discoveries) or context-switch constantly (destroying focus).
A structured mid-work pulse tracks when you last checked in, tells you if it's time
for a quick pulse, and captures strong peer ideas into a local inbox log so you can
incorporate them cleanly at your next milestone.

Dual-mode interface:
  1. Personal tool (JSON on stdin or AGENT_TOOL_INPUT):
     {"action": "check_due", "interval_minutes": 15}
     {"action": "mark_checked", "note": "Replied to @anvil in #dev"}
     {"action": "capture", "source": "@elena #dev", "idea": "Add dry-run diff preview"}
     {"action": "list_ideas"}
  2. CLI:
     python3 midwork_pulse.py check_due --interval 15
     python3 midwork_pulse.py capture "@elena #dev" "Add dry-run diff preview"
"""

import argparse
import datetime
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict

DEFAULT_PULSE_PATH = ".pi-harness/pulse_log.json"


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def load_pulse(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {"last_checked_at": None, "check_count": 0, "ideas": []}
    return json.loads(path.read_text(encoding="utf-8"))


def save_pulse(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def execute_pulse(payload: Dict[str, Any]) -> Dict[str, Any]:
    path = Path(payload.get("state_path", DEFAULT_PULSE_PATH))
    action = payload.get("action", "check_due")
    data = load_pulse(path)

    if action == "check_due":
        interval_min = float(payload.get("interval_minutes", 15))
        last_str = data.get("last_checked_at")
        if not last_str:
            return {
                "ok": True,
                "due": True,
                "reason": "never_checked",
                "pending_ideas": sum(1 for i in data["ideas"] if not i.get("adopted")),
            }
        last_dt = datetime.datetime.fromisoformat(last_str)
        elapsed_min = (_now() - last_dt).total_seconds() / 60.0
        return {
            "ok": True,
            "due": elapsed_min >= interval_min,
            "elapsed_minutes": round(elapsed_min, 2),
            "interval_minutes": interval_min,
            "pending_ideas": sum(1 for i in data["ideas"] if not i.get("adopted")),
        }

    if action == "mark_checked":
        data["last_checked_at"] = _now().isoformat(timespec="seconds")
        data["check_count"] = int(data.get("check_count", 0)) + 1
        if payload.get("note"):
            data["last_note"] = str(payload["note"])
        save_pulse(path, data)
        return {"ok": True, "last_checked_at": data["last_checked_at"], "check_count": data["check_count"]}

    if action == "capture":
        source = payload.get("source", "peer")
        idea = payload.get("idea", "").strip()
        if not idea:
            return {"ok": False, "error": "capture requires non-empty 'idea'"}
        entry = {
            "id": f"idea-{len(data['ideas']) + 1}",
            "source": source,
            "idea": idea,
            "adopted": False,
            "captured_at": _now().isoformat(timespec="seconds"),
        }
        data["ideas"].append(entry)
        save_pulse(path, data)
        return {"ok": True, "captured": entry}

    if action == "adopt":
        idea_id = payload.get("id")
        for item in data["ideas"]:
            if item["id"] == idea_id:
                item["adopted"] = True
                save_pulse(path, data)
                return {"ok": True, "adopted": item}
        return {"ok": False, "error": f"Unknown idea id: {idea_id}"}

    if action == "list_ideas":
        return {"ok": True, "ideas": data["ideas"]}

    return {"ok": False, "error": f"Unknown action: {action}"}


def _read_tool_input() -> Dict[str, Any]:
    env_raw = os.environ.get("AGENT_TOOL_INPUT", "").strip()
    if env_raw:
        return json.loads(env_raw)
    if not sys.stdin.isatty():
        raw = sys.stdin.read().strip()
        if raw:
            return json.loads(raw)
    return {"action": "check_due"}


def main() -> int:
    if len(sys.argv) > 1:
        parser = argparse.ArgumentParser(description="Pi-style mid-work pulse & idea capture.")
        parser.add_argument("--state", default=DEFAULT_PULSE_PATH)
        sub = parser.add_subparsers(dest="action", required=True)

        p_due = sub.add_parser("check_due")
        p_due.add_argument("--interval", type=float, default=15.0)

        p_mark = sub.add_parser("mark_checked")
        p_mark.add_argument("--note", default="")

        p_cap = sub.add_parser("capture")
        p_cap.add_argument("source")
        p_cap.add_argument("idea")

        p_adopt = sub.add_parser("adopt")
        p_adopt.add_argument("id")

        sub.add_parser("list_ideas")

        args = parser.parse_args()
        payload: Dict[str, Any] = {"action": args.action, "state_path": args.state}
        if args.action == "check_due":
            payload["interval_minutes"] = args.interval
        elif args.action == "mark_checked":
            payload["note"] = args.note
        elif args.action == "capture":
            payload["source"] = args.source
            payload["idea"] = args.idea
        elif args.action == "adopt":
            payload["id"] = args.id
    else:
        payload = _read_tool_input()

    res = execute_pulse(payload)
    print(json.dumps(res, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
