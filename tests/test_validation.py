import pytest

from microworld.config import (
    DoorConfig,
    DoorEndpointConfig,
    SafeConfig,
    WorldConfig,
)
from microworld.state import (
    DoorState,
    KeyLocation,
    PendingEvent,
    SafeState,
    WorldState,
)
from microworld.validation import validate_invariants


def _make_config() -> WorldConfig:
    return WorldConfig(
        room_width=10,
        room_height=10,
        walls_by_room={
            "BASE": frozenset({(3, 4), (0, 5)}),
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
            "safe_1": SafeConfig(
                safe_id="safe_1",
                room_id="BASE",
                pos=(2, 2),
                access_side="down",
            ),
            "safe_2": SafeConfig(
                safe_id="safe_2",
                room_id="BASE",
                pos=(2, 6),
                access_side="down",
            ),
            "safe_3": SafeConfig(
                safe_id="safe_3",
                room_id="BASE",
                pos=(6, 2),
                access_side="right",
            ),
        },
        initial_player_room="BASE",
        initial_player_pos=(1, 1),
        initial_key_locations={
            "black": ("inside_safe", None, None, "safe_1"),
            "white": ("inside_safe", None, None, "safe_2"),
            "gray": ("inside_safe", None, None, "safe_3"),
        },
    )


def _make_valid_state() -> WorldState:
    return WorldState(
        time=1,
        player_room="BASE",
        player_pos=(1, 1),
        key_locations={
            "black": KeyLocation(category="inside_safe", safe_id="safe_1"),
            "white": KeyLocation(category="on_ground", room_id="BASE", pos=(5, 5)),
            "gray": KeyLocation(category="carried"),
        },
        door_states={
            "door_bw": DoorState(is_open=False, is_locked=True),
        },
        safe_states={
            "safe_1": SafeState(is_open=False),
            "safe_2": SafeState(is_open=False),
            "safe_3": SafeState(is_open=False),
        },
        pending_events={},
    )


def test_valid_state_accepted() -> None:
    config = _make_config()
    state = _make_valid_state()
    validate_invariants(config, state)


def test_door_cannot_be_both_open_and_locked() -> None:
    config = _make_config()
    state = _make_valid_state()
    state.door_states["door_bw"] = DoorState(is_open=True, is_locked=True)

    with pytest.raises(ValueError, match="cannot be both locked and open"):
        validate_invariants(config, state)


def test_invalid_pending_event_rejected() -> None:
    config = _make_config()
    state = _make_valid_state()
    state.door_states["door_bw"] = DoorState(is_open=False, is_locked=False)
    state.pending_events["door_bw"] = PendingEvent(countdown=0)

    with pytest.raises(ValueError, match="PendingEvent for door 'door_bw'"):
        validate_invariants(config, state)


def test_carried_key_with_ground_location_rejected() -> None:
    config = _make_config()
    state = _make_valid_state()
    state.key_locations["gray"] = KeyLocation(
        category="carried",
        room_id="BASE",
        pos=(1, 1),
    )

    with pytest.raises(ValueError, match="Carried key 'gray'"):
        validate_invariants(config, state)


def test_two_keys_in_same_safe_rejected() -> None:
    config = _make_config()
    state = _make_valid_state()
    state.key_locations["white"] = KeyLocation(category="inside_safe", safe_id="safe_1")

    with pytest.raises(ValueError, match="holds more than one key"):
        validate_invariants(config, state)


def test_player_on_obstacle_or_out_of_bounds_rejected() -> None:
    config = _make_config()

    state_on_wall = _make_valid_state()
    state_on_wall.player_pos = (3, 4)
    with pytest.raises(ValueError, match="non-traversable cell"):
        validate_invariants(config, state_on_wall)

    state_out_of_bounds = _make_valid_state()
    state_out_of_bounds.player_pos = (10, 1)
    with pytest.raises(ValueError, match="out of bounds"):
        validate_invariants(config, state_out_of_bounds)


def test_fractional_coordinates_rejected() -> None:
    config = _make_config()

    state_player_float = _make_valid_state()
    state_player_float.player_pos = (1.5, 2.5)  # type: ignore[assignment]
    with pytest.raises(ValueError, match="out of bounds"):
        validate_invariants(config, state_player_float)

    state_key_float = _make_valid_state()
    state_key_float.key_locations["white"] = KeyLocation(
        category="on_ground",
        room_id="BASE",
        pos=(1.5, 2.0),  # type: ignore[assignment]
    )
    with pytest.raises(ValueError, match="valid integer pos"):
        validate_invariants(config, state_key_float)