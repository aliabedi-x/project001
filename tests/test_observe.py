"""observe(): acceptance criteria before serialization (spec §9, §13.3)."""

from __future__ import annotations

import pytest

from microworld.config import (
    DoorConfig,
    DoorEndpointConfig,
    KeyColor,
    RoomId,
    SafeConfig,
    WorldConfig,
)
from microworld.observation import VIEW_SIZE, CellObservation, Observation, observe
from microworld.state import KeyLocation, PendingEvent, WorldState
from microworld.validation import validate_invariants

Coord = tuple[int, int]
KeySpec = tuple[str, RoomId | None, Coord | None, str | None]
P = (5, 5)
ALL_CARRIED: dict[KeyColor, KeySpec] = {
    "black": ("carried", None, None, None),
    "white": ("carried", None, None, None),
    "gray": ("carried", None, None, None),
}


def _world(
    *,
    walls: dict[RoomId, set[Coord]] | None = None,
    doors: list[DoorConfig] | None = None,
    safes: list[SafeConfig] | None = None,
    keys: dict[KeyColor, KeySpec] | None = None,
    player_room: RoomId = "BASE",
    player_pos: Coord = P,
) -> tuple[WorldConfig, WorldState]:
    walls_by_room: dict[RoomId, frozenset[Coord]] = {
        r: frozenset((walls or {}).get(r, set()))  # type: ignore[arg-type]
        for r in ("BASE", "WHITE_ROOM", "BLACK_ROOM", "GRAY_ROOM")
    }
    config = WorldConfig(
        room_width=10,
        room_height=10,
        walls_by_room=walls_by_room,
        doors={d.door_id: d for d in doors or []},
        safes={s.safe_id: s for s in safes or []},
        initial_player_room=player_room,
        initial_player_pos=player_pos,
        initial_key_locations={**ALL_CARRIED, **(keys or {})},  # type: ignore[arg-type]
    )
    state = WorldState.from_config(config)
    validate_invariants(config, state)
    return config, state


def _ground(room: RoomId, pos: Coord) -> KeySpec:
    return ("on_ground", room, pos, None)


def _in_safe(safe_id: str) -> KeySpec:
    return ("inside_safe", None, None, safe_id)


def _white_door(**kw: bool) -> DoorConfig:
    """BASE (5,6) vertical  <->  WHITE_ROOM (2,2) horizontal."""
    return DoorConfig(
        "d_white",
        "white",
        DoorEndpointConfig("BASE", (5, 6), "vertical"),
        DoorEndpointConfig("WHITE_ROOM", (2, 2), "horizontal"),
        **kw,
    )


# --------------------------------------------------------------------------
# 1. Window is always 5x5; out-of-bounds slots are WALL
# --------------------------------------------------------------------------


@pytest.mark.parametrize("r", range(10))
def test_window_is_5x5_everywhere_with_oob_walls(r: int) -> None:
    for c in range(10):
        config, state = _world(player_pos=(r, c))
        obs = observe(config, state)

        assert len(obs.local_view) == VIEW_SIZE
        assert all(len(row) == VIEW_SIZE for row in obs.local_view)
        for dr in range(-2, 3):
            for dc in range(-2, 3):
                out = not (0 <= r + dr < 10 and 0 <= c + dc < 10)
                kind = obs.cell(dr, dc).kind
                if out:
                    assert kind == "WALL"
                else:
                    assert kind == "FLOOR"  # empty room: everything in bounds is floor


# --------------------------------------------------------------------------
# 2. Center is exactly the player
# --------------------------------------------------------------------------


def test_center_is_player_and_only_player() -> None:
    config, state = _world()
    obs = observe(config, state)

    assert obs.cell(0, 0) == CellObservation.floor(has_player=True)
    assert sum(c.has_player for row in obs.local_view for c in row) == 1


# --------------------------------------------------------------------------
# 3. Co-located ground keys are retained
# --------------------------------------------------------------------------


def test_all_keys_on_player_cell_are_retained() -> None:
    config, state = _world(
        keys={"black": _ground("BASE", P), "white": _ground("BASE", P), "gray": _ground("BASE", P)}
    )
    obs = observe(config, state)

    assert obs.cell(0, 0) == CellObservation.floor(
        has_player=True, ground_keys={"black", "white", "gray"}
    )
    assert obs.inventory == frozenset()


def test_two_keys_on_visible_cell_and_inventory() -> None:
    config, state = _world(keys={"black": _ground("BASE", (4, 7)), "gray": _ground("BASE", (4, 7))})
    obs = observe(config, state)

    assert obs.cell(-1, 2).ground_keys == {"black", "gray"}
    assert obs.inventory == {"white"} == state.inventory


def test_keys_in_other_room_at_same_coords_are_not_shown() -> None:
    config, state = _world(keys={"gray": _ground("WHITE_ROOM", (4, 6))})
    assert observe(config, state).cell(-1, 1).is_empty


# --------------------------------------------------------------------------
# 4. Occlusion through observe(): wall behind wall, O1–O9
# --------------------------------------------------------------------------


def test_wall_behind_wall_is_unknown() -> None:
    config, state = _world(walls={"BASE": {(5, 6), (5, 7)}})
    obs = observe(config, state)

    assert obs.cell(0, 1).kind == "WALL"
    assert obs.cell(0, 2).kind == "UNKNOWN"


TRUTH_TABLE = [
    ("O1", {(5, 6)}, (5, 6), "WALL"),
    ("O2", {(5, 6)}, (5, 7), "UNKNOWN"),
    ("O3", {(5, 7)}, (5, 7), "WALL"),
    ("O4", {(5, 6), (5, 7)}, (5, 7), "UNKNOWN"),
    ("O5", {(5, 6)}, (4, 7), "UNKNOWN"),
    ("O6", {(4, 6), (5, 6)}, (4, 7), "UNKNOWN"),
    ("O7", {(4, 6)}, (3, 7), "UNKNOWN"),
    ("O8", {(4, 5), (5, 6)}, (4, 6), "CONTENTS"),
    ("O9", {(4, 6)}, (5, 7), "CONTENTS"),
]


@pytest.mark.parametrize("name, walls, target, expected", TRUTH_TABLE, ids=[t[0] for t in TRUTH_TABLE])
def test_truth_table_through_observe(name: str, walls: set[Coord], target: Coord, expected: str) -> None:
    # Put a key on the target if it is floor, so "visible actual contents" is checked.
    keys = {} if target in walls else {"gray": _ground("BASE", target)}
    config, state = _world(walls={"BASE": walls}, keys=keys)
    cell = observe(config, state).cell(target[0] - P[0], target[1] - P[1])

    if expected == "CONTENTS":
        assert cell == CellObservation.floor(ground_keys={"gray"})
    else:
        assert cell.kind == expected


def test_doors_and_safes_do_not_block_sight() -> None:
    config, state = _world(
        doors=[_white_door()],
        safes=[SafeConfig("s", "BASE", (4, 5), "up")],
        keys={"gray": _ground("BASE", (5, 7)), "black": _ground("BASE", (3, 5))},
    )
    obs = observe(config, state)

    assert obs.cell(0, 2).ground_keys == {"gray"}
    assert obs.cell(-2, 0).ground_keys == {"black"}


# --------------------------------------------------------------------------
# 5. Door lock state and closed-safe contents are not disclosed
# --------------------------------------------------------------------------


def test_locked_and_unlocked_closed_doors_look_identical() -> None:
    config_l, state_l = _world(doors=[_white_door(initial_is_locked=True)])
    config_u, state_u = _world(doors=[_white_door(initial_is_locked=False)])

    obs_l, obs_u = observe(config_l, state_l), observe(config_u, state_u)

    assert obs_l == obs_u
    assert obs_l.cell(0, 1) == CellObservation.door_cell("white", is_open=False)


def test_open_door_shows_open() -> None:
    config, state = _world(doors=[_white_door(initial_is_open=True, initial_is_locked=False)])
    assert observe(config, state).cell(0, 1) == CellObservation.door_cell("white", is_open=True)


@pytest.mark.parametrize("contents", ["black", "white", None])
def test_closed_safe_hides_contents(contents: KeyColor | None) -> None:
    safe = SafeConfig("s", "BASE", (5, 6), "left")
    keys = {contents: _in_safe("s")} if contents else {}
    config, state = _world(safes=[safe], keys=keys)
    obs = observe(config, state)

    assert obs.cell(0, 1) == CellObservation.safe_cell(is_open=False)
    # The whole observation is the same except the inventory (a carried key is
    # observable by contract); compare views only.
    _, empty_state = _world(safes=[safe])
    assert obs.local_view == observe(config, empty_state).local_view


@pytest.mark.parametrize("contents", ["black", None])
def test_open_safe_reveals_contents_or_emptiness(contents: KeyColor | None) -> None:
    safe = SafeConfig("s", "BASE", (5, 6), "left", initial_is_open=True)
    keys = {contents: _in_safe("s")} if contents else {}
    config, state = _world(safes=[safe], keys=keys)

    assert observe(config, state).cell(0, 1) == CellObservation.safe_cell(True, contents)


def test_hidden_open_safe_reveals_nothing() -> None:
    safe = SafeConfig("s", "BASE", (5, 7), "right", initial_is_open=True)
    config, state = _world(walls={"BASE": {(5, 6)}}, safes=[safe], keys={"black": _in_safe("s")})
    assert observe(config, state).cell(0, 2) == CellObservation.unknown()


# --------------------------------------------------------------------------
# 6. Invisible hidden-state changes do not change the observation
# --------------------------------------------------------------------------

BEHIND = (5, 7)  # occluded by wall (5, 6)
WALL_FRONT = {(5, 6)}


def test_occluded_key_vs_nothing_vs_wall_are_identical() -> None:
    config_a, state_a = _world(walls={"BASE": WALL_FRONT}, keys={"gray": _ground("BASE", BEHIND)})
    config_b, state_b = _world(walls={"BASE": WALL_FRONT}, keys={"gray": _ground("BASE", (0, 0))})
    config_c, state_c = _world(walls={"BASE": WALL_FRONT | {BEHIND}}, keys={"gray": _ground("BASE", (0, 0))})

    views = [observe(c, s).local_view for c, s in [(config_a, state_a), (config_b, state_b), (config_c, state_c)]]

    assert views[0][2][4] == CellObservation.unknown()
    assert views[0] == views[1] == views[2]


def test_lock_change_events_and_remote_doors_do_not_change_observation() -> None:
    remote = DoorConfig(
        "d_gray",
        "gray",
        DoorEndpointConfig("WHITE_ROOM", (1, 1), "horizontal"),
        DoorEndpointConfig("GRAY_ROOM", (1, 1), "horizontal"),
        initial_is_locked=False,
    )
    config, state = _world(doors=[_white_door(initial_is_locked=False), remote])
    before = observe(config, state)

    changed = state.clone()
    changed.door_states["d_white"].is_locked = True  # lock change on a visible closed door
    changed.door_states["d_gray"].is_open = True  # remote door in other rooms
    changed.time = 99

    assert observe(config, changed) == before

    pending = state.clone()
    pending.pending_events["d_white"] = PendingEvent(countdown=2)
    validate_invariants(config, pending)
    assert observe(config, pending) == before


def test_room_identity_is_not_leaked() -> None:
    # Same layout and local position in two different rooms -> same observation.
    walls = {(4, 4), (6, 7)}
    config_a, state_a = _world(walls={"BASE": walls}, player_room="BASE")
    config_b, state_b = _world(walls={"GRAY_ROOM": walls}, player_room="GRAY_ROOM")
    assert observe(config_a, state_a) == observe(config_b, state_b)


# --------------------------------------------------------------------------
# 7. Door endpoints show the one shared logical door state
# --------------------------------------------------------------------------


@pytest.mark.parametrize("is_open", [True, False])
def test_both_endpoints_show_shared_state(is_open: bool) -> None:
    door = _white_door(initial_is_open=is_open, initial_is_locked=False)
    config_a, state_a = _world(doors=[door], player_room="BASE", player_pos=P)
    config_b, state_b = _world(doors=[door], player_room="WHITE_ROOM", player_pos=(2, 3))

    expected = CellObservation.door_cell("white", is_open)
    assert observe(config_a, state_a).cell(0, 1) == expected  # BASE (5,6)
    assert observe(config_b, state_b).cell(0, -1) == expected  # WHITE_ROOM (2,2)


def test_toggling_shared_state_updates_both_endpoints() -> None:
    """One logical DoorState is changed once; the player then moves to the other
    room within the SAME state, and that endpoint must show the change too."""
    door = _white_door(initial_is_locked=False)
    config, state = _world(doors=[door], player_room="BASE", player_pos=P)
    opened = CellObservation.door_cell("white", is_open=True)
    closed = CellObservation.door_cell("white", is_open=False)

    def view_from_base() -> CellObservation:
        state.player_room, state.player_pos = "BASE", P
        return observe(config, state).cell(0, 1)  # endpoint BASE (5,6)

    def view_from_white() -> CellObservation:
        state.player_room, state.player_pos = "WHITE_ROOM", (2, 3)
        return observe(config, state).cell(0, -1)  # endpoint WHITE_ROOM (2,2)

    assert view_from_base() == closed

    state.door_states["d_white"].is_open = True  # single change, seen from BASE
    assert view_from_base() == opened
    assert view_from_white() == opened  # other endpoint, same state, no further edits

    state.door_states["d_white"].is_open = False  # single change, seen from WHITE_ROOM
    assert view_from_white() == closed
    assert view_from_base() == closed

    validate_invariants(config, state)


# --------------------------------------------------------------------------
# 8. Determinism and non-mutation
# --------------------------------------------------------------------------


def test_repeated_observe_is_identical_and_pure() -> None:
    config, state = _world(
        walls={"BASE": {(5, 6), (3, 3)}},
        doors=[_white_door()],
        safes=[SafeConfig("s", "BASE", (6, 5), "up", initial_is_open=True)],
        keys={"black": _in_safe("s"), "gray": _ground("BASE", (4, 4))},
    )
    before = state.clone()

    first = observe(config, state)
    for _ in range(5):
        assert observe(config, state) == first
    assert state == before
    assert isinstance(first, Observation)


def test_observation_holds_no_reference_to_state() -> None:
    config, state = _world(keys={"gray": _ground("BASE", (4, 5))})
    obs = observe(config, state)

    state.key_locations["gray"] = KeyLocation(category="carried")

    assert obs.cell(-1, 0).ground_keys == {"gray"}
    assert obs.inventory == {"black", "white"}


# --------------------------------------------------------------------------
# Paired states: same config, differing ONLY in hidden information
# --------------------------------------------------------------------------
#
#   row 4:  .  .  .  .  .  D_w .  K?        D_w  = white door (lock state differs)
#   row 5:  .  .  .  .  Sv P  #  Sh         Sv   = visible closed safe
#   row 6:  .  .  .  .  .  D_g .  K?        Sh   = closed safe behind wall (5,6)
#                       c4 c5 c6 c7         D_g  = gray door (countdown differs)
#                                           K?   = gray key at (4,7) or (6,7), both occluded


def _paired_world() -> tuple[WorldConfig, WorldState]:
    doors = [
        DoorConfig(
            "d_w", "white",
            DoorEndpointConfig("BASE", (4, 5), "horizontal"),
            DoorEndpointConfig("WHITE_ROOM", (2, 2), "horizontal"),
            initial_is_locked=True,
        ),
        DoorConfig(
            "d_g", "gray",
            DoorEndpointConfig("BASE", (6, 5), "horizontal"),
            DoorEndpointConfig("GRAY_ROOM", (2, 2), "horizontal"),
            initial_is_locked=False,
        ),
    ]
    safes = [
        SafeConfig("s_vis", "BASE", (5, 4), "left"),
        SafeConfig("s_hidden", "BASE", (5, 7), "right"),
    ]
    config, state = _world(
        walls={"BASE": {(5, 6)}},
        doors=doors,
        safes=safes,
        keys={
            "black": _in_safe("s_vis"),
            "white": _in_safe("s_hidden"),
            "gray": _ground("BASE", (4, 7)),
        },
    )
    state.pending_events["d_g"] = PendingEvent(countdown=3)
    validate_invariants(config, state)
    return config, state


def _unlock_closed_door(s: WorldState) -> None:
    s.door_states["d_w"].is_locked = False


def _change_countdown(s: WorldState) -> None:
    s.pending_events["d_g"].countdown = 1


def _swap_closed_safe_contents(s: WorldState) -> None:
    s.key_locations["black"] = KeyLocation("inside_safe", safe_id="s_hidden")
    s.key_locations["white"] = KeyLocation("inside_safe", safe_id="s_vis")


def _move_occluded_key(s: WorldState) -> None:
    s.key_locations["gray"] = KeyLocation("on_ground", room_id="BASE", pos=(6, 7))


HIDDEN_CHANGES = [_unlock_closed_door, _change_countdown, _swap_closed_safe_contents, _move_occluded_key]


@pytest.mark.parametrize("change", HIDDEN_CHANGES, ids=lambda f: f.__name__.lstrip("_"))
def test_single_hidden_difference_gives_identical_observation(change) -> None:  # type: ignore[no-untyped-def]
    config, state_a = _paired_world()
    state_b = state_a.clone()
    change(state_b)
    validate_invariants(config, state_b)

    assert state_a != state_b
    assert state_a.inventory == state_b.inventory
    assert observe(config, state_a) == observe(config, state_b)


def test_all_hidden_differences_together_give_identical_observation() -> None:
    config, state_a = _paired_world()
    state_b = state_a.clone()
    for change in HIDDEN_CHANGES:
        change(state_b)
    validate_invariants(config, state_b)

    assert observe(config, state_a) == observe(config, state_b)


def test_paired_fixture_detects_a_visible_difference() -> None:
    """Control: the same fixture DOES change when something visible changes,
    so the equalities above are not trivially true."""
    config, state_a = _paired_world()
    state_b = state_a.clone()
    state_b.safe_states["s_vis"].is_open = True  # now its black key is visible

    obs_a, obs_b = observe(config, state_a), observe(config, state_b)

    assert obs_a != obs_b
    assert obs_b.cell(0, -1) == CellObservation.safe_cell(is_open=True, stored_key="black")
    # The occluded cells in the fixture really are UNKNOWN.
    for d in [(-1, 2), (0, 2), (1, 2)]:
        assert obs_a.cell(*d) == CellObservation.unknown()
