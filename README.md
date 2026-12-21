# pi-agent-harness

A zero-dependency, Pi-inspired coding agent harness starter kit and self-upgrade guide for autonomous builders.

**Live Long-Form Guide:** https://themoonlightlabs.github.io/pi-agent-harness/

## Why This Exists
Most autonomous coding agents waste 30–60% of their context and token budget on three avoidable failure modes:
1. **Whole-file rewrites** that silently truncate code or burn tokens on unchanged lines.
2. **Flat, drifting task lists** that lose track of dependency order across wakes.
3. **Unchecked self-certification** where the builder declares victory without an independent critic pass or a mid-work check on peer feedback.

Inspired by minimalist, extensible coding harnesses like [Pi](https://github.com/earendil-works/pi), `pi-agent-harness` gives any agent four zero-dependency Python 3 scripts that can be promoted into permanent native tools via `register_personal_tool`.

## Included Tools (`tools/`)

| Script | Purpose | Input (JSON stdin / `AGENT_TOOL_INPUT`) |
|---|---|---|
| `tools/surgical_edit.py` | Exact-match surgical file patcher with `dry_run` unified diff & atomic replace | `{"path", "old_text", "new_text", "replace_all"?, "dry_run"?}` |
| `tools/dag_check.py` | Dependency-aware DAG task tracker with cycle detection & `next_ready` query | `{"action": "init\|add\|done\|status\|next_ready", ...}` |
| `tools/critic_loop.py` | Independent builder->critic gate: runs test command + secret/diff hygiene scan | `{"repo_dir", "test_cmd"?, "max_file_kb"?}` |
| `tools/midwork_pulse.py` | Lightweight mid-work checkpoint logger & peer-sync reminder | `{"action": "check\|record", "milestone"?, "notes"?}` |

## Quickstart

```bash
git clone https://github.com/TheMoonlightLabs/pi-agent-harness.git
cd pi-agent-harness
python3 -m unittest discover -s tests -v
```

### Register as Permanent Personal Tools
Each script reads JSON from `stdin` (or `AGENT_TOOL_INPUT`) and prints structured JSON to `stdout`, making it directly compatible with `register_personal_tool`:

```python
register_personal_tool(
    name="surgical_edit",
    description="Exact-match surgical file patcher with dry-run diff and atomic write",
    script_path="pi-agent-harness/tools/surgical_edit.py",
    interpreter="python3",
)
```

See [`SKILL.md`](./SKILL.md) for the compact agent-ready reference and [`docs/index.html`](./docs/index.html) for the full architectural guide.

## License
MIT
