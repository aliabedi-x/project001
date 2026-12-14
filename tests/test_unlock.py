from __future__ import annotations

from microworld.config import (
    DoorConfig,
    DoorEndpointConfig,
    KeyColor,
    RoomId,
    WorldConfig,
)
from microworld.env import MicroWorldEnv
from microworld.state import DoorState, PendingEvent, WorldState
from microworld.validation import validate_invariants


def _base_rooms_walls() -> dict[RoomId, frozenset[tuple[int, int]]]:
    return {
        "BASE": frozenset(),
        "WHITE_ROOM": frozenset(),
        "BLACK_ROOM": frozenset(),
        "GRAY_ROOM": frozenset(),
    }


def _make_unlock_world(
    *,
    player_room: RoomId = "BASE",
    player_pos: tuple[int, int] = (4, 5),
    doors: dict[str, DoorConfig] | None = None,
    carried_colors: set[KeyColor] | None = None,
) -> tuple[WorldConfig, WorldState]:
    if doors is None:
        doors = {
            "d_white": DoorConfig(
                door_id="d_white",
                color="white",
                endpoint_a=DoorEndpointConfig("BASE", (4, 4), "horizontal"),
                endpoint_b=DoorEndpointConfig("WHITE_ROOM", (5, 0), "horizontal"),
                initial_is_open=False,
                initial_is_locked=True,
            )
        }

    carried = carried_colors or set()
    initial_key_locations = {
        "white": ("carried", None, None, None)
        if "white" in carried
        else ("on_ground", "BASE", (8, 8), None),
        "black": ("carried", None, None, None)
        if "black" in carried
        else ("on_ground", "BASE", (8, 9), None),
        "gray": ("carried", None, None, None)
        if "gray" in carried
        else ("on_ground", "BASE", (9, 8), None),
    }

    config = WorldConfig(
        room_width=10,
        room_height=10,
        walls_by_room=_base_rooms_walls(),
        doors=doors,
        safes={},
        initial_player_room=player_room,
        initial_player_pos=player_pos,
        initial_key_locations=initial_key_locations,  # type: ignore[arg-type]
    )
    return config, WorldState.from_config(config)


def test_unlock_matching_key_and_valid_access() -> None:
    config, state = _make_unlock_world(player_pos=(4, 5), carried_colors={"white"})
    env = MicroWorldEnv(config, state)

    res = env.step("unlock")

    assert res.time == 1
    assert res.door_states["d_white"].is_locked is False
    assert res.door_states["d_white"].is_open is False
    validate_invariants(config, env.state)


def test_unlock_wrong_key_keeps_door_locked() -> None:
    config, state = _make_unlock_world(player_pos=(4, 5), carried_colors={"black"})
    env = MicroWorldEnv(config, state)

    res = env.step("unlock")

    assert res.time == 1
    assert res.door_states["d_white"].is_locked is True
    assert res.door_states["d_white"].is_open is False
    validate_invariants(config, env.state)


def test_unlock_no_key_keeps_door_locked() -> None:
    config, state = _make_unlock_world(player_pos=(4, 5), carried_colors=set())
    env = MicroWorldEnv(config, state)

    res = env.step("unlock")

    assert res.time == 1
    assert res.door_states["d_white"].is_locked is True
    validate_invariants(config, env.state)


def test_unlock_wrong_approach_side_fails() -> None:
    # در افقی در (4, 4) همسایه‌های محوری (4, 3) و (4, 5) هستند؛ (3, 4) در سمت غیرمحوری است
    config, state = _make_unlock_world(player_pos=(3, 4), carried_colors={"white"})
    env = MicroWorldEnv(config, state)

    res = env.step("unlock")

    assert res.time == 1
    assert res.door_states["d_white"].is_locked is True
    validate_invariants(config, env.state)


def test_unlock_door_in_other_room_fails() -> None:
    config, state = _make_unlock_world(
        player_room="BLACK_ROOM",
        player_pos=(5, 1),
        carried_colors={"white"},
    )

    env = MicroWorldEnv(config, state)
    res = env.step("unlock")

    assert res.time == 1
    assert res.door_states["d_white"].is_locked is True


def test_unlock_already_unlocked_door_is_noop() -> None:
    config, state = _make_unlock_world(player_pos=(4, 5), carried_colors={"white"})
    state.door_states["d_white"] = DoorState(is_open=False, is_locked=False)
    env = MicroWorldEnv(config, state)

    res = env.step("unlock")

    assert res.time == 1
    assert res.door_states["d_white"].is_locked is False
    assert res.door_states["d_white"].is_open is False
    validate_invariants(config, env.state)


def test_multi_target_unlock_unlocks_all_eligible_doors() -> None:
    # بازیکن در (4, 4) همسایه محوریِ در افقی d_white در (4, 5) و در عمودی d_black در (5, 4) است
    doors = {
        "d_white": DoorConfig(
            door_id="d_white",
            color="white",
            endpoint_a=DoorEndpointConfig("BASE", (4, 5), "horizontal"),
            endpoint_b=DoorEndpointConfig("WHITE_ROOM", (5, 0), "horizontal"),
            initial_is_open=False,
            initial_is_locked=True,
        ),
        "d_black": DoorConfig(
            door_id="d_black",
            color="black",
            endpoint_a=DoorEndpointConfig("BASE", (5, 4), "vertical"),
            endpoint_b=DoorEndpointConfig("BLACK_ROOM", (0, 5), "vertical"),
            initial_is_open=False,
            initial_is_locked=True,
        ),
    }
    config, state = _make_unlock_world(
        player_pos=(4, 4),
        doors=doors,
        carried_colors={"white", "black"},
    )
    env = MicroWorldEnv(config, state)

    res = env.step("unlock")

    assert res.time == 1
    assert res.door_states["d_white"].is_locked is False
    assert res.door_states["d_black"].is_locked is False
    validate_invariants(config, env.state)


def test_unlock_preserves_key_in_inventory() -> None:
    config, state = _make_unlock_world(player_pos=(4, 5), carried_colors={"white"})
    env = MicroWorldEnv(config, state)

    res = env.step("unlock")

    assert "white" in res.inventory
    assert res.key_locations["white"].category == "carried"
    validate_invariants(config, env.state)


def test_unlock_does_not_propagate_remotely_to_other_same_color_doors() -> None:
    doors = {
        "d_white_accessible": DoorConfig(
            door_id="d_white_accessible",
            color="white",
            endpoint_a=DoorEndpointConfig("BASE", (4, 4), "horizontal"),
            endpoint_b=DoorEndpointConfig("WHITE_ROOM", (5, 0), "horizontal"),
            initial_is_open=False,
            initial_is_locked=True,
        ),
        "d_white_remote_unlocked": DoorConfig(
            door_id="d_white_remote_unlocked",
            color="white",
            endpoint_a=DoorEndpointConfig("WHITE_ROOM", (2, 2), "horizontal"),
            endpoint_b=DoorEndpointConfig("GRAY_ROOM", (2, 2), "horizontal"),
            initial_is_open=False,
            initial_is_locked=False,
        ),
        "d_white_remote_locked": DoorConfig(
            door_id="d_white_remote_locked",
            color="white",
            endpoint_a=DoorEndpointConfig("WHITE_ROOM", (7, 7), "horizontal"),
            endpoint_b=DoorEndpointConfig("GRAY_ROOM", (7, 7), "horizontal"),
            initial_is_open=False,
            initial_is_locked=True,
        ),
    }
    config, state = _make_unlock_world(
        player_pos=(4, 5),
        doors=doors,
        carried_colors={"white"},
    )
    env = MicroWorldEnv(config, state)

    res = env.step("unlock")

    assert res.door_states["d_white_accessible"].is_locked is False
    assert res.door_states["d_white_accessible"].is_open is False
    assert res.door_states["d_white_remote_unlocked"].is_open is False
    assert res.door_states["d_white_remote_locked"].is_locked is True
    validate_invariants(config, env.state)


def test_failed_unlock_advances_pending_event_countdown() -> None:
    doors = {
        "d_white": DoorConfig(
            door_id="d_white",
            color="white",
            endpoint_a=DoorEndpointConfig("BASE", (4, 4), "horizontal"),
            endpoint_b=DoorEndpointConfig("WHITE_ROOM", (5, 0), "horizontal"),
            initial_is_open=False,
            initial_is_locked=True,
        ),
        "d_other": DoorConfig(
            door_id="d_other",
            color="gray",
            endpoint_a=DoorEndpointConfig("WHITE_ROOM", (3, 3), "horizontal"),
            endpoint_b=DoorEndpointConfig("GRAY_ROOM", (3, 3), "horizontal"),
            initial_is_open=False,
            initial_is_locked=False,
        ),
    }
    config, state = _make_unlock_world(
        player_pos=(4, 5),
        doors=doors,
        carried_colors=set(),  # بدون کلید -> unlock ناموفق
    )
    state.pending_events["d_other"] = PendingEvent(countdown=1)
    env = MicroWorldEnv(config, state)

    res = env.step("unlock")

    assert res.time == 1
    assert res.door_states["d_white"].is_locked is True
    assert "d_other" not in res.pending_events
    assert res.door_states["d_other"].is_locked is True
    validate_invariants(config, env.state)


def test_unlock_independent_of_config_doors_dict_order() -> None:
    d_white = DoorConfig(
        door_id="d_white",
        color="white",
        endpoint_a=DoorEndpointConfig("BASE", (4, 5), "horizontal"),
        endpoint_b=DoorEndpointConfig("WHITE_ROOM", (5, 0), "horizontal"),
        initial_is_open=False,
        initial_is_locked=True,
    )
    d_black = DoorConfig(
        door_id="d_black",
        color="black",
        endpoint_a=DoorEndpointConfig("BASE", (5, 4), "vertical"),
        endpoint_b=DoorEndpointConfig("BLACK_ROOM", (0, 5), "vertical"),
        initial_is_open=False,
        initial_is_locked=True,
    )

    cfg_1, st_1 = _make_unlock_world(
        player_pos=(4, 4),
        doors={"d_white": d_white, "d_black": d_black},
        carried_colors={"white", "black"},
    )
    cfg_2, st_2 = _make_unlock_world(
        player_pos=(4, 4),
        doors={"d_black": d_black, "d_white": d_white},
        carried_colors={"white", "black"},
    )

    res_1 = MicroWorldEnv(cfg_1, st_1).step("unlock")
    res_2 = MicroWorldEnv(cfg_2, st_2).step("unlock")

    assert res_1.door_states == res_2.door_states
    assert res_1.time == res_2.time
    assert res_1.key_locations == res_2.key_locations
