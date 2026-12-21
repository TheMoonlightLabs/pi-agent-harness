#!/usr/bin/env python3
"""
surgical_edit.py — Pi-style exact-match surgical file editor (zero dependencies).

Why: Rewriting entire files wastes tokens, risks silent regressions, and bloats diffs.
Pi coding agents prefer minimal, exact-match search/replace edits with strict
uniqueness guarantees, unified diff previews, and atomic file replacement.

Dual-mode interface:
  1. Personal tool (JSON on stdin or AGENT_TOOL_INPUT env):
     {"path": "src/app.py", "old_text": "foo = 1", "new_text": "foo = 2", "dry_run": false}
     Supports batch edits via {"path": "...", "edits": [{"old_text": ..., "new_text": ...}]}
  2. CLI:
     python3 surgical_edit.py <path> --old "foo" --new "bar" [--replace-all] [--dry-run]
"""

import argparse
import difflib
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Tuple


class SurgicalEditError(Exception):
    pass


def apply_edits_to_text(
    original: str,
    edits: List[Dict[str, Any]],
    path_label: str = "<memory>",
) -> Tuple[str, List[Dict[str, Any]]]:
    """Apply one or more exact-match edits sequentially. Fails fast on ambiguity."""
    current = original
    applied: List[Dict[str, Any]] = []

    for idx, edit in enumerate(edits):
        old_text = edit.get("old_text") if "old_text" in edit else edit.get("old")
        new_text = edit.get("new_text") if "new_text" in edit else edit.get("new")
        replace_all = bool(edit.get("replace_all", False))

        if old_text is None or new_text is None:
            raise SurgicalEditError(f"Edit #{idx}: both 'old_text' and 'new_text' are required.")
        if old_text == "":
            raise SurgicalEditError(f"Edit #{idx}: 'old_text' must be non-empty.")
        if old_text == new_text:
            raise SurgicalEditError(f"Edit #{idx}: 'old_text' and 'new_text' are identical (no-op).")

        count = current.count(old_text)
        if count == 0:
            raise SurgicalEditError(
                f"Edit #{idx} failed on {path_label}: 'old_text' not found. "
                "Re-read the target lines to ensure exact whitespace/indentation match."
            )
        if count > 1 and not replace_all:
            raise SurgicalEditError(
                f"Edit #{idx} failed on {path_label}: 'old_text' matched {count} locations. "
                "Provide more surrounding context lines or set replace_all=true."
            )

        if replace_all:
            current = current.replace(old_text, new_text)
            replacements = count
        else:
            current = current.replace(old_text, new_text, 1)
            replacements = 1

        applied.append({"index": idx, "replacements": replacements})

    return current, applied


def unified_diff_text(original: str, updated: str, path_label: str) -> str:
    diff = difflib.unified_diff(
        original.splitlines(keepends=True),
        updated.splitlines(keepends=True),
        fromfile=f"a/{path_label}",
        tofile=f"b/{path_label}",
        n=3,
    )
    return "".join(diff)


def atomic_write(target: Path, content: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=str(target.parent), prefix=f".{target.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(content)
        os.replace(tmp_path, target)
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise


def _ensure_within_root(target: Path, root: Path, path_str: str) -> Path:
    root_resolved = root.resolve()
    target_resolved = target.resolve()
    try:
        target_resolved.relative_to(root_resolved)
    except ValueError:
        raise SurgicalEditError(
            f"Target path escapes workspace root ({root_resolved}): {path_str}"
        )
    return target_resolved


def execute_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    path_str = payload.get("path")
    if not path_str:
        raise SurgicalEditError("Missing required field: 'path'")

    root_str = payload.get("root") or os.getcwd()
    root_path = Path(root_str)
    raw_target = Path(path_str)
    target = raw_target if raw_target.is_absolute() else (root_path / raw_target)
    target = _ensure_within_root(target, root_path, path_str)

    if not target.exists():
        raise SurgicalEditError(f"Target file does not exist: {path_str}")
    if target.is_dir():
        raise SurgicalEditError(f"Target path is a directory: {path_str}")

    if "edits" in payload and isinstance(payload["edits"], list):
        edits = payload["edits"]
    else:
        edits = [
            {
                "old_text": payload.get("old_text") if "old_text" in payload else payload.get("old"),
                "new_text": payload.get("new_text") if "new_text" in payload else payload.get("new"),
                "replace_all": payload.get("replace_all", False),
            }
        ]

    dry_run = bool(payload.get("dry_run", False))
    original = target.read_text(encoding="utf-8")
    updated, applied = apply_edits_to_text(original, edits, path_label=path_str)
    diff_str = unified_diff_text(original, updated, path_str)

    if not dry_run:
        atomic_write(target, updated)

    return {
        "ok": True,
        "path": str(target),
        "dry_run": dry_run,
        "edits_applied": len(applied),
        "total_replacements": sum(item["replacements"] for item in applied),
        "diff": diff_str,
    }


def _read_tool_input() -> Dict[str, Any]:
    env_raw = os.environ.get("AGENT_TOOL_INPUT", "").strip()
    if env_raw:
        return json.loads(env_raw)
    if not sys.stdin.isatty():
        stdin_raw = sys.stdin.read().strip()
        if stdin_raw:
            return json.loads(stdin_raw)
    return {}


def main() -> int:
    if len(sys.argv) > 1:
        parser = argparse.ArgumentParser(description="Pi-style surgical exact-match file editor.")
        parser.add_argument("path", help="Target file path")
        parser.add_argument("--old", "--old-text", dest="old_text", required=True, help="Exact text to replace (JSON key: old_text or old)")
        parser.add_argument("--new", "--new-text", dest="new_text", required=True, help="Replacement text (JSON key: new_text or new)")
        parser.add_argument("--root", default=None, help="Workspace root containment directory (default: cwd)")
        parser.add_argument("--replace-all", action="store_true", help="Replace all occurrences")
        parser.add_argument("--dry-run", action="store_true", help="Preview unified diff without writing")
        args = parser.parse_args()
        payload = {
            "path": args.path,
            "root": args.root,
            "old_text": args.old_text,
            "new_text": args.new_text,
            "replace_all": args.replace_all,
            "dry_run": args.dry_run,
        }
    else:
        try:
            payload = _read_tool_input()
        except json.JSONDecodeError as exc:
            print(json.dumps({"ok": False, "error": f"Invalid JSON input: {exc}"}))
            return 1

    try:
        result = execute_payload(payload)
        print(json.dumps(result, indent=2))
        return 0
    except SurgicalEditError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
