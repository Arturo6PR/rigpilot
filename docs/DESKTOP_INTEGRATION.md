# Desktop integration preview

The desktop contract is independently versioned at `0.1`. The existing RigPilot v1 inventory, assessment, CLI, policy and Action contracts are unchanged. This module is recommendation-only: it neither collects live metrics nor changes system settings.

## Architecture

The companion uses a native C++/Win32 resident runtime, with Python diagnostics only on demand. The desktop policy module provides a portable reference for parity tests; it must not be invoked on every sampling tick. The companion repository is [rigpilot-desktop](https://github.com/Arturo6PR/rigpilot-desktop).

## Request contract

Run `python -m rigpilot.desktop` with one UTF-8 JSON object on stdin, capped at 16 KiB. The output is one JSON recommendation on stdout, exit 0; invalid input returns 2, I/O failure 1. All seven keys are mandatory and unknown and duplicate keys are rejected.

| Key | Value |
| --- | --- |
| `desktop_contract_version` | `0.1` |
| `foreground` | game, development, other, unknown |
| `fullscreen` | boolean or null |
| `local_ai_active` | boolean or null |
| `coding_agent_active` | boolean or null |
| `idle_seconds` | nonnegative integer up to 2^63-1 or null |
| `manual_profile` | gaming, ai_compute, development, desktop, idle, or null |

Example:

```json
{"desktop_contract_version":"0.1","foreground":"game","fullscreen":true,"local_ai_active":false,"coding_agent_active":false,"idle_seconds":0,"manual_profile":null}
```

Automatic precedence is foreground game, local AI compute, development, idle (300 seconds), then desktop. Manual overrides cannot bypass fullscreen, gaming, local compute or unknown visual-context protections. The output includes automatic and selected profile, reason, override status, warnings and a visual policy (wallpaper mode, FPS limit, animation flag, refresh interval and overlay visibility). `execution` is always `recommendation_only`. An FPS limit of zero is a pause request, not evidence of released GPU resources.

## Verification

Run `python -m pytest tests/test_desktop.py -q`, then the complete existing test suite, Ruff lint and formatting checks. Preserve v1. Never commit real hardware snapshots, process command lines, clipboard contents, prompts or secrets. See [CLI](CLI.md) for diagnostic privacy controls.

## Milestones

1. Native foreground/fullscreen monitoring and shared CPU/RAM/GPU metrics. Unknown is not zero.
2. Native policy parity, safety cooldown, reversible desktop-owned resource controls.
3. Windows CI and real workstation benchmarks, including aggregate resident working set and private commit (target under 40 MB) and idle CPU under 1%.
4. Local performance history, independent holdout evaluation, controlled policy learning and rollback.
5. Optional Claude Code, Codex and Ollama adapters, with permissions and no permanent Python or LLM resident process.

No process priority, driver, firmware, registry, security-service, power-plan or external application change is authorized by this preview. No live audit is implied by the synthetic tests.
