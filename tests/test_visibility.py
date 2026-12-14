"""Visibility geometry (spec §9.2–§9.4).

Note on "boundary-only contact": cell centers are integers and wall edges lie on
half-integer lines, so a center-to-center segment can never run along an edge.
A segment that touches a wall square without entering it therefore touches it
only at a corner; the corner tests below cover boundary-only contact as well.
"""

from __future__ import annotations

import random
from fractions import Fraction

import pytest

from microworld.config import RoomId, SafeConfig, WorldConfig
from microworld.observation import (
    _open_slab_interval,
    is_cell_visible,
    is_occluded,
    segment_crosses_cell_interior,
)
from microworld.state import WorldState

Coord = tuple[int, int]
P = (5, 5)


def _world(
    walls: set[Coord],
    *,
    player_pos: Coord = P,
    player_room: RoomId = "BASE",
    other_room_walls: set[Coord] | None = None,
    safes: dict[str, SafeConfig] | None = None,
) -> tuple[WorldConfig, WorldState]:
    walls_by_room: dict[RoomId, frozenset[Coord]] = {
        "BASE": frozenset(),
        "WHITE_ROOM": frozenset(),
        "BLACK_ROOM": frozenset(),
        "GRAY_ROOM": frozenset(),
    }
    walls_by_room[player_room] = frozenset(walls)
    if other_room_walls is not None:
        other: RoomId = "WHITE_ROOM" if player_room != "WHITE_ROOM" else "BLACK_ROOM"
        walls_by_room[other] = frozenset(other_room_walls)
    config = WorldConfig(
        room_width=10,
        room_height=10,
        walls_by_room=walls_by_room,
        doors={},
        safes=safes or {},
        initial_player_room=player_room,
        initial_player_pos=player_pos,
        initial_key_locations={  # type: ignore[arg-type]
            "black": ("carried", None, None, None),
            "white": ("carried", None, None, None),
            "gray": ("carried", None, None, None),
        },
    )
    return config, WorldState.from_config(config)


# --------------------------------------------------------------------------
# O1–O9 truth table (§9.4). "visible" covers both WALL and actual contents.
# --------------------------------------------------------------------------

TRUTH_TABLE = [
    ("O1", {(5, 6)}, (5, 6), True),  # target wall does not occlude itself -> WALL
    ("O2", {(5, 6)}, (5, 7), False),
    ("O3", {(5, 7)}, (5, 7), True),  # -> WALL
    ("O4", {(5, 6), (5, 7)}, (5, 7), False),  # wall behind wall -> UNKNOWN
    ("O5", {(5, 6)}, (4, 7), False),  # corrected: interior crossing for 1/4 < u < 1/2
    ("O6", {(4, 6), (5, 6)}, (4, 7), False),
    ("O7", {(4, 6)}, (3, 7), False),
    ("O8", {(4, 5), (5, 6)}, (4, 6), True),  # corner-only contact with both walls
    ("O9", {(4, 6)}, (5, 7), True),
]


@pytest.mark.parametrize("name, walls, target, visible", TRUTH_TABLE, ids=[t[0] for t in TRUTH_TABLE])
def test_truth_table(name: str, walls: set[Coord], target: Coord, visible: bool) -> None:
    config, state = _world(walls)
    assert is_cell_visible(config, state, target) is visible


def test_o5_interval_matches_spec_derivation() -> None:
    # Ray (r, c) = (5 - u, 5 + 2u); wall (5, 6).
    row_iv = _open_slab_interval(5, -1, 5)
    col_iv = _open_slab_interval(5, 2, 6)
    assert row_iv == (Fraction(-1, 2), Fraction(1, 2))
    assert col_iv == (Fraction(1, 4), Fraction(3, 4))
    # Overlap with (0, 1) is (1/4, 1/2): non-empty, so the wall interior is crossed.
    assert segment_crosses_cell_interior((5, 5), (4, 7), (5, 6))


# --------------------------------------------------------------------------
# Corner-only contact
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "target, wall",
    [
        ((4, 6), (4, 5)),
        ((4, 6), (5, 6)),
        ((6, 4), (6, 5)),
        ((3, 7), (3, 6)),  # 45° ray touches corner (3.5, 6.5) of (3, 6) at u = 3/4
    ],
)
def test_corner_only_contact_does_not_block(target: Coord, wall: Coord) -> None:
    assert not segment_crosses_cell_interior(P, target, wall)


def test_diagonal_through_wall_center_blocks() -> None:
    assert segment_crosses_cell_interior(P, (3, 7), (4, 6))
    assert segment_crosses_cell_interior(P, (7, 3), (6, 4))


def test_knight_ray_corner_cases() -> None:
    # Ray (5,5) -> (3,6) passes (4, 5.5): the boundary between (4,5) and (4,6).
    # It enters the interior of both near that crossing, except exactly at it.
    assert segment_crosses_cell_interior(P, (3, 6), (4, 5))
    assert segment_crosses_cell_interior(P, (3, 6), (4, 6))
    # Ray (5,5) -> (2,7): row slab of (5,6) is u in (-1/6, 1/6), column slab
    # is (1/4, 3/4); they do not overlap, so (5,6) is missed.
    assert not segment_crosses_cell_interior(P, (2, 7), (5, 6))


# --------------------------------------------------------------------------
# Cardinal directions, quadrants, multiple walls
# --------------------------------------------------------------------------


@pytest.mark.parametrize("dr, dc", [(-1, 0), (1, 0), (0, -1), (0, 1)])
def test_cardinal_directions(dr: int, dc: int) -> None:
    near = (P[0] + dr, P[1] + dc)
    far = (P[0] + 2 * dr, P[1] + 2 * dc)
    config, state = _world({near})
    assert is_cell_visible(config, state, near)  # the wall itself is seen
    assert not is_cell_visible(config, state, far)


@pytest.mark.parametrize("sr, sc", [(-1, -1), (-1, 1), (1, -1), (1, 1)])
def test_diagonal_quadrants(sr: int, sc: int) -> None:
    # Mirror of O5 / O8 into every quadrant.
    config, state = _world({(P[0], P[1] + sc)})
    assert not is_cell_visible(config, state, (P[0] + sr, P[1] + 2 * sc))  # O5
    config, state = _world({(P[0] + sr, P[1]), (P[0], P[1] + sc)})
    assert is_cell_visible(config, state, (P[0] + sr, P[1] + sc))  # O8


def test_multiple_intervening_walls() -> None:
    config, state = _world({(3, 5), (4, 5)})
    assert is_cell_visible(config, state, (4, 5))
    assert not is_cell_visible(config, state, (3, 5))
<<<<<<< Updated upstream
    assert not is_cell_visible(config, state, (2, 5))  # outside 5x5 but geometry still holds
=======
    assert not is_cell_visible(config, state, (2, 5))  # outside 5x5 but geometry still holds, it's a geometry test
>>>>>>> Stashed changes


def test_no_walls_everything_visible() -> None:
    config, state = _world(set())
    for r in range(3, 8):
        for c in range(3, 8):
            assert is_cell_visible(config, state, (r, c))


# --------------------------------------------------------------------------
# Map edges and corners
# --------------------------------------------------------------------------


@pytest.mark.parametrize("corner", [(0, 0), (0, 9), (9, 0), (9, 9)])
def test_player_in_map_corner(corner: Coord) -> None:
    r, c = corner
    sr = 1 if r == 0 else -1
    sc = 1 if c == 0 else -1
    config, state = _world({(r + sr, c + sc)}, player_pos=corner)
    assert is_cell_visible(config, state, (r + sr, c + sc))
    assert not is_cell_visible(config, state, (r + 2 * sr, c + 2 * sc))
    assert is_cell_visible(config, state, (r, c + 2 * sc))  # along the edge
    assert is_cell_visible(config, state, (r + 2 * sr, c))  # along the other edge
    # Knight-move target: the ray crosses the wall interior for u in (1/2, 3/4).
    assert not is_cell_visible(config, state, (r + 2 * sr, c + sc))


def test_player_on_edge_wall_along_edge() -> None:
    config, state = _world({(0, 5)}, player_pos=(0, 4))
    assert is_cell_visible(config, state, (0, 5))
    assert not is_cell_visible(config, state, (0, 6))


def test_out_of_bounds_target_is_rejected() -> None:
    config, state = _world(set(), player_pos=(0, 0))
    with pytest.raises(ValueError):
        is_cell_visible(config, state, (-1, 0))
    with pytest.raises(ValueError):
        is_cell_visible(config, state, (0, 10))


# --------------------------------------------------------------------------
# Scope: only walls of the current room occlude
# --------------------------------------------------------------------------


def test_walls_in_other_rooms_do_not_occlude() -> None:
    config, state = _world(set(), other_room_walls={(5, 6)})
    assert is_cell_visible(config, state, (5, 7))


def test_safes_do_not_block_sight() -> None:
    safes = {"s": SafeConfig("s", "BASE", (5, 6), "left")}
    config, state = _world(set(), safes=safes)
    assert is_cell_visible(config, state, (5, 7))


def test_player_cell_always_visible() -> None:
    config, state = _world({(4, 4), (4, 5), (4, 6), (5, 4), (5, 6), (6, 4), (6, 5), (6, 6)})
    assert is_cell_visible(config, state, P)


# --------------------------------------------------------------------------
# Symmetry: the 8 symmetries of the square around P preserve visibility
# --------------------------------------------------------------------------

SYMMETRIES = [
    lambda dr, dc: (dr, dc),
    lambda dr, dc: (-dr, dc),  # horizontal mirror
    lambda dr, dc: (dr, -dc),  # vertical mirror
    lambda dr, dc: (-dr, -dc),
    lambda dr, dc: (dc, dr),  # transpose
    lambda dr, dc: (-dc, dr),
    lambda dr, dc: (dc, -dr),
    lambda dr, dc: (-dc, -dr),
]
WINDOW = [(dr, dc) for dr in range(-2, 3) for dc in range(-2, 3) if (dr, dc) != (0, 0)]


def _abs(off: tuple[int, int]) -> Coord:
    return (P[0] + off[0], P[1] + off[1])


def test_symmetry_exhaustive_single_wall() -> None:
    for w in WINDOW:
        for t in WINDOW:
            base = is_occluded(P, _abs(t), {_abs(w)})
            for f in SYMMETRIES:
                assert is_occluded(P, _abs(f(*t)), {_abs(f(*w))}) == base, (w, t, f)


def test_symmetry_random_wall_sets() -> None:
    rng = random.Random(0)
    for _ in range(200):
        walls = rng.sample(WINDOW, rng.randint(2, 6))
        for t in WINDOW:
            base = is_occluded(P, _abs(t), {_abs(w) for w in walls})
            for f in SYMMETRIES:
                assert is_occluded(P, _abs(f(*t)), {_abs(f(*w)) for w in walls}) == base


def test_ray_is_symmetric_in_endpoints() -> None:
    # Crossing an open square does not depend on segment direction.
    for w in WINDOW:
        for t in WINDOW:
            assert segment_crosses_cell_interior(P, _abs(t), _abs(w)) == segment_crosses_cell_interior(
                _abs(t), P, _abs(w)
            )


# --------------------------------------------------------------------------
# Determinism and non-mutation
# --------------------------------------------------------------------------


def test_repeated_evaluation_and_no_mutation() -> None:
    config, state = _world({(5, 6), (4, 6), (3, 3)})
    before = state.clone()
    first = [[is_cell_visible(config, state, (r, c)) for c in range(3, 8)] for r in range(3, 8)]
    for _ in range(3):
        again = [[is_cell_visible(config, state, (r, c)) for c in range(3, 8)] for r in range(3, 8)]
        assert again == first
    assert state == before
