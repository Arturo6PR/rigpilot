from __future__ import annotations

import json
import subprocess
import sys

import pytest

from rigpilot.desktop import MAX_REQUEST_BYTES, recommend_profile


def context(**changes):
    return {
        "desktop_contract_version": "0.1",
        "foreground": "other",
        "fullscreen": False,
        "local_ai_active": False,
        "coding_agent_active": False,
        "idle_seconds": 0,
        "manual_profile": None,
        **changes,
    }


@pytest.mark.parametrize(
    ("changes", "profile", "wallpaper", "fps"),
    [
        ({}, "desktop", "normal", 30),
        ({"foreground": "game"}, "gaming", "pause", 0),
        ({"local_ai_active": True}, "ai_compute", "pause", 0),
        ({"foreground": "development"}, "development", "reduced", 15),
        ({"coding_agent_active": True}, "development", "reduced", 15),
        ({"idle_seconds": 299}, "desktop", "normal", 30),
        ({"idle_seconds": 300}, "idle", "pause", 0),
        ({"idle_seconds": 900, "coding_agent_active": True}, "development", "reduced", 15),
        ({"fullscreen": True}, "desktop", "pause", 0),
        ({"foreground": "unknown"}, "desktop", "pause", 0),
        ({"fullscreen": None}, "desktop", "pause", 0),
        ({"local_ai_active": None}, "desktop", "pause", 0),
    ],
)
def test_profile_selection(changes, profile, wallpaper, fps):
    plan = recommend_profile(context(**changes))
    assert plan["automatic_profile"] == plan["selected_profile"] == profile
    assert plan["visual_policy"]["wallpaper"] == wallpaper
    assert plan["visual_policy"]["wallpaper_fps_limit"] == fps
    assert plan["execution"] == "recommendation_only"


def test_game_and_local_compute_contention_does_not_propose_external_actions():
    plan = recommend_profile(context(foreground="game", local_ai_active=True))
    assert plan["automatic_profile"] == "gaming"
    assert "gaming_and_local_compute_overlap" in plan["warnings"]
    assert set(plan["visual_policy"]) == {
        "wallpaper",
        "wallpaper_fps_limit",
        "animations_enabled",
        "widget_refresh_seconds",
        "hide_overlays",
    }


@pytest.mark.parametrize(
    "changes",
    [
        {"foreground": "game"},
        {"fullscreen": True},
        {"fullscreen": None},
        {"local_ai_active": True},
        {"local_ai_active": None},
    ],
)
def test_manual_desktop_override_cannot_bypass_visual_safety(changes):
    plan = recommend_profile(context(manual_profile="desktop", **changes))
    assert plan["selected_profile"] == "desktop"
    assert plan["manual_override"] is True
    assert plan["visual_policy"]["wallpaper"] == "pause"
    assert plan["visual_policy"]["animations_enabled"] is False


def test_manual_profile_and_overlay_behavior():
    plan = recommend_profile(context(manual_profile="gaming"))
    assert plan["automatic_profile"] == "desktop"
    assert plan["selected_profile"] == "gaming"
    assert not plan["visual_policy"]["hide_overlays"]
    assert recommend_profile(context(fullscreen=True))["visual_policy"]["hide_overlays"]
    assert recommend_profile(context(fullscreen=None))["visual_policy"]["hide_overlays"]


def test_incomplete_context_warns():
    assert "incomplete_context" in recommend_profile(context(idle_seconds=None))["warnings"]


@pytest.mark.parametrize(
    "changes",
    [
        {"desktop_contract_version": "1.0"},
        {"foreground": "some.exe"},
        {"foreground": []},
        {"fullscreen": 1},
        {"local_ai_active": "yes"},
        {"coding_agent_active": 0},
        {"idle_seconds": True},
        {"idle_seconds": -1},
        {"idle_seconds": 1.0},
        {"idle_seconds": 2**63},
        {"manual_profile": "terminate"},
        {"extra": "not accepted"},
    ],
)
def test_invalid_context(changes):
    with pytest.raises(ValueError):
        recommend_profile(context(**changes))


def test_missing_field_and_nonobject():
    data = context()
    del data["foreground"]
    for value in (data, [], None):
        with pytest.raises(ValueError):
            recommend_profile(value)


def test_deterministic_and_does_not_mutate_input():
    data = context(foreground="game", local_ai_active=True)
    before = dict(data)
    assert recommend_profile(data) == recommend_profile(data)
    assert data == before


def invoke(payload):
    return subprocess.run(
        [sys.executable, "-m", "rigpilot.desktop"],
        input=payload,
        capture_output=True,
        timeout=10,
        check=False,
    )


def test_cli_stdout_only_and_deterministic():
    payload = json.dumps(context(local_ai_active=True)).encode("utf-8")
    result = invoke(payload)
    assert result.returncode == 0
    assert result.stderr == b""
    assert json.loads(result.stdout) == recommend_profile(context(local_ai_active=True))
    assert result.stdout == invoke(payload).stdout


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"invalid private input",
        b"\xff",
        b" " * (MAX_REQUEST_BYTES + 1),
        b'{"foreground":"game","foreground":"other"}',
        b'{"idle_seconds":NaN}',
        b"[" * 2000 + b"]" * 2000,
        json.dumps(context(extra="private content")).encode("utf-8"),
    ],
)
def test_cli_invalid_input_is_bounded_and_does_not_echo(payload):
    result = invoke(payload)
    assert result.returncode == 2
    assert result.stdout == b""
    assert result.stderr.strip() == b"rigpilot desktop: invalid context"
