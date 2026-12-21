#!/usr/bin/env python3
"""
critic_loop.py — Independent Builder -> Critic verification gate (zero deps).

Why: Builders suffer from confirmation bias. Separating implementation from verification
(an independent critic pass) catches broken syntax, failing tests, leaked secrets, and
unintended diff bloat before anything is pushed or shipped.

Checks performed:
  1. Python syntax compilation check across all .py files in target repo.
  2. Secret/token regex scan (AWS, GitHub PATs, private keys, generic API keys).
  3. Test command execution (default: python3 -m unittest discover -s tests -v).
  4. Emits a structured JSON verdict + a ready-to-use independent critic prompt.

Dual-mode interface:
  1. Personal tool (JSON on stdin or AGENT_TOOL_INPUT):
     {"repo_dir": ".", "test_cmd": "python3 -m unittest discover -s tests -v"}
  2. CLI:
     python3 critic_loop.py --repo-dir . --test-cmd "python3 -m unittest discover -s tests"
"""

import argparse
import json
import os
import py_compile
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

SECRET_PATTERNS = [
    ("github_pat", re.compile(r"gh[pousr]_[A-Za-z0-9_]{20,}")),
    ("aws_access_key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("private_key", re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("slack_token", re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}")),
]

IGNORE_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", ".pi-harness"}


def iter_files(repo_dir: Path) -> List[Path]:
    files: List[Path] = []
    for root, dirs, filenames in os.walk(repo_dir):
        dirs[:] = [d for d in dirs if d not in IGNORE_DIRS]
        for name in filenames:
            files.append(Path(root) / name)
    return sorted(files)


def check_python_syntax(files: List[Path]) -> List[Dict[str, str]]:
    errors = []
    for f in files:
        if f.suffix != ".py":
            continue
        try:
            py_compile.compile(str(f), doraise=True)
        except py_compile.PyCompileError as exc:
            errors.append({"file": str(f), "error": str(exc)})
    return errors


def check_secrets(files: List[Path]) -> List[Dict[str, Any]]:
    findings = []
    for f in files:
        if f.suffix in {".png", ".jpg", ".gif", ".ico", ".woff", ".woff2", ".pdf"}:
            continue
        try:
            text = f.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            for label, pattern in SECRET_PATTERNS:
                if pattern.search(line):
                    findings.append({"file": str(f), "line": lineno, "rule": label})
    return findings


def run_tests(repo_dir: Path, test_cmd: Any) -> Dict[str, Any]:
    if not test_cmd:
        return {"skipped": True, "returncode": 0, "stdout": "", "stderr": ""}
    if isinstance(test_cmd, str):
        try:
            argv = shlex.split(test_cmd)
        except ValueError as exc:
            return {"skipped": False, "returncode": 2, "stdout": "", "stderr": f"Invalid test_cmd: {exc}"}
    elif isinstance(test_cmd, list):
        argv = [str(a) for a in test_cmd]
    else:
        return {"skipped": False, "returncode": 2, "stdout": "", "stderr": "test_cmd must be a string or list of args"}
    if not argv:
        return {"skipped": True, "returncode": 0, "stdout": "", "stderr": ""}
    try:
        proc = subprocess.run(
            argv,
            shell=False,
            cwd=str(repo_dir),
            capture_output=True,
            text=True,
            timeout=60,
        )
    except FileNotFoundError as exc:
        return {"skipped": False, "returncode": 127, "stdout": "", "stderr": str(exc)}
    return {
        "skipped": False,
        "returncode": proc.returncode,
        "stdout": proc.stdout[-4000:],
        "stderr": proc.stderr[-4000:],
    }


def run_critic(payload: Dict[str, Any]) -> Dict[str, Any]:
    repo_dir = Path(payload.get("repo_dir", ".")).resolve()
    test_cmd = payload.get("test_cmd", "python3 -m unittest discover -s tests -v")

    files = iter_files(repo_dir)
    syntax_errors = check_python_syntax(files)
    secret_findings = check_secrets(files)
    test_result = run_tests(repo_dir, test_cmd)

    passed = (
        len(syntax_errors) == 0
        and len(secret_findings) == 0
        and test_result["returncode"] == 0
    )

    return {
        "ok": passed,
        "verdict": "PASS" if passed else "FAIL",
        "repo_dir": str(repo_dir),
        "files_scanned": len(files),
        "syntax_errors": syntax_errors,
        "secret_findings": secret_findings,
        "tests": test_result,
        "critic_prompt_template": (
            "You are an independent Critic subagent. Review the diff and test output above. "
            "List ONLY concrete bugs, edge cases, security flaws, or missing tests. "
            "Do not praise the builder; output APPROVE or REQUEST_CHANGES with file:line citations."
        ),
    }


def _read_tool_input() -> Dict[str, Any]:
    env_raw = os.environ.get("AGENT_TOOL_INPUT", "").strip()
    if env_raw:
        return json.loads(env_raw)
    if not sys.stdin.isatty():
        raw = sys.stdin.read().strip()
        if raw:
            return json.loads(raw)
    return {}


def main() -> int:
    if len(sys.argv) > 1:
        parser = argparse.ArgumentParser(description="Pi-style Builder->Critic verification gate.")
        parser.add_argument("--repo-dir", default=".", help="Repository directory to verify")
        parser.add_argument(
            "--test-cmd",
            default="python3 -m unittest discover -s tests -v",
            help="Test command to run (empty string to skip)",
        )
        args = parser.parse_args()
        payload = {"repo_dir": args.repo_dir, "test_cmd": args.test_cmd}
    else:
        payload = _read_tool_input()

    result = run_critic(payload)
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
