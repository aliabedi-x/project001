from microworld.config import (
    DoorConfig,
    DoorEndpointConfig,
    SafeConfig,
    WorldConfig,
)
from microworld.env import MicroWorldEnv
from microworld.state import (
    DoorState,
    KeyLocation,
    PendingEvent,
    SafeState,
)


def _make_base_config() -> WorldConfig:
    return WorldConfig(
        room_width=10,
        room_height=10,
        walls_by_room={
            "BASE": frozenset({(3, 4)}),
            "WHITE_ROOM": frozenset({(5, 1)}),
            "BLACK_ROOM": frozenset(),
            "GRAY_ROOM": frozenset(),
        },
        doors={
            "door_bw": DoorConfig(
                door_id="door_bw",
                color="white",
                endpoint_a=DoorEndpointConfig("BASE", (0, 4), "vertical"),
                endpoint_b=DoorEndpointConfig("WHITE_ROOM", (5, 0), "horizontal"),
            ),
            "door_bb": DoorConfig(
                door_id="door_bb",
                color="black",
                endpoint_a=DoorEndpointConfig("BASE", (9, 4), "vertical"),
                endpoint_b=DoorEndpointConfig("BLACK_ROOM", (4, 0), "vertical"),
            ),
        },
        safes={
            "safe_1": SafeConfig("safe_1", "BASE", (2, 2), "down"),
            "safe_2": SafeConfig("safe_2", "BASE", (2, 6), "down"),
            "safe_3": SafeConfig("safe_3", "BASE", (6, 2), "right"),
        },
        initial_player_room="BASE",
        initial_player_pos=(3, 3),
        initial_key_locations={
            "black": ("on_ground", "BASE", (2, 3), None),
            "white": ("inside_safe", None, None, "safe_2"),
            "gray": ("inside_safe", None, None, "safe_3"),
        },
    )


def test_move_to_empty_cell_succeeds() -> None:
    env = MicroWorldEnv.from_config(_make_base_config())

    env.step("move_down")

    assert env.state.player_room == "BASE"
    assert env.state.player_pos == (4, 3)
    assert env.state.time == 1


def test_move_into_wall_safe_or_out_of_bounds_is_blocked() -> None:
    env = MicroWorldEnv.from_config(_make_base_config())

    # 1. Wall at (3, 4)
    env.step("move_right")
    assert env.state.player_pos == (3, 3)
    assert env.state.time == 1

    # 2. Safe at (2, 2)
    env.state.player_pos = (1, 2)
    env.step("move_down")
    assert env.state.player_pos == (1, 2)
    assert env.state.time == 2

    # 3. Out of bounds at (-1, 1)
    env.state.player_pos = (0, 1)
    env.step("move_up")
    assert env.state.player_pos == (0, 1)
    assert env.state.time == 3


def test_move_onto_ground_key_keeps_key_on_ground() -> None:
    env = MicroWorldEnv.from_config(_make_base_config())

    env.step("move_up")

    assert env.state.player_pos == (2, 3)
    assert env.state.key_locations["black"] == KeyLocation(
        category="on_ground",
        room_id="BASE",
        pos=(2, 3),
        safe_id=None,
    )
    assert env.state.inventory == set()


def test_closed_or_locked_door_blocks_movement() -> None:
    env = MicroWorldEnv.from_config(_make_base_config())
    env.state.player_pos = (1, 4)

    env.state.door_states["door_bw"] = DoorState(is_open=False, is_locked=False)
    env.step("move_up")
    assert env.state.player_room == "BASE"
    assert env.state.player_pos == (1, 4)

    env.state.door_states["door_bw"] = DoorState(is_open=False, is_locked=True)
    env.step("move_up")
    assert env.state.player_room == "BASE"
    assert env.state.player_pos == (1, 4)


def test_open_door_transfers_and_selects_spawn_by_orientation() -> None:
    config = WorldConfig(
        room_width=10,
        room_height=10,
        walls_by_room={
            "BASE": frozenset(),
            "WHITE_ROOM": frozenset({(5, 5)}),
            "BLACK_ROOM": frozenset({(3, 4)}),
            "GRAY_ROOM": frozenset(),
        },
        doors={
            "door_bw": DoorConfig(
                door_id="door_bw",
                color="white",
                endpoint_a=DoorEndpointConfig("BASE", (0, 4), "vertical"),
                endpoint_b=DoorEndpointConfig("WHITE_ROOM", (5, 4), "horizontal"),
            ),
            "door_bb": DoorConfig(
                door_id="door_bb",
                color="black",
                endpoint_a=DoorEndpointConfig("BASE", (9, 4), "vertical"),
                endpoint_b=DoorEndpointConfig("BLACK_ROOM", (4, 4), "vertical"),
            ),
            "door_bg": DoorConfig(
                door_id="door_bg",
                color="gray",
                endpoint_a=DoorEndpointConfig("BASE", (5, 0), "horizontal"),
                endpoint_b=DoorEndpointConfig("GRAY_ROOM", (5, 4), "horizontal"),
            ),
        },
        safes={
            "safe_1": SafeConfig("safe_1", "BASE", (2, 2), "down"),
            "safe_2": SafeConfig("safe_2", "BASE", (2, 6), "down"),
            "safe_3": SafeConfig("safe_3", "BASE", (6, 2), "right"),
        },
        initial_player_room="BASE",
        initial_player_pos=(1, 4),
        initial_key_locations={
            "black": ("inside_safe", None, None, "safe_1"),
            "white": ("inside_safe", None, None, "safe_2"),
            "gray": ("inside_safe", None, None, "safe_3"),
        },
    )
    env = MicroWorldEnv.from_config(config)

    env.state.player_room = "BASE"
    env.state.player_pos = (5, 1)
    env.state.door_states["door_bg"] = DoorState(is_open=True, is_locked=False)
    env.step("move_left")
    assert env.state.player_room == "GRAY_ROOM"
    assert env.state.player_pos == (5, 5)

    env.state.player_room = "BASE"
    env.state.player_pos = (1, 4)
    env.state.door_states["door_bw"] = DoorState(is_open=True, is_locked=False)
    env.step("move_up")
    assert env.state.player_room == "WHITE_ROOM"
    assert env.state.player_pos == (5, 3)

    env.state.player_room = "BASE"
    env.state.player_pos = (8, 4)
    env.state.door_states["door_bb"] = DoorState(is_open=True, is_locked=False)
    env.step("move_down")
    assert env.state.player_room == "BLACK_ROOM"
    assert env.state.player_pos == (5, 4)


def test_failed_move_increments_time_and_advances_pending_events() -> None:
    env = MicroWorldEnv.from_config(_make_base_config())
    env.state.door_states["door_bw"] = DoorState(is_open=False, is_locked=False)
    env.state.pending_events["door_bw"] = PendingEvent(countdown=3)

    # Move right hits wall at (3, 4), advances time and decrements countdown from 3 -> 2
    env.step("move_right")
    assert env.state.player_pos == (3, 3)
    assert env.state.time == 1
    assert env.state.pending_events["door_bw"].countdown == 2


def test_pending_event_countdown_one_locks_door_and_removes_event() -> None:
    env = MicroWorldEnv.from_config(_make_base_config())
    env.state.door_states["door_bw"] = DoorState(is_open=False, is_locked=False)
    env.state.pending_events["door_bw"] = PendingEvent(countdown=1)

    env.step("move_down")

    assert env.state.time == 1
    assert "door_bw" not in env.state.pending_events
    assert env.state.door_states["door_bw"].is_locked is True
    assert env.state.door_states["door_bw"].is_open is False


def test_two_independent_pending_events_advance_together() -> None:
    env = MicroWorldEnv.from_config(_make_base_config())
    env.state.door_states["door_bw"] = DoorState(is_open=False, is_locked=False)
    env.state.door_states["door_bb"] = DoorState(is_open=False, is_locked=False)
    env.state.pending_events["door_bw"] = PendingEvent(countdown=3)
    env.state.pending_events["door_bb"] = PendingEvent(countdown=1)

    env.step("move_down")

    assert env.state.time == 1
    assert env.state.pending_events["door_bw"].countdown == 2
    assert "door_bb" not in env.state.pending_events
    assert env.state.door_states["door_bb"].is_locked is True


def test_move_without_pending_events_works_normally() -> None:
    env = MicroWorldEnv.from_config(_make_base_config())
    assert env.state.pending_events == {}

    env.step("move_down")

    assert env.state.player_pos == (4, 3)
    assert env.state.time == 1
    assert env.state.pending_events == {}
