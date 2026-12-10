from microworld.config import (
    Coord,
    RoomId,
    WorldConfig,
    ALL_KEY_COLORS,
    VALID_ROOMS,
)
from microworld.state import WorldState

MAX_RELOCK_COUNTDOWN = 3


def _is_strict_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_valid_coord(config: WorldConfig, pos: object) -> bool:
    if not isinstance(pos, tuple) or len(pos) != 2:
        return False
    r, c = pos
    if not _is_strict_int(r) or not _is_strict_int(c):
        return False
    return 0 <= r < config.room_height and 0 <= c < config.room_width


def _solid_cells_in_room(config: WorldConfig, room_id: RoomId) -> set[Coord]:
    solids: set[Coord] = set(config.walls_by_room.get(room_id, ()))
    for door_cfg in config.doors.values():
        for ep in (door_cfg.endpoint_a, door_cfg.endpoint_b):
            if ep.room_id == room_id:
                solids.add(ep.pos)
    for safe_cfg in config.safes.values():
        if safe_cfg.room_id == room_id:
            solids.add(safe_cfg.pos)
    return solids


def validate_invariants(config: WorldConfig, state: WorldState) -> None:
    if not _is_strict_int(state.time) or state.time < 0:
        raise ValueError(f"Invalid simulation time: {state.time!r}")

    # I5: Player room, valid integer bounds, and non-solid occupancy
    if state.player_room not in VALID_ROOMS:
        raise ValueError(f"Invalid player_room: {state.player_room!r}")
    if not _is_valid_coord(config, state.player_pos):
        raise ValueError(f"Player position invalid or out of bounds: {state.player_pos!r}")
    if state.player_pos in _solid_cells_in_room(config, state.player_room):
        raise ValueError(
            f"Player occupies non-traversable cell {state.player_pos} in {state.player_room}"
        )

    # Key set and KeyLocation rules (I3, I4, and canonical representation)
    if set(state.key_locations.keys()) != set(ALL_KEY_COLORS):
        raise ValueError(
            f"Expected exact key set {ALL_KEY_COLORS}, got {tuple(state.key_locations.keys())}"
        )

    safe_key_counts: dict[str, int] = {safe_id: 0 for safe_id in config.safes}

    for color, loc in state.key_locations.items():
        if loc.category == "carried":
            if loc.room_id is not None or loc.pos is not None or loc.safe_id is not None:
                raise ValueError(
                    f"Carried key '{color}' must have room_id=None, pos=None, and safe_id=None"
                )
        elif loc.category == "on_ground":
            if loc.room_id not in VALID_ROOMS or not _is_valid_coord(config, loc.pos) or loc.safe_id is not None:
                raise ValueError(
                    f"Ground key '{color}' requires valid room_id and valid integer pos, with safe_id=None"
                )
            assert loc.room_id is not None and loc.pos is not None
            if loc.pos in _solid_cells_in_room(config, loc.room_id):
                raise ValueError(
                    f"Ground key '{color}' overlaps non-traversable cell {loc.pos} in {loc.room_id}"
                )
        elif loc.category == "inside_safe":
            if loc.safe_id is None or loc.safe_id not in config.safes:
                raise ValueError(
                    f"Key '{color}' inside_safe references unknown safe_id: {loc.safe_id!r}"
                )
            if loc.safe_id not in state.safe_states:
                raise ValueError(f"Missing SafeState for safe_id: {loc.safe_id!r}")
            if loc.room_id is not None or loc.pos is not None:
                raise ValueError(
                    f"Key '{color}' inside_safe must have room_id=None and pos=None"
                )
            safe_key_counts[loc.safe_id] += 1
            if safe_key_counts[loc.safe_id] > 1:
                raise ValueError(f"Safe '{loc.safe_id}' holds more than one key")
        else:
            raise ValueError(f"Unknown KeyLocation category for '{color}': {loc.category!r}")

    # Door references and I1 (not both locked and open)
    if set(state.door_states.keys()) != set(config.doors.keys()):
        raise ValueError("door_states keys do not match config.doors keys")

    for door_id, d_state in state.door_states.items():
        if not isinstance(d_state.is_open, bool) or not isinstance(d_state.is_locked, bool):
            raise ValueError(f"Door '{door_id}' is_open and is_locked must be bool")
        if d_state.is_locked and d_state.is_open:
            raise ValueError(f"Door '{door_id}' cannot be both locked and open")

    # Safe references
    if set(state.safe_states.keys()) != set(config.safes.keys()):
        raise ValueError("safe_states keys do not match config.safes keys")

    for safe_id, s_state in state.safe_states.items():
        if not isinstance(s_state.is_open, bool):
            raise ValueError(f"Safe '{safe_id}' is_open must be bool")

    # I2: PendingEvent countdown range, strict int type, and door state consistency
    for door_id, event in state.pending_events.items():
        if door_id not in state.door_states:
            raise ValueError(f"PendingEvent references unknown door_id: {door_id!r}")
        if not _is_strict_int(event.countdown) or not (1 <= event.countdown <= MAX_RELOCK_COUNTDOWN):
            raise ValueError(
                f"PendingEvent for door '{door_id}' must have int countdown in [1, {MAX_RELOCK_COUNTDOWN}], got {event.countdown!r}"
            )
        d_state = state.door_states[door_id]
        if d_state.is_open or d_state.is_locked:
            raise ValueError(
                f"PendingEvent on door '{door_id}' requires door to be closed and unlocked"
            )