import pytest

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


def _make_config() -> WorldConfig:
    return WorldConfig(
        room_width=10,
        room_height=10,
        walls_by_room={
            "BASE": frozenset({(3, 4)}),
            "WHITE_ROOM": frozenset(),
            "BLACK_ROOM": frozenset(),
            "GRAY_ROOM": frozenset(),
        },
        doors={
            "door_bw": DoorConfig(
                door_id="door_bw",
                color="white",
                endpoint_a=DoorEndpointConfig("BASE", (0, 4), "vertical"),
                endpoint_b=DoorEndpointConfig("WHITE_ROOM", (5, 0), "horizontal"),
            )
        },
        safes={
            "safe_1": SafeConfig("safe_1", "BASE", (2, 2), "down"),
            "safe_2": SafeConfig("safe_2", "BASE", (2, 6), "down"),
            "safe_3": SafeConfig("safe_3", "BASE", (6, 2), "right"),
        },
        initial_player_room="BASE",
        initial_player_pos=(1, 1),
        initial_key_locations={
            "black": ("inside_safe", None, None, "safe_1"),
            "white": ("inside_safe", None, None, "safe_2"),
            "gray": ("inside_safe", None, None, "safe_3"),
        },
    )


def _make_invalid_config() -> WorldConfig:
    return WorldConfig(
        room_width=10,
        room_height=10,
        walls_by_room={
            "BASE": frozenset({(1, 1)}),
            "WHITE_ROOM": frozenset(),
            "BLACK_ROOM": frozenset(),
            "GRAY_ROOM": frozenset(),
        },
        doors={
            "door_bw": DoorConfig(
                door_id="door_bw",
                color="white",
                endpoint_a=DoorEndpointConfig("BASE", (0, 4), "vertical"),
                endpoint_b=DoorEndpointConfig("WHITE_ROOM", (5, 0), "horizontal"),
            )
        },
        safes={
            "safe_1": SafeConfig("safe_1", "BASE", (2, 2), "down"),
            "safe_2": SafeConfig("safe_2", "BASE", (2, 6), "down"),
            "safe_3": SafeConfig("safe_3", "BASE", (6, 2), "right"),
        },
        initial_player_room="BASE",
        initial_player_pos=(1, 1),
        initial_key_locations={
            "black": ("inside_safe", None, None, "safe_1"),
            "white": ("inside_safe", None, None, "safe_2"),
            "gray": ("inside_safe", None, None, "safe_3"),
        },
    )


def test_reset_restores_initial_state_after_mutations() -> None:
    config = _make_config()
    env = MicroWorldEnv.from_config(config)
    expected_initial = env.state.clone()

    env.state.time = 15
    env.state.player_room = "WHITE_ROOM"
    env.state.player_pos = (5, 5)
    env.state.key_locations["gray"] = KeyLocation(category="carried")
    env.state.door_states["door_bw"] = DoorState(is_open=False, is_locked=False)
    env.state.safe_states["safe_1"] = SafeState(is_open=True)
    env.state.pending_events["door_bw"] = PendingEvent(countdown=2)

    restored = env.reset()

    assert restored == expected_initial
    assert env.state == expected_initial
    assert env.state.time == 0
    assert env.state.pending_events == {}


def test_consecutive_resets_produce_equal_but_independent_states() -> None:
    config = _make_config()
    env = MicroWorldEnv.from_config(config)

    first = env.reset()
    second = env.reset()

    assert first == second
    assert first is not second
    assert first.key_locations is not second.key_locations
    assert first.door_states is not second.door_states
    assert first.safe_states is not second.safe_states
    assert first.pending_events is not second.pending_events
    assert first.key_locations["black"] is not second.key_locations["black"]


def test_mutating_returned_state_does_not_affect_env_state() -> None:
    config = _make_config()
    env = MicroWorldEnv.from_config(config)

    returned = env.reset()
    returned.time = 99
    returned.player_room = "BLACK_ROOM"
    returned.player_pos = (7, 7)
    returned.key_locations["black"] = KeyLocation(category="carried")
    returned.door_states["door_bw"] = DoorState(is_open=False, is_locked=False)
    returned.safe_states["safe_1"] = SafeState(is_open=True)
    returned.pending_events["door_bw"] = PendingEvent(countdown=3)

    assert env.state.time == 0
    assert env.state.player_room == "BASE"
    assert env.state.player_pos == (1, 1)
    assert env.state.key_locations["black"].category == "inside_safe"
    assert env.state.door_states["door_bw"].is_locked is True
    assert env.state.safe_states["safe_1"].is_open is False
    assert env.state.pending_events == {}


def test_failed_validation_preserves_previous_env_state() -> None:
    config = _make_config()
    env = MicroWorldEnv.from_config(config)

    env.state.time = 7
    env.state.player_pos = (4, 4)
    env.state.safe_states["safe_2"] = SafeState(is_open=True)
    snapshot_before_failed_reset = env.state.clone()

    env.config = _make_invalid_config()

    with pytest.raises(ValueError):
        env.reset(validate=True)

    assert env.state == snapshot_before_failed_reset