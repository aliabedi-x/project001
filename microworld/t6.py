from microworld.state import (
    DoorState,
    KeyLocation,
    PendingEvent,
    SafeState,
    WorldState,
)


def make_sample_state() -> WorldState:
    return WorldState(
        time=5,
        player_room="BASE",
        player_pos=(2, 3),
        key_locations={
            "white": KeyLocation(category="carried"),
            "black": KeyLocation(category="on_ground", room_id="BASE", pos=(4, 4)),
            "gray": KeyLocation(category="inside_safe", safe_id="safe_1"),
        },
        door_states={
            "door_bw": DoorState(is_open=False, is_locked=False),
            "door_bb": DoorState(is_open=False, is_locked=True),
        },
        safe_states={
            "safe_1": SafeState(is_open=False),
        },
        pending_events={
            "door_bw": PendingEvent(countdown=2),
        },
    )


def test_clone_initial_equality() -> None:
    s1 = make_sample_state()
    s2 = s1.clone()

    assert s2 == s1
    assert s2 is not s1
    assert s2.key_locations is not s1.key_locations
    assert s2.door_states is not s1.door_states
    assert s2.safe_states is not s1.safe_states
    assert s2.pending_events is not s1.pending_events

    for color in s1.key_locations:
        assert s2.key_locations[color] is not s1.key_locations[color]
    for door_id in s1.door_states:
        assert s2.door_states[door_id] is not s1.door_states[door_id]
    for safe_id in s1.safe_states:
        assert s2.safe_states[safe_id] is not s1.safe_states[safe_id]
    for door_id in s1.pending_events:
        assert s2.pending_events[door_id] is not s1.pending_events[door_id]


def test_clone_mutation_isolation() -> None:
    s1 = make_sample_state()
    s2 = s1.clone()

    s2.time = 99
    s2.player_room = "WHITE_ROOM"
    s2.player_pos = (8, 8)
    s2.door_states["door_bw"].is_open = True
    s2.safe_states["safe_1"].is_open = True
    s2.key_locations["black"].room_id = "WHITE_ROOM"
    s2.key_locations["black"].pos = (1, 1)
    s2.key_locations["gray"].category = "carried"
    s2.key_locations["gray"].safe_id = None
    s2.pending_events["door_bw"].countdown = 1
    s2.pending_events["door_bb"] = PendingEvent(countdown=3)

    assert s1.time == 5
    assert s1.player_room == "BASE"
    assert s1.player_pos == (2, 3)
    assert s1.door_states["door_bw"].is_open is False
    assert s1.safe_states["safe_1"].is_open is False
    assert s1.key_locations["black"].room_id == "BASE"
    assert s1.key_locations["black"].pos == (4, 4)
    assert s1.key_locations["gray"].category == "inside_safe"
    assert s1.key_locations["gray"].safe_id == "safe_1"
    assert s1.inventory == {"white"}
    assert s1.stored_key_in_safe("safe_1") == "gray"
    assert s1.pending_events["door_bw"].countdown == 2
    assert "door_bb" not in s1.pending_events


def test_original_mutation_isolation() -> None:
    s1 = make_sample_state()
    s2 = s1.clone()

    s1.time = 42
    s1.player_room = "GRAY_ROOM"
    s1.player_pos = (0, 0)
    s1.door_states["door_bb"].is_locked = False
    s1.door_states["door_bb"].is_open = True
    s1.safe_states["safe_1"].is_open = True
    s1.key_locations["white"].category = "on_ground"
    s1.key_locations["white"].room_id = "GRAY_ROOM"
    s1.key_locations["white"].pos = (5, 5)
    del s1.pending_events["door_bw"]

    assert s2.time == 5
    assert s2.player_room == "BASE"
    assert s2.player_pos == (2, 3)
    assert s2.door_states["door_bb"].is_locked is True
    assert s2.door_states["door_bb"].is_open is False
    assert s2.safe_states["safe_1"].is_open is False
    assert s2.key_locations["white"].category == "carried"
    assert s2.key_locations["white"].room_id is None
    assert s2.key_locations["white"].pos is None
    assert s2.inventory == {"white"}
    assert s2.pending_events["door_bw"].countdown == 2