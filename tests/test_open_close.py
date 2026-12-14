"""open / close: direct effects, R-remote and R-delayed (§3.1, §3.4, §5, §6, §7).

Fixture geometry (all in BASE unless noted), player at (4, 5):

    slot "W": horizontal door at (4, 4)   -> accessible (player is its right neighbor)
    slot "E": horizontal door at (4, 6)   -> accessible (player is its left neighbor)
    safe_n  : (3, 5), access "down"       -> accessible
    safe_s  : (5, 5), access "up"         -> accessible
    safe_far: (0, 0), access "down"       -> NOT accessible

Remote doors (slot None) live between WHITE_ROOM and BLACK_ROOM, so they are
never accessible from the player's position and change only through R-remote.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass

import pytest

from microworld.config import (
    DoorConfig,
    DoorEndpointConfig,
    KeyColor,
    RoomId,
    SafeConfig,
    WorldConfig,
)
from microworld.env import MicroWorldEnv
from microworld.rules import apply_open_close
from microworld.state import PendingEvent, WorldState
from microworld.validation import validate_invariants

PLAYER_POS = (4, 5)
SLOT_POS = {"W": (4, 4), "E": (4, 6)}
ALL_COLORS: tuple[KeyColor, ...] = ("black", "white", "gray")


@dataclass(frozen=True)
class DoorSpec:
    door_id: str
    color: KeyColor
    slot: str | None = None  # "W", "E" or None (remote)
    is_open: bool = False
    is_locked: bool = False


def _door_config(spec: DoorSpec, row: int) -> DoorConfig:
    if spec.slot is not None:
        ep_a = DoorEndpointConfig("BASE", SLOT_POS[spec.slot], "horizontal")
        ep_b = DoorEndpointConfig("GRAY_ROOM", (row, 9), "horizontal")
    else:
        ep_a = DoorEndpointConfig("WHITE_ROOM", (row, 0), "horizontal")
        ep_b = DoorEndpointConfig("BLACK_ROOM", (row, 0), "horizontal")
    return DoorConfig(
        door_id=spec.door_id,
        color=spec.color,
        endpoint_a=ep_a,
        endpoint_b=ep_b,
        initial_is_open=spec.is_open,
        initial_is_locked=spec.is_locked,
    )


def _safe_configs(near_open: bool, far_open: bool) -> list[SafeConfig]:
    return [
        SafeConfig("safe_n", "BASE", (3, 5), "down", initial_is_open=near_open),
        SafeConfig("safe_s", "BASE", (5, 5), "up", initial_is_open=near_open),
        SafeConfig("safe_far", "BASE", (0, 0), "down", initial_is_open=far_open),
    ]


def _make_env(
    door_specs: list[DoorSpec],
    *,
    near_safes_open: bool = False,
    far_safe_open: bool = False,
    events: dict[str, int] | None = None,
    reverse_order: bool = False,
) -> MicroWorldEnv:
    # Endpoint rows depend on door_id, not list position, so reordering the
    # specs yields the same geometry with a different dict insertion order.
    rows = {s.door_id: i + 1 for i, s in enumerate(sorted(door_specs, key=lambda s: s.door_id))}
    doors = [_door_config(s, rows[s.door_id]) for s in door_specs]
    safes = _safe_configs(near_safes_open, far_safe_open)
    if reverse_order:
        doors.reverse()
        safes.reverse()

    walls: dict[RoomId, frozenset[tuple[int, int]]] = {
        "BASE": frozenset(),
        "WHITE_ROOM": frozenset(),
        "BLACK_ROOM": frozenset(),
        "GRAY_ROOM": frozenset(),
    }
    config = WorldConfig(
        room_width=10,
        room_height=10,
        walls_by_room=walls,
        doors={d.door_id: d for d in doors},
        safes={s.safe_id: s for s in safes},
        initial_player_room="BASE",
        initial_player_pos=PLAYER_POS,
        initial_key_locations={  # type: ignore[arg-type]
            "black": ("on_ground", "BASE", (9, 9), None),
            "white": ("on_ground", "BASE", (9, 8), None),
            "gray": ("on_ground", "BASE", (8, 9), None),
        },
    )
    env = MicroWorldEnv.from_config(config)
    for door_id, countdown in (events or {}).items():
        env.state.pending_events[door_id] = PendingEvent(countdown=countdown)
    validate_invariants(config, env.state)
    return env


def _countdowns(state: WorldState) -> dict[str, int]:
    return {door_id: ev.countdown for door_id, ev in state.pending_events.items()}


def _door(state: WorldState, door_id: str) -> tuple[bool, bool]:
    """(is_open, is_locked)"""
    d = state.door_states[door_id]
    return d.is_open, d.is_locked


OPEN = (True, False)
CLOSED_UNLOCKED = (False, False)
CLOSED_LOCKED = (False, True)


# --------------------------------------------------------------------------
# Direct multi-target open/close on doors and safes
# --------------------------------------------------------------------------


def test_open_affects_every_accessible_door_and_safe() -> None:
    env = _make_env([DoorSpec("d_w", "white", "W"), DoorSpec("d_e", "gray", "E")])

    s = env.step("open")

    assert _door(s, "d_w") == OPEN
    assert _door(s, "d_e") == OPEN
    assert s.safe_states["safe_n"].is_open
    assert s.safe_states["safe_s"].is_open
    assert not s.safe_states["safe_far"].is_open  # wrong position: no access
    assert s.pending_events == {}
    assert s.time == 1


def test_close_affects_every_accessible_door_and_safe() -> None:
    env = _make_env(
        [DoorSpec("d_w", "white", "W", is_open=True), DoorSpec("d_e", "gray", "E", is_open=True)],
        near_safes_open=True,
        far_safe_open=True,
    )

    s = env.step("close")

    assert _door(s, "d_w") == CLOSED_UNLOCKED
    assert _door(s, "d_e") == CLOSED_UNLOCKED
    assert not s.safe_states["safe_n"].is_open
    assert not s.safe_states["safe_s"].is_open
    assert s.safe_states["safe_far"].is_open
    assert _countdowns(s) == {"d_w": 3, "d_e": 3}  # safes never create events


def test_failed_target_does_not_block_other_targets() -> None:
    env = _make_env(
        [DoorSpec("d_w", "white", "W", is_locked=True), DoorSpec("d_e", "gray", "E")]
    )

    s = env.step("open")

    assert _door(s, "d_w") == CLOSED_LOCKED
    assert _door(s, "d_e") == OPEN
    assert s.safe_states["safe_n"].is_open


def test_open_on_locked_door_only_advances_time() -> None:
    env = _make_env([DoorSpec("d_w", "white", "W", is_locked=True)], near_safes_open=True)
    before = env.state.clone()

    s = env.step("open")

    assert s.time == before.time + 1
    assert s.door_states == before.door_states
    assert s.safe_states == before.safe_states


def test_apply_open_close_reports_only_real_changes() -> None:
    env = _make_env(
        [
            DoorSpec("d_w", "white", "W", is_open=True),  # no-op for open
            DoorSpec("d_e", "gray", "E"),  # will open
            DoorSpec("d_r", "gray"),  # remote: not a direct target
        ]
    )
    state = env.state.clone()

    effects = apply_open_close(env.config, state, "open")

    assert effects.opened_doors == {"d_e"}
    assert effects.closed_doors == frozenset()
    assert effects.opened_safes == {"safe_n", "safe_s"}
    assert effects.closed_safes == frozenset()
    assert not state.door_states["d_r"].is_open  # direct phase never syncs


# --------------------------------------------------------------------------
# No-op without remote propagation
# --------------------------------------------------------------------------


def test_noop_open_does_not_propagate() -> None:
    env = _make_env([DoorSpec("d_w", "white", "W", is_open=True), DoorSpec("d_r", "white")])

    s = env.step("open")

    assert _door(s, "d_w") == OPEN
    assert _door(s, "d_r") == CLOSED_UNLOCKED


def test_noop_close_does_not_propagate_or_create_event() -> None:
    env = _make_env([DoorSpec("d_w", "gray", "W"), DoorSpec("d_r", "gray", is_open=True)])

    s = env.step("close")

    assert _door(s, "d_w") == CLOSED_UNLOCKED
    assert _door(s, "d_r") == OPEN
    assert s.pending_events == {}


def test_noop_target_beside_successful_target_propagates_only_successful_color() -> None:
    env = _make_env(
        [
            DoorSpec("d_w", "gray", "W", is_open=True),  # no-op
            DoorSpec("d_e", "white", "E"),  # succeeds
            DoorSpec("d_r_gray", "gray"),
            DoorSpec("d_r_white", "white"),
        ]
    )

    s = env.step("open")

    assert _door(s, "d_r_white") == OPEN
    assert _door(s, "d_r_gray") == CLOSED_UNLOCKED


# --------------------------------------------------------------------------
# Remote synchronization for all three colors
# --------------------------------------------------------------------------


def _other_color(color: KeyColor) -> KeyColor:
    return next(c for c in ALL_COLORS if c != color)


@pytest.mark.parametrize("color", ALL_COLORS)
def test_remote_open_sync_per_color(color: KeyColor) -> None:
    other = _other_color(color)
    env = _make_env(
        [
            DoorSpec("d_direct", color, "W"),
            DoorSpec("d_same", color),
            DoorSpec("d_same_locked", color, is_locked=True),
            DoorSpec("d_other", other),
        ]
    )

    s = env.step("open")

    assert _door(s, "d_direct") == OPEN
    assert _door(s, "d_same") == OPEN
    assert _door(s, "d_same_locked") == CLOSED_LOCKED  # locked doors are exempt
    assert _door(s, "d_other") == CLOSED_UNLOCKED


@pytest.mark.parametrize("color", ALL_COLORS)
def test_remote_close_sync_per_color(color: KeyColor) -> None:
    other = _other_color(color)
    env = _make_env(
        [
            DoorSpec("d_direct", color, "W", is_open=True),
            DoorSpec("d_same", color, is_open=True),
            DoorSpec("d_same_locked", color, is_locked=True),
            DoorSpec("d_other", other, is_open=True),
        ]
    )

    s = env.step("close")

    assert _door(s, "d_direct") == CLOSED_UNLOCKED
    assert _door(s, "d_same") == CLOSED_UNLOCKED
    assert _door(s, "d_same_locked") == CLOSED_LOCKED
    assert _door(s, "d_other") == OPEN
    assert _countdowns(s) == {"d_direct": 3}


def test_two_directly_changed_colors_both_propagate() -> None:
    env = _make_env(
        [
            DoorSpec("d_w", "white", "W"),
            DoorSpec("d_e", "black", "E"),
            DoorSpec("d_r_white", "white"),
            DoorSpec("d_r_black", "black"),
            DoorSpec("d_r_gray", "gray"),
        ]
    )

    s = env.step("open")

    assert _door(s, "d_r_white") == OPEN
    assert _door(s, "d_r_black") == OPEN
    assert _door(s, "d_r_gray") == CLOSED_UNLOCKED


# --------------------------------------------------------------------------
# Direct close: exact countdown 3 and relock timing
# --------------------------------------------------------------------------


def test_direct_close_relocks_on_third_subsequent_action() -> None:
    env = _make_env([DoorSpec("d_w", "white", "W", is_open=True)])

    s = env.step("close")
    assert _door(s, "d_w") == CLOSED_UNLOCKED
    assert _countdowns(s) == {"d_w": 3}

    # "unlock" without keys is a failed action: it must still advance events.
    s = env.step("unlock")
    assert _countdowns(s) == {"d_w": 2}
    s = env.step("move_left")  # blocked by the closed door
    assert _countdowns(s) == {"d_w": 1}
    assert _door(s, "d_w") == CLOSED_UNLOCKED

    s = env.step("unlock")
    assert _door(s, "d_w") == CLOSED_LOCKED
    assert s.pending_events == {}


def test_noop_close_advances_existing_countdown_without_reset() -> None:
    env = _make_env([DoorSpec("d_w", "white", "W")], events={"d_w": 2})

    s = env.step("close")

    assert _countdowns(s) == {"d_w": 1}


def test_reopen_and_close_creates_fresh_countdown() -> None:
    env = _make_env([DoorSpec("d_w", "white", "W")], events={"d_w": 1})
    env.step("open")

    s = env.step("close")

    assert _countdowns(s) == {"d_w": 3}


# --------------------------------------------------------------------------
# Remote-only close creates no new event
# --------------------------------------------------------------------------


def test_two_direct_closes_and_one_remote_close() -> None:
    env = _make_env(
        [
            DoorSpec("d_w", "gray", "W", is_open=True),
            DoorSpec("d_e", "gray", "E", is_open=True),
            DoorSpec("d_r", "gray", is_open=True),
        ]
    )

    s = env.step("close")

    assert _door(s, "d_r") == CLOSED_UNLOCKED
    assert _countdowns(s) == {"d_w": 3, "d_e": 3}


def test_remote_close_of_already_closed_door_keeps_and_advances_its_event() -> None:
    env = _make_env(
        [DoorSpec("d_w", "gray", "W", is_open=True), DoorSpec("d_r", "gray")],
        events={"d_r": 2},
    )

    s = env.step("close")

    assert _countdowns(s) == {"d_w": 3, "d_r": 1}


# --------------------------------------------------------------------------
# Cancellation by direct or remote opening
# --------------------------------------------------------------------------


def test_direct_open_cancels_pending_event() -> None:
    env = _make_env([DoorSpec("d_w", "white", "W")], events={"d_w": 2})

    s = env.step("open")

    assert _door(s, "d_w") == OPEN
    assert s.pending_events == {}


def test_remote_open_cancels_pending_event() -> None:
    env = _make_env(
        [DoorSpec("d_w", "white", "W"), DoorSpec("d_r", "white")],
        events={"d_r": 2},
    )

    s = env.step("open")

    assert _door(s, "d_r") == OPEN
    assert s.pending_events == {}


def test_remote_open_cancels_only_doors_it_opens() -> None:
    env = _make_env(
        [DoorSpec("d_w", "white", "W"), DoorSpec("d_r", "white"), DoorSpec("d_g", "gray")],
        events={"d_r": 2, "d_g": 2},
    )

    s = env.step("open")

    assert _countdowns(s) == {"d_g": 1}


# --------------------------------------------------------------------------
# Same-step cancellation at countdown 1
# --------------------------------------------------------------------------


def test_countdown_one_without_opening_relocks() -> None:
    """Control case for the two tests below."""
    env = _make_env([DoorSpec("d_w", "white", "W")], events={"d_w": 1})

    s = env.step("unlock")

    assert _door(s, "d_w") == CLOSED_LOCKED
    assert s.pending_events == {}


def test_direct_open_at_countdown_one_prevents_relock() -> None:
    env = _make_env([DoorSpec("d_w", "white", "W")], events={"d_w": 1})

    s = env.step("open")

    assert _door(s, "d_w") == OPEN
    assert s.pending_events == {}


def test_remote_open_at_countdown_one_prevents_relock() -> None:
    env = _make_env(
        [DoorSpec("d_w", "white", "W"), DoorSpec("d_r", "white")],
        events={"d_r": 1},
    )

    s = env.step("open")

    assert _door(s, "d_r") == OPEN
    assert s.pending_events == {}


# --------------------------------------------------------------------------
# Independence from dictionary / iteration order
# --------------------------------------------------------------------------

ORDER_SPECS = [
    DoorSpec("d_w", "gray", "W", is_open=True),
    DoorSpec("d_e", "white", "E", is_open=True),
    DoorSpec("d_r_gray", "gray", is_open=True),
    DoorSpec("d_r_white", "white"),
]
ORDER_EVENTS = {"d_r_white": 2}
ORDER_ACTIONS = ["close", "unlock", "open", "close", "unlock", "unlock", "unlock"]


def _run(specs: list[DoorSpec], reverse_order: bool = False) -> list[WorldState]:
    env = _make_env(
        specs, near_safes_open=True, events=ORDER_EVENTS, reverse_order=reverse_order
    )
    return [env.step(a) for a in ORDER_ACTIONS]


def test_results_independent_of_door_and_safe_dict_order() -> None:
    reference = _run(ORDER_SPECS)

    for perm in itertools.permutations(ORDER_SPECS):
        for reverse_order in (False, True):
            assert _run(list(perm), reverse_order) == reference


def test_order_reference_trajectory_is_meaningful() -> None:
    """Guard: the order test above must actually exercise remote and delayed rules."""
    states = _run(ORDER_SPECS)

    after_close = states[0]
    assert _door(after_close, "d_r_gray") == CLOSED_UNLOCKED  # remote close
    assert _countdowns(after_close) == {"d_w": 3, "d_e": 3, "d_r_white": 1}

    after_open = states[2]
    assert _door(after_open, "d_r_gray") == OPEN  # remote open
    assert after_open.pending_events == {}

    final = states[-1]
    assert _door(final, "d_w") == CLOSED_LOCKED
    assert _door(final, "d_e") == CLOSED_LOCKED
    assert _door(final, "d_r_gray") == CLOSED_UNLOCKED  # remote-only close: never relocks
