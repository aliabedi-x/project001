"""Visual debugger: session semantics, key mapping, headless rendering, isolation."""

from __future__ import annotations

import os
import pathlib
import re

import pytest

from debugger.session import DebugSession, classify_changes, describe_changes
from microworld.env import MicroWorldEnv
from microworld.generator import generate_world
from microworld.observation import observe
from microworld.rules import DropAction, PickUpAction
from microworld.serialization import serialize_observation
from microworld.solvability import replay_witness, verify_solvability

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _independent_run(seed: int, actions):  # type: ignore[no-untyped-def]
    env = MicroWorldEnv.from_config(generate_world(seed))
    for a in actions:
        env.step(a)
    return env.state


# --------------------------------------------------------------------------
# Session: everything shown comes from the real simulator
# --------------------------------------------------------------------------


def test_load_matches_generator_and_initial_state() -> None:
    s = DebugSession.load(3)
    assert s.config == generate_world(3)
    assert s.state == MicroWorldEnv.from_config(generate_world(3)).state
    assert s.visited == {"BASE"} and s.actions == []


def test_manual_actions_go_through_env_step() -> None:
    actions = ["move_up", "move_left", "open", PickUpAction("black"), "move_down", "close", DropAction("black")]
    s = DebugSession.load(1)
    for a in actions:
        s.act(a)
    assert s.state == _independent_run(1, actions)
    assert s.actions == actions and s.state.time == len(actions)


def test_observation_and_text_are_the_real_ones() -> None:
    s = DebugSession.load(2)
    s.act("move_right")
    assert s.observation == observe(s.config, s.state)
    assert s.obs_text == serialize_observation(observe(s.config, s.state))
    assert len(s.obs_text.split(" ")) == 26
    assert s.obs_roundtrip_ok()


def test_undo_equals_re_executing_the_prefix() -> None:
    actions = ["move_up", "move_up", "open", "move_left"]
    s = DebugSession.load(4)
    for a in actions:
        s.act(a)
    s.undo()
    assert s.state == _independent_run(4, actions[:-1])
    assert s.actions == actions[:-1]
    for _ in range(10):
        s.undo()  # undo past the start is a no-op
    assert s.state == _independent_run(4, [])


def test_reset_returns_to_initial_state() -> None:
    s = DebugSession.load(5)
    s.act("move_down")
    s.reset()
    assert s.state == _independent_run(5, []) and s.mode == "play"


# --------------------------------------------------------------------------
# Witness replay
# --------------------------------------------------------------------------


@pytest.mark.parametrize("seed", [0, 7, 42])
def test_full_replay_matches_certificate_replay(seed: int) -> None:
    s = DebugSession.load(seed)
    s.start_replay()
    s.replay_to_end()
    cert = verify_solvability(s.config)
    visited, env = replay_witness(s.config, cert)
    assert s.actions == list(cert.actions)
    assert s.state == env.state
    assert s.visited == set(visited) == {"BASE", "WHITE_ROOM", "BLACK_ROOM", "GRAY_ROOM"}
    assert s.next_replay_action is None and not s.replay_forward()


def test_replay_step_back_equals_prefix() -> None:
    s = DebugSession.load(0)
    s.start_replay()
    for _ in range(12):
        s.replay_forward()
    assert s.replay_back()
    assert s.replay_index == 11 and s.mode == "replay"
    assert s.state == _independent_run(0, list(s.certificate.actions[:11]))
    assert s.next_replay_action == s.certificate.actions[11]


def test_manual_action_takes_over_from_replay_state() -> None:
    s = DebugSession.load(0)
    s.start_replay()
    for _ in range(5):
        s.replay_forward()
    prefix = list(s.certificate.actions[:5])
    s.act("move_left")
    assert s.mode == "play" and s.next_replay_action is None
    assert s.state == _independent_run(0, prefix + ["move_left"])


def test_restarting_replay_resets_state() -> None:
    s = DebugSession.load(0)
    s.act("move_up")
    s.start_replay()
    assert s.actions == [] and s.state == _independent_run(0, [])


# --------------------------------------------------------------------------
# Change log
# --------------------------------------------------------------------------


def test_describe_changes_reports_real_differences() -> None:
    s = DebugSession.load(0)
    s.start_replay()
    seen: list[str] = []
    while s.replay_forward():
        seen.extend(s.last_changes)
    text = "\n".join(seen)
    for fragment in ("safe s1 opened", "key black -> carried", "unlocked", "opened", "crossed BASE ->", "moved"):
        assert fragment in text, fragment


def test_describe_no_change() -> None:
    before = DebugSession.load(0).state.clone()
    assert describe_changes(before, before) == ["no change (time advanced)"]


def test_describe_close_creates_relock_event() -> None:
    # After the full witness the player stands at the BASE spawn of the last
    # BASE door, which is open and unlocked: a direct close starts a relock event.
    s = DebugSession.load(0)
    s.start_replay()
    s.replay_to_end()
    s.act("close")
    text = "\n".join(s.last_changes)
    assert re.search(r"d_base_\w+ closed", text) and re.search(r"relock event d_base_\w+ created \(3\)", text), text


def test_event_log_follows_the_trajectory() -> None:
    s = DebugSession.load(0)
    s.start_replay()
    s.replay_to_end()
    assert [e.step for e in s.log] == list(range(1, len(s.actions) + 1))
    assert [e.time for e in s.log][-1] == s.state.time
    kinds = {e.kind for e in s.log}
    assert {"success", "move"} <= kinds
    s.undo()  # the log is rebuilt with the shorter trajectory
    assert len(s.log) == len(s.actions) and s.notice == "undo"


def test_classify_changes() -> None:
    assert classify_changes(["no change (time advanced)"]) == "blocked"
    assert classify_changes(["moved (1, 1) -> (1, 2)"]) == "move"
    assert classify_changes(["d_base_white opened"]) == "success"
    assert classify_changes(["key gray -> carried"]) == "success"
    assert classify_changes(["d_base_white closed", "relock event d_base_white created (3)"]) == "state"


# --------------------------------------------------------------------------
# Isolation: debugger reads the simulator, never re-implements it
# --------------------------------------------------------------------------


def test_microworld_never_imports_debugger_or_pygame() -> None:
    for path in (ROOT / "microworld").glob("*.py"):
        src = path.read_text()
        assert not re.search(r"^\s*(import|from)\s+(debugger|pygame)\b", src, re.M), path.name


def test_debugger_does_not_call_rule_functions() -> None:
    for path in (ROOT / "debugger").glob("*.py"):
        src = path.read_text()
        assert not re.search(r"\b(apply_\w+|_select_destination_spawn|_is_solid|validate_invariants)\b", src), path.name


# --------------------------------------------------------------------------
# UI layer (needs pygame; runs headless)
# --------------------------------------------------------------------------

pygame = pytest.importorskip("pygame")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from debugger.app import App, action_for_key, normalize_key, render_to_file  # noqa: E402


def test_key_mapping() -> None:
    assert action_for_key(pygame.K_UP) == "move_up"
    assert action_for_key(pygame.K_RIGHT) == "move_right"
    assert action_for_key(pygame.K_o) == "open"
    assert action_for_key(pygame.K_c) == "close"
    assert action_for_key(pygame.K_u) == "unlock"
    assert action_for_key(pygame.K_2) == PickUpAction("white")
    assert action_for_key(pygame.K_3, pygame.KMOD_LSHIFT) == DropAction("gray")
    assert action_for_key(pygame.K_t) is None  # a command, not a simulator action


def test_app_commands() -> None:
    app = App(DebugSession.load(0))
    app.handle_key(pygame.K_UP)
    assert app.session.actions == ["move_up"]
    app.handle_key(pygame.K_BACKSPACE)
    assert app.session.actions == []
    app.handle_key(pygame.K_RIGHTBRACKET)
    assert app.session.seed == 1
    for key in (pygame.K_g, pygame.K_1, pygame.K_2, pygame.K_RETURN):
        app.handle_key(key)
    assert app.session.seed == 12 and app.session.config == generate_world(12)
    app.handle_key(pygame.K_t)
    app.handle_key(pygame.K_SPACE)
    app.handle_key(pygame.K_SPACE)
    assert app.session.mode == "replay" and app.session.replay_index == 2
    app.handle_key(pygame.K_b)
    assert app.session.replay_index == 1
    app.handle_key(pygame.K_e)
    assert app.session.next_replay_action is None
    app.handle_key(pygame.K_ESCAPE)
    assert not app.running


def test_headless_render_writes_png(tmp_path: pathlib.Path) -> None:
    s = DebugSession.load(0)
    s.start_replay()
    for _ in range(30):
        s.replay_forward()
    s.act("close")  # may create a relock event: the renderer must cope with any state
    out = tmp_path / "frame.png"
    render_to_file(s, str(out))
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n" and out.stat().st_size > 5000


def test_keys_work_in_any_keyboard_layout() -> None:
    # In a Persian layout the physical O key yields the keycode of "خ".
    persian_kh = ord("خ")
    assert normalize_key(persian_kh, pygame.KSCAN_O) == pygame.K_o
    assert action_for_key(normalize_key(persian_kh, pygame.KSCAN_O)) == "open"
    assert action_for_key(normalize_key(ord("۲"), pygame.KSCAN_2)) == PickUpAction("white")
    assert normalize_key(pygame.K_UP, pygame.KSCAN_UP) == pygame.K_UP  # unmapped: unchanged
    assert normalize_key(pygame.K_o, None) == pygame.K_o
