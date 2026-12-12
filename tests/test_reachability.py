"""reachable_cells() / endpoint_access_cells(): pure within-room geometry (spec §8.3)."""

from __future__ import annotations

import pytest

from microworld.config import DoorConfig, DoorEndpointConfig, RoomId, SafeConfig, WorldConfig
from microworld.reachability import endpoint_access_cells, reachable_cells

Coord = tuple[int, int]
E = DoorEndpointConfig


def _cfg(
    walls: set[Coord] | None = None,
    *,
    doors: list[DoorConfig] | None = None,
    safes: list[SafeConfig] | None = None,
    other_room_walls: set[Coord] | None = None,
) -> WorldConfig:
    walls_by_room: dict[RoomId, frozenset[Coord]] = {
        "BASE": frozenset(walls or set()),
        "WHITE_ROOM": frozenset(other_room_walls or set()),
        "BLACK_ROOM": frozenset(),
        "GRAY_ROOM": frozenset(),
    }
    return WorldConfig(
        room_width=10,
        room_height=10,
        walls_by_room=walls_by_room,
        doors={d.door_id: d for d in doors or []},
        safes={s.safe_id: s for s in safes or []},
        initial_player_room="BASE",
        initial_player_pos=(0, 0),
        initial_key_locations={c: ("carried", None, None, None) for c in ("black", "white", "gray")},  # type: ignore[misc]
    )


def _wall_row(r: int, except_cols: set[int] = set()) -> set[Coord]:
    return {(r, c) for c in range(10) if c not in except_cols}


def test_open_room_reaches_all_100_cells() -> None:
    assert len(reachable_cells(_cfg(), "BASE", (5, 5))) == 100


def test_start_is_included() -> None:
    assert (3, 4) in reachable_cells(_cfg(), "BASE", (3, 4))


def test_full_wall_row_splits_the_room() -> None:
    cfg = _cfg(_wall_row(4))
    top = reachable_cells(cfg, "BASE", (0, 0))
    bottom = reachable_cells(cfg, "BASE", (9, 9))
    assert len(top) == 40 and len(bottom) == 50
    assert not top & bottom


def test_gap_in_wall_row_connects() -> None:
    cfg = _cfg(_wall_row(4, except_cols={7}))
    assert (9, 0) in reachable_cells(cfg, "BASE", (0, 0))


def test_diagonal_contact_does_not_connect() -> None:
    # (0,0) is boxed in by walls at (0,1) and (1,0); (1,1) touches it only diagonally.
    cfg = _cfg({(0, 1), (1, 0)})
    assert reachable_cells(cfg, "BASE", (0, 0)) == {(0, 0)}


@pytest.mark.parametrize("start", [(4, 4), (-1, 0), (0, 10)], ids=["wall", "oob-row", "oob-col"])
def test_non_traversable_start_gives_empty_set(start: Coord) -> None:
    assert reachable_cells(_cfg({(4, 4)}), "BASE", start) == frozenset()


def test_doors_and_safes_block_movement_even_if_open() -> None:
    # A column made of a door endpoint and a safe plus walls splits the room.
    door = DoorConfig("d", "white", E("BASE", (4, 5), "vertical"), E("WHITE_ROOM", (0, 0), "vertical"))
    safe = SafeConfig("s", "BASE", (5, 5), "left")
    walls = {(r, 5) for r in range(10) if r not in (4, 5)}
    cfg = _cfg(walls, doors=[door], safes=[safe])
    left = reachable_cells(cfg, "BASE", (0, 0))
    assert all(c < 5 for _, c in left) and len(left) == 50


def test_rooms_are_independent() -> None:
    cfg = _cfg(other_room_walls=_wall_row(4))
    assert len(reachable_cells(cfg, "BASE", (0, 0))) == 100
    assert len(reachable_cells(cfg, "WHITE_ROOM", (0, 0))) == 40


def test_reachability_is_symmetric() -> None:
    cfg = _cfg({(2, 2), (2, 3), (3, 2), (6, 6), (5, 7)} | _wall_row(8, except_cols={0}))
    for a in [(0, 0), (9, 9), (4, 4), (7, 7)]:
        for b in reachable_cells(cfg, "BASE", a):
            assert a in reachable_cells(cfg, "BASE", b)


def test_pure_and_deterministic() -> None:
    cfg = _cfg({(1, 1), (2, 2)})
    first = reachable_cells(cfg, "BASE", (0, 0))
    assert reachable_cells(cfg, "BASE", (0, 0)) == first
    assert cfg.walls_by_room["BASE"] == {(1, 1), (2, 2)}
    assert isinstance(first, frozenset)


# --- endpoint_access_cells --------------------------------------------------------


def test_access_cells_follow_orientation_axis() -> None:
    cfg = _cfg()
    assert endpoint_access_cells(cfg, E("BASE", (5, 5), "horizontal")) == {(5, 4), (5, 6)}
    assert endpoint_access_cells(cfg, E("BASE", (5, 5), "vertical")) == {(4, 5), (6, 5)}


def test_access_cells_drop_blocked_and_out_of_bounds() -> None:
    cfg = _cfg({(5, 6)})
    assert endpoint_access_cells(cfg, E("BASE", (5, 5), "horizontal")) == {(5, 4)}
    assert endpoint_access_cells(cfg, E("BASE", (0, 0), "vertical")) == {(1, 0)}
