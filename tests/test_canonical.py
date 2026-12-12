"""world-canon-v1: canonical WorldConfig representation and digest."""

from __future__ import annotations

import dataclasses
import json

import pytest

from microworld.canonical import WORLD_CANON_VERSION, canonical_world, canonical_world_bytes, world_digest
from microworld.config import DoorEndpointConfig, WorldConfig
from test_world_validation import _doors, _keys, _walls, _with_door, _with_safe, _with_walls, _world


def _reordered(config: WorldConfig) -> WorldConfig:
    """Same content, every mapping and wall set built in reverse order."""
    return WorldConfig(
        room_width=config.room_width,
        room_height=config.room_height,
        walls_by_room={r: frozenset(sorted(c, reverse=True)) for r, c in reversed(list(config.walls_by_room.items()))},
        doors=dict(reversed(list(config.doors.items()))),
        safes=dict(reversed(list(config.safes.items()))),
        initial_player_room=config.initial_player_room,
        initial_player_pos=config.initial_player_pos,
        initial_key_locations=dict(reversed(list(config.initial_key_locations.items()))),
    )


def test_digest_is_sha256_hex_and_versioned() -> None:
    d = world_digest(_world())
    assert len(d) == 64 and int(d, 16) >= 0
    assert canonical_world(_world())["canon"] == WORLD_CANON_VERSION == "world-canon-v1"


def test_independent_of_insertion_order() -> None:
    config = _world()
    other = _reordered(config)
    assert list(other.doors) != list(config.doors)  # really reordered
    assert canonical_world_bytes(other) == canonical_world_bytes(config)


def test_bytes_are_compact_sorted_json() -> None:
    raw = canonical_world_bytes(_world())
    data = json.loads(raw)
    assert raw == json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    assert [d["door_id"] for d in data["doors"]] == sorted(d["door_id"] for d in data["doors"])
    assert data["walls"]["BASE"] == [[2, 2], [8, 8]]


E = DoorEndpointConfig
ONE_CHANGE = {
    "wall added": dict(walls_by_room=_with_walls("GRAY_ROOM", (6, 6))),
    "wall moved": dict(walls_by_room={**_walls(), "WHITE_ROOM": frozenset({(1, 2)})}),
    "endpoint moved": dict(doors=_with_door("d_black_gray", endpoint_a=E("BLACK_ROOM", (0, 3), "horizontal"))),
    "orientation": dict(doors=_with_door("d_black_gray", endpoint_a=E("BLACK_ROOM", (0, 2), "vertical"))),
    "door state": dict(doors=_with_door("d_base_gray", initial_is_locked=False)),
    "safe moved": dict(safes=_with_safe("s1", pos=(3, 2))),
    "access side": dict(safes=_with_safe("s1", access_side="up")),
    "player moved": dict(initial_player_pos=(5, 6)),
    "keys swapped": dict(initial_key_locations={**_keys(), "black": _keys()["white"], "white": _keys()["black"]}),
    "endpoints swapped": dict(
        doors={**_doors(), "d_base_gray": dataclasses.replace(
            _doors()["d_base_gray"], endpoint_a=_doors()["d_base_gray"].endpoint_b, endpoint_b=_doors()["d_base_gray"].endpoint_a)}
    ),
}


@pytest.mark.parametrize("change", ONE_CHANGE.values(), ids=ONE_CHANGE.keys())
def test_any_single_change_changes_the_digest(change) -> None:  # type: ignore[no-untyped-def]
    assert world_digest(_world(**change)) != world_digest(_world())


def test_does_not_use_repr() -> None:
    assert b"DoorConfig" not in canonical_world_bytes(_world())
    assert b"mappingproxy" not in canonical_world_bytes(_world())
