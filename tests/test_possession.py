from __future__ import annotations

import pytest

from microworld.config import (
    ALL_KEY_COLORS,
    DoorConfig,
    DoorEndpointConfig,
    RoomId,
    SafeConfig,
    WorldConfig,
)
from microworld.env import MicroWorldEnv
from microworld.rules import DropAction, PickUpAction
from microworld.state import KeyLocation, PendingEvent, SafeState, WorldState
from microworld.validation import validate_invariants


def _base_rooms_walls() -> dict[RoomId, frozenset[tuple[int, int]]]:
    return {
        "BASE": frozenset(),
        "WHITE_ROOM": frozenset(),
        "BLACK_ROOM": frozenset(),
        "GRAY_ROOM": frozenset(),
    }


def _make_possession_world(
    *,
    player_room: RoomId = "BASE",
    player_pos: tuple[int, int] = (4, 4),
    doors: dict[str, DoorConfig] | None = None,
    safes: dict[str, SafeConfig] | None = None,
    initial_key_locations: dict[
        str, tuple[str, RoomId | None, tuple[int, int] | None, str | None]
    ]
    | None = None,
) -> tuple[WorldConfig, WorldState]:
    if doors is None:
        doors = {}

    if safes is None:
        safes = {
            "safe_b": SafeConfig(
                safe_id="safe_b",
                room_id="BASE",
                pos=(2, 2),
                access_side="down",  # access cell: (3, 2)
                initial_is_open=True,
            ),
            "safe_a": SafeConfig(
                safe_id="safe_a",
                room_id="BASE",
                pos=(2, 6),
                access_side="down",  # access cell: (3, 6)
                initial_is_open=True,
            ),
            "safe_c": SafeConfig(
                safe_id="safe_c",
                room_id="BASE",
                pos=(6, 6),
                access_side="left",  # access cell: (6, 5)
                initial_is_open=False,
            ),
        }

    if initial_key_locations is None:
        initial_key_locations = {
            "black": ("on_ground", "BASE", (4, 4), None),
            "white": ("on_ground", "BASE", (4, 5), None),
            "gray": ("on_ground", "BASE", (5, 5), None),
        }

    config = WorldConfig(
        room_width=10,
        room_height=10,
        walls_by_room=_base_rooms_walls(),
        doors=doors,
        safes=safes,
        initial_player_room=player_room,
        initial_player_pos=player_pos,
        initial_key_locations=initial_key_locations,  # type: ignore[arg-type]
    )
    state = WorldState.from_config(config)
    return config, state


def _assert_carried(state: WorldState, color: str) -> None:
    loc = state.key_locations[color]  # type: ignore[index]
    assert loc.category == "carried"
    assert loc.room_id is None
    assert loc.pos is None
    assert loc.safe_id is None
    assert color in state.inventory


def _assert_on_ground(
    state: WorldState, color: str, room_id: RoomId, pos: tuple[int, int]
) -> None:
    loc = state.key_locations[color]  # type: ignore[index]
    assert loc.category == "on_ground"
    assert loc.room_id == room_id
    assert loc.pos == pos
    assert loc.safe_id is None
    assert color not in state.inventory


def _assert_inside_safe(state: WorldState, color: str, safe_id: str) -> None:
    loc = state.key_locations[color]  # type: ignore[index]
    assert loc.category == "inside_safe"
    assert loc.safe_id == safe_id
    assert loc.room_id is None
    assert loc.pos is None
    assert color not in state.inventory
    assert state.stored_key_in_safe(safe_id) == color


# ---------------------------------------------------------------------------
# 1. Ground pickup tests
# ---------------------------------------------------------------------------


def test_pickup_ground_same_cell() -> None:
    config, state = _make_possession_world(player_pos=(4, 4))
    env = MicroWorldEnv(config, state)

    result = env.step(PickUpAction("black"))

    assert result.time == 1
    _assert_carried(result, "black")
    _assert_on_ground(result, "white", "BASE", (4, 5))
    _assert_on_ground(result, "gray", "BASE", (5, 5))
    validate_invariants(config, env.state)


@pytest.mark.parametrize(
    "neighbor_pos",
    [
        (3, 4),  # up
        (5, 4),  # down
        (4, 3),  # left
        (4, 5),  # right
    ],
)
def test_pickup_ground_four_cardinal_neighbors(neighbor_pos: tuple[int, int]) -> None:
    config, state = _make_possession_world(
        player_pos=(4, 4),
        initial_key_locations={
            "black": ("on_ground", "BASE", neighbor_pos, None),
            "white": ("on_ground", "BASE", (8, 8), None),
            "gray": ("on_ground", "BASE", (8, 9), None),
        },
    )
    env = MicroWorldEnv(config, state)

    result = env.step(PickUpAction("black"))

    assert result.time == 1
    _assert_carried(result, "black")
    validate_invariants(config, env.state)


def test_pickup_ground_diagonal_fails() -> None:
    config, state = _make_possession_world(player_pos=(4, 4))
    env = MicroWorldEnv(config, state)

    result = env.step(PickUpAction("gray"))

    assert result.time == 1
    _assert_on_ground(result, "gray", "BASE", (5, 5))
    validate_invariants(config, env.state)


def test_pickup_ground_wrong_room_fails() -> None:
    config, state = _make_possession_world(
        player_pos=(4, 4),
        initial_key_locations={
            "black": ("on_ground", "WHITE_ROOM", (4, 4), None),
            "white": ("on_ground", "BASE", (8, 8), None),
            "gray": ("on_ground", "BASE", (8, 9), None),
        },
    )
    env = MicroWorldEnv(config, state)

    result = env.step(PickUpAction("black"))

    assert result.time == 1
    _assert_on_ground(result, "black", "WHITE_ROOM", (4, 4))
    validate_invariants(config, env.state)


# ---------------------------------------------------------------------------
# 2. Safe pickup tests
# ---------------------------------------------------------------------------


def test_pickup_safe_open_and_correct_access_cell() -> None:
    config, state = _make_possession_world(
        player_pos=(3, 6),
        initial_key_locations={
            "black": ("inside_safe", None, None, "safe_a"),
            "white": ("on_ground", "BASE", (8, 8), None),
            "gray": ("on_ground", "BASE", (8, 9), None),
        },
    )
    env = MicroWorldEnv(config, state)

    result = env.step(PickUpAction("black"))

    assert result.time == 1
    assert result.safe_states["safe_a"].is_open is True
    _assert_carried(result, "black")
    validate_invariants(config, env.state)


def test_pickup_safe_closed_fails() -> None:
    config, state = _make_possession_world(
        player_pos=(6, 5),
        initial_key_locations={
            "black": ("inside_safe", None, None, "safe_c"),
            "white": ("on_ground", "BASE", (8, 8), None),
            "gray": ("on_ground", "BASE", (8, 9), None),
        },
    )
    env = MicroWorldEnv(config, state)

    result = env.step(PickUpAction("black"))

    assert result.time == 1
    assert result.safe_states["safe_c"].is_open is False
    _assert_inside_safe(result, "black", "safe_c")
    validate_invariants(config, env.state)


def test_pickup_safe_wrong_access_side_fails() -> None:
    config, state = _make_possession_world(
        player_pos=(2, 5),
        initial_key_locations={
            "black": ("inside_safe", None, None, "safe_a"),
            "white": ("on_ground", "BASE", (8, 8), None),
            "gray": ("on_ground", "BASE", (8, 9), None),
        },
    )
    env = MicroWorldEnv(config, state)

    result = env.step(PickUpAction("black"))

    assert result.time == 1
    _assert_inside_safe(result, "black", "safe_a")
    validate_invariants(config, env.state)


# ---------------------------------------------------------------------------
# 3. Drop tests
# ---------------------------------------------------------------------------


def test_drop_unowned_key_fails_without_changing_location() -> None:
    config, state = _make_possession_world(player_pos=(4, 4))
    env = MicroWorldEnv(config, state)

    result = env.step(DropAction("black"))

    assert result.time == 1
    _assert_on_ground(result, "black", "BASE", (4, 4))
    validate_invariants(config, env.state)


def test_drop_into_open_empty_safe() -> None:
    config, state = _make_possession_world(
        player_pos=(3, 6),
        initial_key_locations={
            "black": ("carried", None, None, None),
            "white": ("on_ground", "BASE", (8, 8), None),
            "gray": ("on_ground", "BASE", (8, 9), None),
        },
    )
    env = MicroWorldEnv(config, state)

    result = env.step(DropAction("black"))

    assert result.time == 1
    assert result.safe_states["safe_a"].is_open is True
    _assert_inside_safe(result, "black", "safe_a")
    validate_invariants(config, env.state)


def test_drop_falls_back_to_ground_when_safe_closed_or_full() -> None:
    config, state = _make_possession_world(
        player_pos=(6, 5),
        initial_key_locations={
            "black": ("carried", None, None, None),
            "white": ("carried", None, None, None),
            "gray": ("on_ground", "BASE", (8, 9), None),
        },
    )
    env = MicroWorldEnv(config, state)

    res1 = env.step(DropAction("black"))
    assert res1.time == 1
    _assert_on_ground(res1, "black", "BASE", (6, 5))

    env.state.player_pos = (3, 6)
    env.state.key_locations["gray"] = KeyLocation(category="inside_safe", safe_id="safe_a")

    res2 = env.step(DropAction("white"))
    assert res2.time == 2
    _assert_on_ground(res2, "white", "BASE", (3, 6))
    _assert_inside_safe(res2, "gray", "safe_a")
    validate_invariants(config, env.state)


def test_drop_selects_smallest_safe_id_among_multiple_eligible_safes() -> None:
    config = WorldConfig(
        room_width=10,
        room_height=10,
        walls_by_room=_base_rooms_walls(),
        doors={},
        safes={
            "safe_2": SafeConfig(
                safe_id="safe_2",
                room_id="BASE",
                pos=(4, 4),
                access_side="up",  # access cell: (3, 4)
                initial_is_open=True,
            ),
            "safe_1": SafeConfig(
                safe_id="safe_1",
                room_id="BASE",
                pos=(2, 4),
                access_side="down",  # access cell: (3, 4)
                initial_is_open=True,
            ),
        },
        initial_player_room="BASE",
        initial_player_pos=(3, 4),
        initial_key_locations={
            "black": ("carried", None, None, None),
            "white": ("on_ground", "BASE", (8, 8), None),
            "gray": ("on_ground", "BASE", (8, 9), None),
        },
    )
    env = MicroWorldEnv.from_config(config)

    result = env.step(DropAction("black"))

    assert result.time == 1
    _assert_inside_safe(result, "black", "safe_1")
    assert result.stored_key_in_safe("safe_2") is None
    validate_invariants(config, env.state)


# ---------------------------------------------------------------------------
# 4. State integrity tests (conservation, events, clone isolation)
# ---------------------------------------------------------------------------


def test_failed_pickup_advances_pending_event_and_locks_on_zero() -> None:
    doors = {
        "door_1": DoorConfig(
            door_id="door_1",
            color="white",
            endpoint_a=DoorEndpointConfig("BASE", (0, 5), "horizontal"),
            endpoint_b=DoorEndpointConfig("WHITE_ROOM", (9, 5), "horizontal"),
            initial_is_open=False,
            initial_is_locked=False,
        )
    }
    config, state = _make_possession_world(player_pos=(4, 4), doors=doors)
    state.pending_events["door_1"] = PendingEvent(countdown=1)
    env = MicroWorldEnv(config, state)

    result = env.step(PickUpAction("gray"))

    assert result.time == 1
    _assert_on_ground(result, "gray", "BASE", (5, 5))
    assert "door_1" not in result.pending_events
    assert result.door_states["door_1"].is_locked is True
    validate_invariants(config, env.state)


def test_key_conservation_and_clone_isolation_across_actions() -> None:
    config, state = _make_possession_world(player_pos=(4, 4))
    env = MicroWorldEnv(config, state)

    out1 = env.step(PickUpAction("white"))
    _assert_carried(out1, "white")

    out1.time = 999
    out1.player_pos = (0, 0)
    out1.key_locations["white"] = KeyLocation(
        category="on_ground", room_id="BASE", pos=(0, 0)
    )

    assert env.state.time == 1
    assert env.state.player_pos == (4, 4)
    _assert_carried(env.state, "white")

    out2 = env.step(DropAction("white"))
    _assert_on_ground(out2, "white", "BASE", (4, 4))
    assert set(out2.key_locations.keys()) == ALL_KEY_COLORS
    assert len(out2.key_locations) == 3
    validate_invariants(config, env.state)