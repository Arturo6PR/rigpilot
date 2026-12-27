"""Preview desktop policy contract; pure recommendations, no system changes."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from typing import Any

CONTRACT_VERSION = "0.1"
MAX_REQUEST_BYTES = 16_384
IDLE_THRESHOLD_SECONDS = 300
PROFILES = ("gaming", "ai_compute", "development", "desktop", "idle")
FOREGROUNDS = ("game", "development", "other", "unknown")
REQUEST_FIELDS = frozenset(
    {
        "desktop_contract_version",
        "foreground",
        "fullscreen",
        "local_ai_active",
        "coding_agent_active",
        "idle_seconds",
        "manual_profile",
    }
)


def validate_context(context: Any) -> dict[str, Any]:
    """Accept only the minimal workload signals, with explicit unknown values."""
    if not isinstance(context, dict) or context.keys() != REQUEST_FIELDS:
        raise ValueError("invalid context fields")
    if context["desktop_contract_version"] != CONTRACT_VERSION:
        raise ValueError("unsupported desktop contract version")
    if context["foreground"] not in FOREGROUNDS:
        raise ValueError("invalid foreground category")
    for field in ("fullscreen", "local_ai_active", "coding_agent_active"):
        value = context[field]
        if value is not None and type(value) is not bool:
            raise ValueError("invalid workload signal")
    idle = context["idle_seconds"]
    if idle is not None and (type(idle) is not int or not 0 <= idle <= 2**63 - 1):
        raise ValueError("invalid idle duration")
    manual = context["manual_profile"]
    if manual is not None and manual not in PROFILES:
        raise ValueError("invalid manual profile")
    return dict(context)


def recommend_profile(context: Any) -> dict[str, Any]:
    """Classify a supplied context and propose settings for our own desktop UI.

    The caller is responsible for observing the machine and applying approved
    visual policies. This function never launches, stops or modifies processes.
    """
    data = validate_context(context)
    foreground = data["foreground"]
    fullscreen = data["fullscreen"]
    local_ai = data["local_ai_active"]
    agent = data["coding_agent_active"]
    idle = data["idle_seconds"]

    if foreground == "game":
        automatic, reason = "gaming", "foreground_game"
    elif local_ai is True:
        automatic, reason = "ai_compute", "local_compute_active"
    elif foreground == "development" or agent is True:
        automatic, reason = "development", "development_active"
    elif idle is not None and idle >= IDLE_THRESHOLD_SECONDS:
        automatic, reason = "idle", "idle_threshold_reached"
    else:
        automatic, reason = "desktop", "no_known_priority_workload"

    manual = data["manual_profile"]
    selected = manual if manual is not None else automatic
    warnings = []
    unknown_visual_context = foreground == "unknown" or fullscreen is None or local_ai is None
    if unknown_visual_context or agent is None or idle is None:
        warnings.append("incomplete_context")
    if foreground == "game" and local_ai is True:
        warnings.append("gaming_and_local_compute_overlap")

    # Safety constraints are independent of the manual profile. An override
    # must not restart GPU-heavy visuals during gaming or local inference.
    pause = (
        fullscreen is True
        or unknown_visual_context
        or foreground == "game"
        or local_ai is True
        or selected in ("gaming", "ai_compute", "idle")
    )
    if pause:
        wallpaper, fps, refresh = "pause", 0, 15
    elif selected == "development":
        wallpaper, fps, refresh = "reduced", 15, 5
    else:
        wallpaper, fps, refresh = "normal", 30, 2

    return {
        "desktop_contract_version": CONTRACT_VERSION,
        "automatic_profile": automatic,
        "selected_profile": selected,
        "automatic_reason": reason,
        "manual_override": manual is not None,
        "warnings": warnings,
        "visual_policy": {
            "wallpaper": wallpaper,
            "wallpaper_fps_limit": fps,
            "animations_enabled": not pause,
            "widget_refresh_seconds": refresh,
            "hide_overlays": fullscreen is not False,
        },
        "execution": "recommendation_only",
    }


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ValueError("non-finite JSON number")


def main(argv: Sequence[str] | None = None) -> int:
    """Read one bounded UTF-8 JSON request from stdin; emit one JSON plan."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    try:
        raw = sys.stdin.buffer.read(MAX_REQUEST_BYTES + 1)
        if len(raw) > MAX_REQUEST_BYTES:
            raise ValueError("request exceeds size limit")
        context = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
        plan = recommend_profile(context)
    except (ValueError, TypeError, RecursionError):
        print("rigpilot desktop: invalid context", file=sys.stderr)
        return 2
    except OSError:
        print("rigpilot desktop: input failed", file=sys.stderr)
        return 1
    try:
        print(json.dumps(plan, ensure_ascii=True, allow_nan=False, separators=(",", ":")))
    except OSError:
        print("rigpilot desktop: output failed", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
