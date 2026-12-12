"""validate_world_config(): strict full-world contract (spec §2, §4, §8.1, §10 item 13).

Every negative test starts from one valid reference world and breaks exactly
one thing, then checks that the matching violation is reported.

Reference world (local coordinates; every room is 10x10):

    BASE        doors: white (0,5) H, black (5,0) V, gray (9,5) H
                safes: s1 (3,3) down -> (4,3), s2 (3,7) down -> (4,7), s3 (7,5) up -> (6,5)
                walls: (2,2), (8,8); player (5,5)
    WHITE_ROOM  doors: white (9,5) H, gray->GRAY (5,9) V; wall (1,1)
    BLACK_ROOM  doors: black (5,9) V, gray->GRAY (0,2) H; wall (8,8)
    GRAY_ROOM   doors: gray->BASE (0,5) H, gray->WHITE (5,0) V, gray->BLACK (9,2) H; wall (4,4)
"""

from __future__ import annotations

import dataclasses

import pytest

from microworld.config import DoorConfig, DoorEndpointConfig, RoomId, SafeConfig, WorldConfig
from microworld.env import MicroWorldEnv
from microworld.reachability import endpoint_access_cells
from microworld.rules import _select_destination_spawn
from microworld.validation import WorldConfigError, validate_invariants, validate_world_config

Coord = tuple[int, int]
E = DoorEndpointConfig


def _doors() -> dict[str, DoorConfig]:
    ds = [
        DoorConfig("d_base_white", "white", E("BASE", (0, 5), "horizontal"), E("WHITE_ROOM", (9, 5), "horizontal")),
        DoorConfig("d_base_black", "black", E("BASE", (5, 0), "vertical"), E("BLACK_ROOM", (5, 9), "vertical")),
        DoorConfig("d_base_gray", "gray", E("BASE", (9, 5), "horizontal"), E("GRAY_ROOM", (0, 5), "horizontal")),
        DoorConfig("d_white_gray", "gray", E("WHITE_ROOM", (5, 9), "vertical"), E("GRAY_ROOM", (5, 0), "vertical")),
        DoorConfig("d_black_gray", "gray", E("BLACK_ROOM", (0, 2), "horizontal"), E("GRAY_ROOM", (9, 2), "horizontal")),
    ]
    return {d.door_id: d for d in ds}


def _safes() -> dict[str, SafeConfig]:
    ss = [
        SafeConfig("s1", "BASE", (3, 3), "down", initial_stored_key="black"),
        SafeConfig("s2", "BASE", (3, 7), "down", initial_stored_key="white"),
        SafeConfig("s3", "BASE", (7, 5), "up", initial_stored_key="gray"),
    ]
    return {s.safe_id: s for s in ss}


def _walls() -> dict[RoomId, frozenset[Coord]]:
    return {
        "BASE": frozenset({(2, 2), (8, 8)}),
        "WHITE_ROOM": frozenset({(1, 1)}),
        "BLACK_ROOM": frozenset({(8, 8)}),
        "GRAY_ROOM": frozenset({(4, 4)}),
    }


def _keys() -> dict:  # type: ignore[type-arg]
    return {
        "black": ("inside_safe", None, None, "s1"),
        "white": ("inside_safe", None, None, "s2"),
        "gray": ("inside_safe", None, None, "s3"),
    }


def _world(**overrides) -> WorldConfig:  # type: ignore[no-untyped-def]
    fields = dict(
        room_width=10,
        room_height=10,
        walls_by_room=_walls(),
        doors=_doors(),
        safes=_safes(),
        initial_player_room="BASE",
        initial_player_pos=(5, 5),
        initial_key_locations=_keys(),
    )
    fields.update(overrides)
    return WorldConfig(**fields)  # type: ignore[arg-type]


def _violations(config: WorldConfig) -> list[str]:
    with pytest.raises(WorldConfigError) as exc:
        validate_world_config(config)
    return exc.value.violations


def _assert_rejected(config: WorldConfig, fragment: str) -> None:
    violations = _violations(config)
    assert any(fragment in v for v in violations), violations


def _with_door(door_id: str, **changes) -> dict[str, DoorConfig]:  # type: ignore[no-untyped-def]
    doors = _doors()
    doors[door_id] = dataclasses.replace(doors[door_id], **changes)
    return doors


def _with_safe(safe_id: str, **changes) -> dict[str, SafeConfig]:  # type: ignore[no-untyped-def]
    safes = _safes()
    safes[safe_id] = dataclasses.replace(safes[safe_id], **changes)
    return safes


def _with_walls(room: RoomId, *extra: Coord) -> dict[RoomId, frozenset[Coord]]:
    walls = _walls()
    walls[room] = walls[room] | set(extra)
    return walls


# --------------------------------------------------------------------------
# The reference world is valid
# --------------------------------------------------------------------------


def test_reference_world_is_valid() -> None:
    config = _world()
    validate_world_config(config)
    env = MicroWorldEnv.from_config(config)  # also satisfies the state invariants
    validate_invariants(config, env.state)


def test_error_is_value_error_and_collects_all_violations() -> None:
    config = _world(room_width=9, initial_player_room="GRAY_ROOM")
    violations = _violations(config)
    assert len(violations) >= 2
    assert issubclass(WorldConfigError, ValueError)


# --------------------------------------------------------------------------
# A. Rooms and dimensions
# --------------------------------------------------------------------------


def test_rejects_wrong_dimensions() -> None:
    _assert_rejected(_world(room_height=12), "rooms must be 10x10")


def test_rejects_missing_room() -> None:
    walls = _walls()
    del walls["BLACK_ROOM"]
    _assert_rejected(_world(walls_by_room=walls), "walls_by_room must have exactly the rooms")


def test_rejects_wall_out_of_bounds() -> None:
    _assert_rejected(_world(walls_by_room=_with_walls("BASE", (10, 0))), "out of bounds")


# --------------------------------------------------------------------------
# B. Five logical doors with the fixed graph and colors
# --------------------------------------------------------------------------


def test_rejects_missing_door() -> None:
    doors = _doors()
    del doors["d_black_gray"]
    _assert_rejected(_world(doors=doors), "expected exactly 5 logical doors")
    _assert_rejected(_world(doors=doors), "door graph missing: BLACK_ROOM-GRAY_ROOM (gray)")


def test_rejects_wrong_color() -> None:
    doors = _with_door("d_base_white", color="gray")
    _assert_rejected(_world(doors=doors), "door graph missing: BASE-WHITE_ROOM (white)")
    _assert_rejected(_world(doors=doors), "door graph unexpected: BASE-WHITE_ROOM (gray)")


def test_rejects_white_black_connection() -> None:
    doors = _with_door("d_black_gray", endpoint_b=E("WHITE_ROOM", (0, 2), "horizontal"))
    _assert_rejected(_world(doors=doors), "door graph unexpected: BLACK_ROOM-WHITE_ROOM (gray)")


def test_rejects_internal_door() -> None:
    doors = _with_door("d_black_gray", endpoint_b=E("BLACK_ROOM", (9, 2), "horizontal"))
    _assert_rejected(_world(doors=doors), "no internal doors")


def test_rejects_duplicate_connection_even_with_five_doors() -> None:
    doors = _with_door(
        "d_black_gray",
        endpoint_a=E("WHITE_ROOM", (0, 7), "horizontal"),
        endpoint_b=E("GRAY_ROOM", (9, 7), "horizontal"),
    )
    _assert_rejected(_world(doors=doors), "door graph missing: BLACK_ROOM-GRAY_ROOM (gray)")


def test_rejects_mismatched_door_key() -> None:
    doors = _doors()
    doors["other_key"] = doors.pop("d_base_gray")
    _assert_rejected(_world(doors=doors), "does not match door_id")


def test_rejects_bad_orientation() -> None:
    doors = _with_door("d_base_gray", endpoint_a=E("BASE", (9, 5), "diagonal"))  # type: ignore[arg-type]
    _assert_rejected(_world(doors=doors), "invalid orientation")


def test_endpoint_coordinates_need_not_match_across_rooms() -> None:
    # Already true in the reference world (e.g. BASE (0,5) vs WHITE_ROOM (9,5)); make it explicit.
    d = _doors()["d_base_white"]
    assert d.endpoint_a.pos != d.endpoint_b.pos
    validate_world_config(_world())


# --------------------------------------------------------------------------
# C. Exactly three safes, all in BASE
# --------------------------------------------------------------------------


def test_rejects_wrong_safe_count() -> None:
    safes = _safes()
    safes["s4"] = SafeConfig("s4", "BASE", (1, 8), "down")
    _assert_rejected(_world(safes=safes), "expected exactly 3 safes")


def test_rejects_safe_outside_base() -> None:
    _assert_rejected(_world(safes=_with_safe("s3", room_id="GRAY_ROOM")), "must be in BASE")


def test_rejects_bad_access_side() -> None:
    _assert_rejected(_world(safes=_with_safe("s1", access_side="north")), "invalid access side")


# --------------------------------------------------------------------------
# D. Solid overlaps (walls, door endpoints, safes)
# --------------------------------------------------------------------------


def test_rejects_two_endpoints_in_one_cell() -> None:
    doors = _with_door("d_base_gray", endpoint_a=E("BASE", (0, 5), "horizontal"))  # same as white's
    _assert_rejected(_world(doors=doors), "overlap in BASE at (0, 5)")


def test_rejects_two_safes_in_one_cell() -> None:
    _assert_rejected(_world(safes=_with_safe("s2", pos=(3, 3))), "overlap in BASE at (3, 3)")


def test_rejects_safe_on_door() -> None:
    _assert_rejected(_world(safes=_with_safe("s1", pos=(5, 0), access_side="right")), "overlap in BASE at (5, 0)")


def test_rejects_safe_on_wall() -> None:
    _assert_rejected(_world(safes=_with_safe("s1", pos=(2, 2))), "overlap in BASE at (2, 2)")


def test_rejects_wall_on_door_endpoint() -> None:
    _assert_rejected(_world(walls_by_room=_with_walls("GRAY_ROOM", (5, 0))), "overlap in GRAY_ROOM at (5, 0)")


def test_same_coordinates_in_different_rooms_are_not_an_overlap() -> None:
    # BASE has wall (8,8) and BLACK_ROOM has wall (8,8) in the reference world.
    validate_world_config(_world(walls_by_room=_with_walls("WHITE_ROOM", (3, 3))))  # (3,3) is a BASE safe


# --------------------------------------------------------------------------
# E. Door access / destination spawn cells
# --------------------------------------------------------------------------


def test_rejects_endpoint_with_both_axial_neighbors_blocked() -> None:
    walls = _with_walls("GRAY_ROOM", (4, 0), (6, 0))  # vertical endpoint (5,0): above and below
    _assert_rejected(_world(walls_by_room=walls), "d_white_gray endpoint_b in GRAY_ROOM at (5, 0): no valid axial")


def test_rejects_boundary_endpoint_whose_only_neighbor_is_blocked() -> None:
    # BASE white door (0,5) horizontal; move it to the corner (0,0): left is out of
    # bounds, so the right neighbor (0,1) is the only candidate.
    doors = _with_door("d_base_white", endpoint_a=E("BASE", (0, 0), "horizontal"))
    validate_world_config(_world(doors=doors))  # one valid neighbor is enough
    _assert_rejected(_world(doors=doors, walls_by_room=_with_walls("BASE", (0, 1))), "no valid axial")


def test_side_neighbors_do_not_count_as_access() -> None:
    # Horizontal endpoint (9,5) in BASE: block left and right; the free cell above
    # (8,5) is not on the orientation axis and must not rescue it.
    walls = _with_walls("BASE", (9, 4), (9, 6))
    _assert_rejected(_world(walls_by_room=walls), "d_base_gray endpoint_a in BASE at (9, 5): no valid axial")


def test_safe_or_door_also_blocks_axial_access() -> None:
    # White endpoint made vertical at (0,5): its axis is (-1,5), out of bounds, and
    # (1,5), now occupied by safe s1. Non-wall solids block access too.
    safes = _with_safe("s1", pos=(1, 5), access_side="down")
    doors = _with_door("d_base_white", endpoint_a=E("BASE", (0, 5), "vertical"))
    _assert_rejected(_world(doors=doors, safes=safes), "d_base_white endpoint_a in BASE at (0, 5): no valid axial")


# --------------------------------------------------------------------------
# F. Safe access cells
# --------------------------------------------------------------------------


def test_rejects_safe_access_cell_out_of_bounds() -> None:
    _assert_rejected(_world(safes=_with_safe("s1", pos=(0, 2), access_side="up")), "access cell (-1, 2)")


def test_rejects_safe_access_cell_on_wall() -> None:
    _assert_rejected(_world(walls_by_room=_with_walls("BASE", (4, 3))), "safe s1: access cell (4, 3)")


def test_rejects_safe_access_cell_on_another_safe() -> None:
    safes = _with_safe("s2", pos=(4, 3), access_side="down")  # sits on s1's access cell
    _assert_rejected(_world(safes=safes), "safe s1: access cell (4, 3)")


# --------------------------------------------------------------------------
# G. Initial state (§8.1)
# --------------------------------------------------------------------------


def test_rejects_door_starting_unlocked_or_open() -> None:
    _assert_rejected(_world(doors=_with_door("d_base_gray", initial_is_locked=False)), "must start closed and locked")


def test_rejects_safe_starting_open() -> None:
    _assert_rejected(_world(safes=_with_safe("s2", initial_is_open=True)), "safe s2 must start closed")


def test_rejects_player_outside_base() -> None:
    _assert_rejected(_world(initial_player_room="WHITE_ROOM"), "player must start in BASE")


@pytest.mark.parametrize("pos", [(2, 2), (3, 3), (0, 5), (10, 5)], ids=["wall", "safe", "door", "oob"])
def test_rejects_player_on_non_traversable_cell(pos: Coord) -> None:
    _assert_rejected(_world(initial_player_pos=pos), "is not a traversable BASE cell")


def test_rejects_key_on_ground_or_carried() -> None:
    keys = _keys()
    keys["gray"] = ("on_ground", "BASE", (1, 1), None)
    _assert_rejected(_world(initial_key_locations=keys), "key gray must start inside a safe")
    keys["gray"] = ("carried", None, None, None)
    _assert_rejected(_world(initial_key_locations=keys), "key gray must start inside a safe")


def test_rejects_two_keys_in_one_safe() -> None:
    keys = _keys()
    keys["white"] = ("inside_safe", None, None, "s1")
    violations = _violations(_world(initial_key_locations=keys))
    assert any("safe s1 must start with exactly one key" in v for v in violations)
    assert any("safe s2 must start with exactly one key" in v for v in violations)


def test_rejects_unknown_safe_reference() -> None:
    keys = _keys()
    keys["black"] = ("inside_safe", None, None, "s9")
    _assert_rejected(_world(initial_key_locations=keys), "unknown safe 's9'")


def test_rejects_initial_stored_key_disagreeing_with_key_locations() -> None:
    _assert_rejected(_world(safes=_with_safe("s1", initial_stored_key="gray")), "disagrees with initial_key_locations")


def test_initial_stored_key_may_be_omitted() -> None:
    safes = {sid: dataclasses.replace(s, initial_stored_key=None) for sid, s in _safes().items()}
    validate_world_config(_world(safes=safes))


# --------------------------------------------------------------------------
# H. Geometric reachability (§8.3): structurally valid, geometrically broken
# --------------------------------------------------------------------------

def test_reference_world_spawn_is_always_an_own_access_cell() -> None:
    # Why "return through the same endpoint" needs no separate check.
    config = _world()
    for d in config.doors.values():
        for ep in (d.endpoint_a, d.endpoint_b):
            assert _select_destination_spawn(config, ep) in endpoint_access_cells(config, ep)


def test_rejects_safe_access_cell_sealed_off_from_start() -> None:
    # s1 at (3,3) has access (4,3); wall it in on the other three sides.
    walls = _with_walls("BASE", (4, 2), (4, 4), (5, 3))
    _assert_rejected(_world(walls_by_room=walls), "safe s1: access cell (4, 3) is not reachable from the player start")


def test_rejects_base_door_unreachable_from_start() -> None:
    # Column c=1 of walls cuts off column 0, where the black door's access cells are.
    walls = _with_walls("BASE", *[(r, 1) for r in range(10)])
    violations = _violations(_world(walls_by_room=walls))
    assert any("door d_base_black endpoint_a in BASE: no access cell reachable from the player start" in v for v in violations)
    # ...and entering BASE through that door you could not reach the other BASE doors.
    assert any(v.startswith("BASE: from spawn (4, 0) of door d_base_black") for v in violations)


def test_rejects_room_split_between_its_doors() -> None:
    # WHITE_ROOM: white door at (9,5) (spawn (9,6)) and gray door at (5,9) (access (4,9)/(6,9)).
    # A full wall row 7 separates them. Every structural check (A–G) still passes.
    walls = _with_walls("WHITE_ROOM", *[(7, c) for c in range(10)])
    violations = _violations(_world(walls_by_room=walls))
    assert any("WHITE_ROOM: from spawn (9, 6) of door d_base_white" in v and "d_white_gray" in v for v in violations)
    assert any("WHITE_ROOM: from spawn (4, 9) of door d_white_gray" in v and "d_base_white" in v for v in violations)
    assert all(v.startswith("WHITE_ROOM") for v in violations)


def test_rejects_isolated_spawn_side_even_if_fallback_side_connects() -> None:
    # GRAY_ROOM vertical endpoint (5,0): spawn is ABOVE (4,0), fallback below (6,0).
    # Seal (4,0): entering GRAY_ROOM through this door lands in a dead end, so the
    # map is invalid even though (6,0) connects to everything else.
    walls = _with_walls("GRAY_ROOM", (3, 0), (4, 1))
    _assert_rejected(_world(walls_by_room=walls), "GRAY_ROOM: from spawn (4, 0) of door d_white_gray")


def test_accepts_isolated_fallback_side() -> None:
    # Same endpoint, but seal the fallback (6,0) instead: nobody ever has to use it.
    walls = _with_walls("GRAY_ROOM", (7, 0), (6, 1))
    validate_world_config(_world(walls_by_room=walls))


def test_walls_may_create_detours() -> None:
    # A long wall with one gap forces a detour but keeps every route.
    walls = _with_walls("WHITE_ROOM", *[(7, c) for c in range(10) if c != 0])
    validate_world_config(_world(walls_by_room=walls))


def test_reachability_runs_only_on_structurally_valid_maps() -> None:
    # A structural error (wrong size) is reported alone; no reachability noise.
    walls = _with_walls("WHITE_ROOM", *[(7, c) for c in range(10)])
    violations = _violations(_world(walls_by_room=walls, room_width=9))
    assert not any("from spawn" in v for v in violations)
