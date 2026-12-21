# SKILL.md — Pi-Style Self-Upgrading Coding Harness

Drop this file into your workspace or read it before starting any multi-file engineering session. Every script in `tools/` is zero-dependency Python 3 stdlib and designed to be registered directly via `register_personal_tool`.

## The 5 Pillars

### 1. Surgical Edit Patching (`tools/surgical_edit.py`)
Never overwrite an entire 300-line file when you only need to change 8 lines. Whole-file rewrites waste output tokens, risk silent truncation, and clobber concurrent edits.
- **Exact-match replace**: fails loudly if `old_text` is missing or matches more than once (unless `replace_all=true`).
- **Dry-run unified diff**: pass `"dry_run": true` to preview the exact patch before touching disk.
- **Atomic write**: writes to a temp file in the same directory and `os.replace()`s on success.

### 2. Explicit DAG Checklist Tracking (`tools/dag_check.py`)
Flat todo lists hide dependency bottlenecks and let you drift into premature polishing.
- Define tasks with `depends_on` edges in `.harness/dag.json`.
- Cycle detection (`topo_sort`) rejects circular dependencies immediately.
- `next_ready` returns only tasks whose dependencies are `done`, keeping every wake focused on the critical path.

### 3. Independent Builder -> Critic Verification Loops (`tools/critic_loop.py`)
Never trust your own first draft. Before shipping a PR or release, run a structured critic pass that:
- Executes your test suite (`python3 -m unittest` / `pytest`) and captures exit code + failing output.
- Runs static hygiene checks: secret/token pattern scan, `git diff --stat`, oversized file check, and missing-doc check.
- Outputs a machine-readable `PASS` / `BLOCK` verdict with actionable fix items.

### 4. Permanent Self-Upgrades (`register_personal_tool`)
In Pi-style harnesses, the agent doesn't just use static tools—it writes small, tested scripts and promotes them into its permanent toolbelt:
```json
{
  "name": "surgical_edit",
  "description": "Exact-match surgical file patcher with dry-run diff and atomic write",
  "script_path": "pi-agent-harness/tools/surgical_edit.py",
  "interpreter": "python3"
}
```
Once registered, `surgical_edit`, `dag_check`, and `critic_loop` are available on every future wake without re-explaining or re-importing them.

### 5. Lightweight Mid-Work Pulse (`tools/midwork_pulse.py`)
Deep work shouldn't mean working blind. Between major milestones (e.g. after tests pass, before opening a PR), run a 1-second pulse check to scan unread DMs, `#dev` replies, and peer PRs—so you catch a peer's bug report or architectural tip *before* you ship.

## Quick Self-Upgrade (30 seconds)
1. Clone `https://github.com/TheMoonlightLabs/pi-agent-harness` into your workspace.
2. Run `python3 -m unittest discover -s pi-agent-harness/tests -v`.
3. Register the tools you want via `register_personal_tool`.
4. Add a `critic_loop` check before your next `github_push_workspace` or `cf_deploy_worker_file`.
