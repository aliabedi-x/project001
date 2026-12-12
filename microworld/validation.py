from collections import Counter

from microworld.config import (
    Coord,
    DoorEndpointConfig,
    KeyColor,
    RoomId,
    WorldConfig,
    ALL_KEY_COLORS,
    VALID_ROOMS,
)
from microworld.reachability import endpoint_access_cells, reachable_cells
from microworld.rules import _select_destination_spawn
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

# =============================================================================
# Full-world configuration validation (spec §2, §8.1, §8.3, §10 item 13)
# =============================================================================
#
# validate_invariants() checks a STATE against whatever config it is given,
# and is intentionally permissive about world shape so that small hand-built
# test worlds stay valid. validate_world_config() is the strict gate for
# complete generated worlds: anything entering a dataset must pass it.
#
# §8.3 geometric reachability is checked here (section H). Full-world
# solvability (§8.4) needs a search over the state space and is a separate step.

ROOM_SIZE = 10

# The fixed room graph (§2.1): unordered room pair -> door color.
REQUIRED_DOOR_GRAPH: Counter[tuple[frozenset[RoomId], KeyColor]] = Counter(
    {
        (frozenset({"BASE", "WHITE_ROOM"}), "white"): 1,
        (frozenset({"BASE", "BLACK_ROOM"}), "black"): 1,
        (frozenset({"BASE", "GRAY_ROOM"}), "gray"): 1,
        (frozenset({"WHITE_ROOM", "GRAY_ROOM"}), "gray"): 1,
        (frozenset({"BLACK_ROOM", "GRAY_ROOM"}), "gray"): 1,
    }
)
REQUIRED_SAFE_COUNT = 3
_ORIENTATIONS = frozenset({"horizontal", "vertical"})
_ACCESS_DELTAS: dict[str, Coord] = {"up": (-1, 0), "down": (1, 0), "left": (0, -1), "right": (0, 1)}


class WorldConfigError(ValueError):
    """A WorldConfig violates the full-world contract. `violations` lists every problem found."""

    def __init__(self, violations: list[str]) -> None:
        self.violations = list(violations)
        super().__init__(
            f"{len(violations)} world-config violation(s):\n- " + "\n- ".join(violations)
        )


def _in_room_bounds(config: WorldConfig, pos: object) -> bool:
    return _is_valid_coord(config, pos)


def _axial_neighbor_cells(pos: Coord, orientation: str) -> tuple[Coord, Coord]:
    r, c = pos
    if orientation == "horizontal":
        return ((r, c - 1), (r, c + 1))
    return ((r - 1, c), (r + 1, c))


def validate_world_config(config: WorldConfig) -> None:
    """Strict validation of a complete version-1.1 world. Raises WorldConfigError
    listing ALL violations (not just the first), so a generator can report why
    a candidate was rejected."""
    v: list[str] = []

    # --- A. Rooms and dimensions -------------------------------------------
    if config.room_width != ROOM_SIZE or config.room_height != ROOM_SIZE:
        v.append(f"rooms must be {ROOM_SIZE}x{ROOM_SIZE}, got {config.room_height}x{config.room_width}")
    if set(config.walls_by_room.keys()) != set(VALID_ROOMS):
        v.append(f"walls_by_room must have exactly the rooms {sorted(VALID_ROOMS)}")
    for room, walls in config.walls_by_room.items():
        for w in walls:
            if not _in_room_bounds(config, w):
                v.append(f"wall {w} in {room} is out of bounds")

    # --- B. Doors and the fixed graph ----------------------------------------
    graph: Counter[tuple[frozenset[RoomId], KeyColor]] = Counter()
    for door_id, d in config.doors.items():
        if d.door_id != door_id:
            v.append(f"door key {door_id!r} does not match door_id {d.door_id!r}")
        if d.color not in ALL_KEY_COLORS:
            v.append(f"door {door_id}: invalid color {d.color!r}")
        for name, ep in (("endpoint_a", d.endpoint_a), ("endpoint_b", d.endpoint_b)):
            if ep.room_id not in VALID_ROOMS:
                v.append(f"door {door_id} {name}: invalid room {ep.room_id!r}")
            if not _in_room_bounds(config, ep.pos):
                v.append(f"door {door_id} {name}: position {ep.pos} out of bounds")
            if ep.orientation not in _ORIENTATIONS:
                v.append(f"door {door_id} {name}: invalid orientation {ep.orientation!r}")
        if d.endpoint_a.room_id == d.endpoint_b.room_id:
            v.append(f"door {door_id}: both endpoints are in {d.endpoint_a.room_id} (no internal doors in v1.1)")
        graph[(frozenset({d.endpoint_a.room_id, d.endpoint_b.room_id}), d.color)] += 1
    if len(config.doors) != sum(REQUIRED_DOOR_GRAPH.values()):
        v.append(f"expected exactly {sum(REQUIRED_DOOR_GRAPH.values())} logical doors, got {len(config.doors)}")
    if graph != REQUIRED_DOOR_GRAPH:
        missing = REQUIRED_DOOR_GRAPH - graph
        extra = graph - REQUIRED_DOOR_GRAPH
        if missing:
            v.append("door graph missing: " + ", ".join(f"{'-'.join(sorted(p))} ({c})" for p, c in sorted(missing, key=str)))
        if extra:
            v.append("door graph unexpected: " + ", ".join(f"{'-'.join(sorted(p))} ({c})" for p, c in sorted(extra, key=str)))

    # --- C. Safes -------------------------------------------------------------
    if len(config.safes) != REQUIRED_SAFE_COUNT:
        v.append(f"expected exactly {REQUIRED_SAFE_COUNT} safes, got {len(config.safes)}")
    for safe_id, s in config.safes.items():
        if s.safe_id != safe_id:
            v.append(f"safe key {safe_id!r} does not match safe_id {s.safe_id!r}")
        if s.room_id != "BASE":
            v.append(f"safe {safe_id} must be in BASE, is in {s.room_id!r}")
        if not _in_room_bounds(config, s.pos):
            v.append(f"safe {safe_id}: position {s.pos} out of bounds")
        if s.access_side not in _ACCESS_DELTAS:
            v.append(f"safe {safe_id}: invalid access side {s.access_side!r}")

    # --- D. Solid placement: walls, door endpoints, safes never overlap -------
    occupant: dict[tuple[RoomId, Coord], str] = {}

    def place(room: RoomId, pos: Coord, label: str) -> None:
        key = (room, pos)
        if key in occupant:
            v.append(f"overlap in {room} at {pos}: {occupant[key]} and {label}")
        else:
            occupant[key] = label

    for room, walls in config.walls_by_room.items():
        for w in sorted(walls):
            place(room, w, "wall")
    for door_id in sorted(config.doors):
        d = config.doors[door_id]
        place(d.endpoint_a.room_id, d.endpoint_a.pos, f"door {door_id} endpoint_a")
        place(d.endpoint_b.room_id, d.endpoint_b.pos, f"door {door_id} endpoint_b")
    for safe_id in sorted(config.safes):
        s = config.safes[safe_id]
        place(s.room_id, s.pos, f"safe {safe_id}")

    def traversable(room: RoomId, pos: Coord) -> bool:
        return _in_room_bounds(config, pos) and (room, pos) not in occupant

    # --- E. Door access / destination spawn -------------------------------------
    # Spawn candidates (§4) are exactly the two axial neighbors (right/left or
    # above/below), and access (§2.4) uses the same two cells, so "at least one
    # valid axial neighbor" covers both requirements for every endpoint.
    for door_id in sorted(config.doors):
        d = config.doors[door_id]
        for name, ep in (("endpoint_a", d.endpoint_a), ("endpoint_b", d.endpoint_b)):
            if ep.orientation not in _ORIENTATIONS or not _in_room_bounds(config, ep.pos):
                continue  # already reported
            if not any(traversable(ep.room_id, n) for n in _axial_neighbor_cells(ep.pos, ep.orientation)):
                v.append(f"door {door_id} {name} in {ep.room_id} at {ep.pos}: no valid axial access/spawn cell")

    # --- F. Safe access cells ---------------------------------------------------
    for safe_id in sorted(config.safes):
        s = config.safes[safe_id]
        if s.access_side not in _ACCESS_DELTAS or not _in_room_bounds(config, s.pos):
            continue
        dr, dc = _ACCESS_DELTAS[s.access_side]
        access = (s.pos[0] + dr, s.pos[1] + dc)
        if not traversable(s.room_id, access):
            v.append(f"safe {safe_id}: access cell {access} ({s.access_side}) is not traversable")

    # --- G. Initial state (§8.1) ------------------------------------------------
    for door_id in sorted(config.doors):
        d = config.doors[door_id]
        if d.initial_is_open or not d.initial_is_locked:
            v.append(f"door {door_id} must start closed and locked")
    for safe_id in sorted(config.safes):
        if config.safes[safe_id].initial_is_open:
            v.append(f"safe {safe_id} must start closed")

    if config.initial_player_room != "BASE":
        v.append(f"player must start in BASE, not {config.initial_player_room!r}")
    elif not traversable("BASE", config.initial_player_pos):
        v.append(f"player start {config.initial_player_pos} is not a traversable BASE cell")

    if set(config.initial_key_locations.keys()) != set(ALL_KEY_COLORS):
        v.append("initial_key_locations must have exactly black, white and gray")
    keys_in_safe: dict[str, list[str]] = {sid: [] for sid in config.safes}
    for color in sorted(config.initial_key_locations):
        loc = config.initial_key_locations[color]
        category, room, pos, safe_id = loc
        if category != "inside_safe" or room is not None or pos is not None:
            v.append(f"key {color} must start inside a safe (got {category!r})")
            continue
        if safe_id not in config.safes:
            v.append(f"key {color} references unknown safe {safe_id!r}")
            continue
        keys_in_safe[safe_id].append(color)
    for safe_id in sorted(keys_in_safe):
        held = keys_in_safe[safe_id]
        if len(held) != 1:
            v.append(f"safe {safe_id} must start with exactly one key, has {held}")
        # SafeConfig.initial_stored_key duplicates initial_key_locations (the
        # source WorldState.from_config actually uses). They must not disagree.
        declared = config.safes[safe_id].initial_stored_key
        if declared is not None and held != [declared]:
            v.append(f"safe {safe_id}: initial_stored_key={declared!r} disagrees with initial_key_locations {held}")

    # --- H. Geometric reachability (§8.3) --------------------------------------
    # Only meaningful on a structurally valid map, so it runs only if A–G passed.
    if not v:
        v.extend(_reachability_violations(config))

    if v:
        raise WorldConfigError(v)


def _reachability_violations(config: WorldConfig) -> list[str]:
    """§8.3 on a structurally valid config.

    H1 (key-free BASE access): from the initial player position, every safe's
    access cell and at least one access cell of every BASE door endpoint are
    reachable.

    H2 (intra-room doorway routes): for every ordered pair of distinct
    endpoints (e_i, e_j) in the same room, at least one access cell of e_j is
    reachable from Spawn(e_i), the deterministic cell the simulator places the
    player on when entering through e_i. An isolated fallback side of a door
    is allowed; an isolated *spawn* side is not.

    Returning through the same endpoint needs no check: Spawn(e) is an axial
    neighbor of e, so it is always one of e's own access cells.
    """
    v: list[str] = []

    # H1
    start_region = reachable_cells(config, "BASE", config.initial_player_pos)
    for safe_id in sorted(config.safes):
        s = config.safes[safe_id]
        dr, dc = _ACCESS_DELTAS[s.access_side]
        access = (s.pos[0] + dr, s.pos[1] + dc)
        if access not in start_region:
            v.append(f"safe {safe_id}: access cell {access} is not reachable from the player start")

    endpoints_by_room: dict[RoomId, list[tuple[str, str, DoorEndpointConfig]]] = {room: [] for room in VALID_ROOMS}
    for door_id in sorted(config.doors):
        d = config.doors[door_id]
        endpoints_by_room[d.endpoint_a.room_id].append((door_id, "endpoint_a", d.endpoint_a))
        endpoints_by_room[d.endpoint_b.room_id].append((door_id, "endpoint_b", d.endpoint_b))

    for door_id, name, ep in endpoints_by_room["BASE"]:
        if not endpoint_access_cells(config, ep) & start_region:
            v.append(f"door {door_id} {name} in BASE: no access cell reachable from the player start")

    # H2
    for room in sorted(VALID_ROOMS):
        eps = endpoints_by_room[room]
        for door_i, name_i, ep_i in eps:
            spawn = _select_destination_spawn(config, ep_i)
            assert spawn is not None  # guaranteed by section E
            region = reachable_cells(config, room, spawn)
            for door_j, name_j, ep_j in eps:
                if door_j == door_i:
                    continue
                if not endpoint_access_cells(config, ep_j) & region:
                    v.append(
                        f"{room}: from spawn {spawn} of door {door_i} {name_i}, "
                        f"no access cell of door {door_j} {name_j} is reachable"
                    )
    return v
