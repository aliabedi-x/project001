"""Door crossing direction (spec §2.4, §4 condition 1).

A move into a door endpoint crosses only when the player stands on an axial
neighbor of that endpoint: left/right for horizontal, above/below for
vertical. From an unrelated side the move fails: no position change, time
still advances, pending events still advance.
"""

from __future__ import annotations

import pytest

from microworld.config import DoorConfig, DoorEndpointConfig, Orientation, RoomId, WorldConfig
from microworld.env import MicroWorldEnv
from microworld.rules import MoveAction
from microworld.state import PendingEvent
from microworld.validation import validate_invariants

Coord = tuple[int, int]
DOOR_POS = (5, 5)  # BASE endpoint of the door under test
OTHER_ROOM_EP = (2, 2)  # WHITE_ROOM endpoint, horizontal -> spawn (2, 3)


def _env(orientation: Orientation, player_pos: Coord, *, with_pending_door: bool = False) -> MicroWorldEnv:
    doors = {
        "d": DoorConfig(
            "d",
            "white",
            DoorEndpointConfig("BASE", DOOR_POS, orientation),
            DoorEndpointConfig("WHITE_ROOM", OTHER_ROOM_EP, "horizontal"),
            initial_is_open=True,
            initial_is_locked=False,
        )
    }
    if with_pending_door:
        doors["d_pending"] = DoorConfig(
            "d_pending",
            "gray",
            DoorEndpointConfig("BLACK_ROOM", (1, 1), "horizontal"),
            DoorEndpointConfig("GRAY_ROOM", (1, 1), "horizontal"),
            initial_is_open=False,
            initial_is_locked=False,
        )
    walls: dict[RoomId, frozenset[Coord]] = {r: frozenset() for r in ("BASE", "WHITE_ROOM", "BLACK_ROOM", "GRAY_ROOM")}  # type: ignore[misc]
    config = WorldConfig(
        room_width=10,
        room_height=10,
        walls_by_room=walls,
        doors=doors,
        safes={},
        initial_player_room="BASE",
        initial_player_pos=player_pos,
        initial_key_locations={c: ("carried", None, None, None) for c in ("black", "white", "gray")},  # type: ignore[misc]
    )
    env = MicroWorldEnv.from_config(config)
    if with_pending_door:
        env.state.pending_events["d_pending"] = PendingEvent(countdown=2)
        validate_invariants(config, env.state)
    return env


# (orientation, player position relative to the door, move that points into the door)
BLOCKED = [
    ("horizontal", "above", (4, 5), "move_down"),
    ("horizontal", "below", (6, 5), "move_up"),
    ("vertical", "left", (5, 4), "move_right"),
    ("vertical", "right", (5, 6), "move_left"),
]
ALLOWED = [
    ("horizontal", "left", (5, 4), "move_right"),
    ("horizontal", "right", (5, 6), "move_left"),
    ("vertical", "above", (4, 5), "move_down"),
    ("vertical", "below", (6, 5), "move_up"),
]


@pytest.mark.parametrize("orientation, side, start, move", BLOCKED, ids=[f"{o}-{s}" for o, s, _, _ in BLOCKED])
def test_non_axial_entry_is_blocked(orientation: Orientation, side: str, start: Coord, move: MoveAction) -> None:
    env = _env(orientation, start)
    initial_room, initial_pos, initial_time = env.state.player_room, env.state.player_pos, env.state.time

    result = env.step(move)

    assert result.player_room == initial_room
    assert result.player_pos == initial_pos
    assert result.time == initial_time + 1
    assert result.door_states["d"].is_open  # the door itself is untouched


@pytest.mark.parametrize("orientation, side, start, move", ALLOWED, ids=[f"{o}-{s}" for o, s, _, _ in ALLOWED])
def test_axial_entry_crosses(orientation: Orientation, side: str, start: Coord, move: MoveAction) -> None:
    env = _env(orientation, start)

    result = env.step(move)

    assert result.player_room == "WHITE_ROOM"
    assert result.player_pos == (2, 3)  # spawn of the horizontal WHITE_ROOM endpoint: right first
    assert result.time == 1


def test_failed_non_axial_entry_still_advances_pending_event() -> None:
    env = _env("horizontal", (4, 5), with_pending_door=True)

    result = env.step("move_down")  # blocked: player is above a horizontal door

    assert result.player_pos == (4, 5) and result.player_room == "BASE"
    assert result.pending_events["d_pending"].countdown == 1


def test_failed_non_axial_entry_can_trigger_due_relock() -> None:
    env = _env("vertical", (5, 4), with_pending_door=True)
    env.state.pending_events["d_pending"] = PendingEvent(countdown=1)

    result = env.step("move_right")  # blocked: player is left of a vertical door

    assert result.player_pos == (5, 4)
    assert "d_pending" not in result.pending_events
    assert result.door_states["d_pending"].is_locked


def test_non_axial_side_is_still_ordinary_floor_movement_elsewhere() -> None:
    # Being next to a door from the side does not block moving away from it.
    env = _env("horizontal", (4, 5))
    assert env.step("move_up").player_pos == (3, 5)
