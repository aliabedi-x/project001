"""solv-witness-v1: acceptance tests of solvability-verification-v1.md §9."""

from __future__ import annotations

import dataclasses
import random

import pytest

import microworld.env as env_module
from microworld.config import DoorEndpointConfig, VALID_ROOMS
from microworld.reachability import reachable_cells
from microworld.reachability import solid_cells
from microworld.rules import MOVE_DELTAS, DirectOpenCloseEffects, _select_destination_spawn
from microworld.solvability import (
    MAX_WITNESS_LENGTH,
    SOLVABILITY_METHOD,
    SolvabilityCertificate,
    SolvabilityWitnessError,
    execute_witness,
    replay_witness,
    shortest_path,
    verify_solvability,
)
from microworld.validation import WorldConfigError, validate_world_config
from test_world_validation import _doors, _safes, _walls, _with_door, _with_safe, _with_walls, _world

E = DoorEndpointConfig


# --------------------------------------------------------------------------
# shortest_path
# --------------------------------------------------------------------------


def test_shortest_path_empty_when_start_is_target() -> None:
    assert shortest_path(_world(), "BASE", (5, 5), {(5, 5)}) == ()


def test_shortest_path_length_and_tie_break() -> None:
    config = _world()
    # From (5,5) the cells (4,4) and (6,6) are both 2 steps away; expansion order
    # up, down, left, right dequeues (4,4) first (up-left side before down-right).
    path = shortest_path(config, "BASE", (5, 5), {(4, 4), (6, 6)})
    assert path == ("move_up", "move_left")


def test_shortest_path_none_when_unreachable() -> None:
    config = _world(walls_by_room=_with_walls("WHITE_ROOM", *[(7, c) for c in range(10)]))
    assert shortest_path(config, "WHITE_ROOM", (9, 6), {(0, 0)}) is None


def _follow(start: tuple[int, int], path: tuple[str, ...]) -> list[tuple[int, int]]:
    """Apply moves geometrically (no env), returning every visited cell."""
    cells = [start]
    for move in path:
        dr, dc = MOVE_DELTAS[move]  # type: ignore[index]
        cells.append((cells[-1][0] + dr, cells[-1][1] + dc))
    return cells


SOLID_CASES = [
    # (room, start, target, note)
    ("BASE", (4, 3), (4, 7), "straight along row 4"),
    ("BASE", (2, 3), (4, 3), "safe s1 at (3,3) sits between: must go around"),
    ("BASE", (8, 5), (6, 5), "safe s3 at (7,5) sits between: must go around"),
    ("BASE", (0, 4), (0, 6), "white door endpoint (0,5) sits between: must go around"),
    ("GRAY_ROOM", (4, 0), (6, 0), "door endpoint (5,0) sits between"),
]


@pytest.mark.parametrize("room, start, target, note", SOLID_CASES, ids=[c[3] for c in SOLID_CASES])
def test_shortest_path_never_enters_solids(room, start, target, note) -> None:  # type: ignore[no-untyped-def]
    config = _world(walls_by_room=_with_walls("BASE", (3, 4), (8, 4)))  # make detours longer
    region = reachable_cells(config, room, start)
    solids = solid_cells(config, room)
    path = shortest_path(config, room, start, {target})
    assert path is not None

    cells = _follow(start, path)
    for cell in cells:
        assert cell in region, (note, cell)
        assert cell not in solids, (note, cell)
    for a, b in zip(cells, cells[1:]):
        assert abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1  # cardinal steps only
    assert cells[-1] == target
    assert len(set(cells)) == len(cells)  # shortest paths never revisit a cell


# --------------------------------------------------------------------------
# 1. Reference world
# --------------------------------------------------------------------------


def test_reference_world_witness() -> None:
    cert = verify_solvability(_world())

    assert cert.method == SOLVABILITY_METHOD == "solv-witness-v1"
    assert cert.visited_rooms == VALID_ROOMS
    assert 0 < len(cert.actions) <= MAX_WITNESS_LENGTH == 615
    assert isinstance(cert.actions, tuple)
    with pytest.raises(dataclasses.FrozenInstanceError):
        cert.method = "x"  # type: ignore[misc]


# --------------------------------------------------------------------------
# 2. Replay
# --------------------------------------------------------------------------


def test_replay_reproduces_visits_and_final_state() -> None:
    config = _world()
    cert, original_final = execute_witness(config)

    visited_1, env_1 = replay_witness(config, cert)
    visited_2, env_2 = replay_witness(config, cert)

    assert visited_1 == visited_2 == cert.visited_rooms
    assert env_1.state == original_final  # replay matches the ORIGINAL witness run
    assert env_1.state == env_2.state
    assert env_1.state.time == len(cert.actions)
    assert env_1.state.player_room == "BASE"
    assert env_1.state.inventory == {"black", "white", "gray"}


# --------------------------------------------------------------------------
# 3. Determinism
# --------------------------------------------------------------------------


def test_certificate_is_deterministic_and_ignores_global_rng() -> None:
    config = _world()
    first = verify_solvability(config)
    random.seed(12345)
    random.random()
    assert verify_solvability(config) == first


# --------------------------------------------------------------------------
# 4. Real rules only: broken transitions must raise, never silently pass
# --------------------------------------------------------------------------


def test_broken_open_raises_witness_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(env_module, "apply_open_close", lambda config, state, action: DirectOpenCloseEffects())
    with pytest.raises(SolvabilityWitnessError, match="phase=collect_keys.*safe s1 is open"):
        verify_solvability(_world())


def test_broken_pick_up_raises_witness_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(env_module, "apply_pick_up", lambda config, state, color: False)
    with pytest.raises(SolvabilityWitnessError, match="key black carried"):
        verify_solvability(_world())


def test_broken_crossing_raises_witness_error(monkeypatch: pytest.MonkeyPatch) -> None:
    real_move = env_module.apply_local_move

    def blocked_doors(config, state, action):  # type: ignore[no-untyped-def]
        before = (state.player_room, state.player_pos)
        real_move(config, state, action)
        if state.player_room != before[0]:
            state.player_room, state.player_pos = before

    monkeypatch.setattr(env_module, "apply_local_move", blocked_doors)
    with pytest.raises(SolvabilityWitnessError, match="phase=visit_rooms.*crossed door"):
        verify_solvability(_world())


def test_witness_error_is_not_a_value_error() -> None:
    # A generator that rejects maps by catching ValueError must not swallow it.
    assert not issubclass(SolvabilityWitnessError, ValueError)
    assert not issubclass(SolvabilityWitnessError, WorldConfigError)


# --------------------------------------------------------------------------
# 5. Hard layouts
# --------------------------------------------------------------------------


def _split_base_world():  # type: ignore[no-untyped-def]
    """BASE split by column c=5 into a left region (start, safe access cells)
    and a right region. Every BASE door sits in that column, so each has one
    access cell on each side, and every BASE spawn (right/above first) lies on
    the RIGHT, far side from the start."""
    doors = _doors()
    doors["d_base_black"] = dataclasses.replace(
        doors["d_base_black"], endpoint_a=E("BASE", (5, 5), "horizontal")
    )
    safes = _safes()
    safes["s2"] = dataclasses.replace(safes["s2"], pos=(1, 3), access_side="down")  # access (2,3)
    safes["s3"] = dataclasses.replace(safes["s3"], pos=(7, 5), access_side="left")  # access (7,4); in the column
    walls = _walls()
    walls["BASE"] = walls["BASE"] | {(r, 5) for r in (1, 2, 3, 4, 6, 8)}
    return _world(doors=doors, safes=safes, walls_by_room=walls, initial_player_pos=(5, 2))


def test_split_base_spawns_on_far_side_from_start() -> None:
    config = _split_base_world()
    validate_world_config(config)
    start_region = reachable_cells(config, "BASE", (5, 2))
    for d in config.doors.values():
        if d.endpoint_a.room_id == "BASE":
            assert _select_destination_spawn(config, d.endpoint_a) not in start_region

    cert = verify_solvability(config)
    assert cert.visited_rooms == VALID_ROOMS


def test_long_detours() -> None:
    # Rows 1 and 8 walled except column 9: reaching the white door (row 0) and the
    # gray door (row 9) needs long detours around the right edge. (The gap must be
    # on the spawn side: the gray door at (9,5) itself splits row 9.)
    walls = _with_walls("BASE", *[(1, c) for c in range(9)], *[(8, c) for c in range(9)])
    config = _world(walls_by_room=walls)
    validate_world_config(config)

    cert = verify_solvability(config)
    assert cert.visited_rooms == VALID_ROOMS
    assert len(cert.actions) > len(verify_solvability(_world()).actions)


def test_door_access_cell_is_also_a_safe_access_cell() -> None:
    # Black door (5,0) vertical has access (4,0)/(6,0); put s1 at (4,1) facing left,
    # so (4,0) serves both. 'open' there during phase 1 must not open the (locked) door.
    safes = _with_safe("s1", pos=(4, 1), access_side="left")
    config = _world(safes=safes)
    validate_world_config(config)

    cert = verify_solvability(config)
    assert cert.visited_rooms == VALID_ROOMS


def test_start_on_a_safe_access_cell() -> None:
    config = _world(initial_player_pos=(4, 3))  # s1's access cell
    cert = verify_solvability(config)
    assert cert.actions[0] == "open"


# --------------------------------------------------------------------------
# 6. Precondition: invalid configs are refused before any witness runs
# --------------------------------------------------------------------------


def test_invalid_config_is_refused_with_validation_error() -> None:
    bad = _world(walls_by_room=_with_walls("WHITE_ROOM", *[(7, c) for c in range(10)]))
    with pytest.raises(WorldConfigError):
        verify_solvability(bad)


def test_structurally_invalid_config_is_refused() -> None:
    with pytest.raises(WorldConfigError):
        verify_solvability(_world(doors=_with_door("d_base_gray", initial_is_locked=False)))


# --------------------------------------------------------------------------
# 7. No close, no events
# --------------------------------------------------------------------------


@pytest.mark.parametrize("make", [_world, _split_base_world], ids=["reference", "split-base"])
def test_witness_never_closes_and_never_has_events(make) -> None:  # type: ignore[no-untyped-def]
    config = make()
    cert = verify_solvability(config)
    assert "close" not in cert.actions

    env = env_module.MicroWorldEnv.from_config(config)
    for action in cert.actions:
        env.step(action)
        assert env.state.pending_events == {}


def test_certificate_type() -> None:
    assert isinstance(verify_solvability(_world()), SolvabilityCertificate)
