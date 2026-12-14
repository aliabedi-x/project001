from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Union

from microworld.config import (
    AccessSide,
    Coord,
    DoorConfig,
    DoorEndpointConfig,
    KeyColor,
    Orientation,
    RoomId,
    SafeConfig,
    WorldConfig,
)
from microworld.state import KeyLocation, PendingEvent, WorldState

MoveAction = Literal["move_up", "move_down", "move_left", "move_right"]
OpenCloseAction = Literal["open", "close"]
InteractionAction = Literal["open", "close", "unlock"]
SimpleAction = Union[MoveAction, InteractionAction]


@dataclass(frozen=True)
class PickUpAction:
    color: KeyColor


@dataclass(frozen=True)
class DropAction:
    color: KeyColor


Action = Union[SimpleAction, PickUpAction, DropAction]

MOVE_DELTAS: dict[MoveAction, Coord] = {
    "move_up": (-1, 0),
    "move_down": (1, 0),
    "move_left": (0, -1),
    "move_right": (0, 1),
}

ACCESS_DELTAS: dict[AccessSide, Coord] = {
    "up": (-1, 0),
    "down": (1, 0),
    "left": (0, -1),
    "right": (0, 1),
}


def _in_bounds(config: WorldConfig, pos: Coord) -> bool:
    r, c = pos
    return 0 <= r < config.room_height and 0 <= c < config.room_width


def _is_solid(config: WorldConfig, room_id: RoomId, pos: Coord) -> bool:
    if pos in config.walls_by_room.get(room_id, ()):
        return True
    for safe_cfg in config.safes.values():
        if safe_cfg.room_id == room_id and safe_cfg.pos == pos:
            return True
    return False


def _find_door_endpoint_at(
    config: WorldConfig, room_id: RoomId, pos: Coord
) -> tuple[DoorConfig, DoorEndpointConfig, DoorEndpointConfig] | None:
    for door_cfg in config.doors.values():
        if door_cfg.endpoint_a.room_id == room_id and door_cfg.endpoint_a.pos == pos:
            return door_cfg, door_cfg.endpoint_a, door_cfg.endpoint_b
        if door_cfg.endpoint_b.room_id == room_id and door_cfg.endpoint_b.pos == pos:
            return door_cfg, door_cfg.endpoint_b, door_cfg.endpoint_a
    return None


def _is_valid_spawn_cell(config: WorldConfig, room_id: RoomId, pos: Coord) -> bool:
    if not _in_bounds(config, pos):
        return False
    if _is_solid(config, room_id, pos):
        return False
    if _find_door_endpoint_at(config, room_id, pos) is not None:
        return False
    return True


def _select_destination_spawn(
    config: WorldConfig, dest_endpoint: DoorEndpointConfig
) -> Coord | None:
    r, c = dest_endpoint.pos
    orientation: Orientation = dest_endpoint.orientation
    if orientation == "horizontal":
        candidates: tuple[Coord, Coord] = ((r, c + 1), (r, c - 1))
    else:
        candidates = ((r - 1, c), (r + 1, c))

    for cand in candidates:
        if _is_valid_spawn_cell(config, dest_endpoint.room_id, cand):
            return cand
    return None


def _safe_access_cell(safe_cfg: SafeConfig) -> Coord:
    dr, dc = ACCESS_DELTAS[safe_cfg.access_side]
    return (safe_cfg.pos[0] + dr, safe_cfg.pos[1] + dc)


def _manhattan_distance(a: Coord, b: Coord) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def apply_local_move(config: WorldConfig, state: WorldState, action: MoveAction) -> None:
    dr, dc = MOVE_DELTAS[action]
    target_pos: Coord = (state.player_pos[0] + dr, state.player_pos[1] + dc)

    if not _in_bounds(config, target_pos):
        return

    door_match = _find_door_endpoint_at(config, state.player_room, target_pos)
    if door_match is not None:
        door_cfg, src_ep, dst_ep = door_match
        # §4 condition 1 / §2.4: crossing only from an axial neighbor of the
        # source endpoint; moving into a door cell from an unrelated side fails.
        if state.player_pos not in _axial_neighbors(src_ep):
            return
        door_state = state.door_states[door_cfg.door_id]
        if door_state.is_locked or not door_state.is_open:
            return
        spawn_pos = _select_destination_spawn(config, dst_ep)
        if spawn_pos is None:
            return
        state.player_room = dst_ep.room_id
        state.player_pos = spawn_pos
        return

    if _is_solid(config, state.player_room, target_pos):
        return

    state.player_pos = target_pos


def apply_pick_up(
    config: WorldConfig, state: WorldState, color: KeyColor
) -> bool:
    loc = state.key_locations.get(color)
    if loc is None or loc.category == "carried":
        return False

    if loc.category == "on_ground":
        if (
            loc.room_id == state.player_room
            and loc.pos is not None
            and _manhattan_distance(state.player_pos, loc.pos) <= 1
        ):
            state.key_locations[color] = KeyLocation(category="carried")
            return True
        return False

    if loc.category == "inside_safe" and loc.safe_id is not None:
        safe_cfg = config.safes.get(loc.safe_id)
        safe_state = state.safe_states.get(loc.safe_id)
        if (
            safe_cfg is not None
            and safe_state is not None
            and safe_cfg.room_id == state.player_room
            and safe_state.is_open
            and state.player_pos == _safe_access_cell(safe_cfg)
        ):
            state.key_locations[color] = KeyLocation(category="carried")
            return True
        return False

    return False


def apply_drop(
    config: WorldConfig, state: WorldState, color: KeyColor
) -> bool:
    loc = state.key_locations.get(color)
    if loc is None or loc.category != "carried":
        return False

    eligible_safe_ids: list[str] = []
    for safe_id, safe_cfg in config.safes.items():
        safe_state = state.safe_states.get(safe_id)
        if (
            safe_state is not None
            and safe_cfg.room_id == state.player_room
            and safe_state.is_open
            and state.stored_key_in_safe(safe_id) is None
            and state.player_pos == _safe_access_cell(safe_cfg)
        ):
            eligible_safe_ids.append(safe_id)

    if eligible_safe_ids:
        chosen_safe_id = min(eligible_safe_ids)
        state.key_locations[color] = KeyLocation(
            category="inside_safe",
            safe_id=chosen_safe_id,
        )
    else:
        state.key_locations[color] = KeyLocation(
            category="on_ground",
            room_id=state.player_room,
            pos=state.player_pos,
        )

    return True


def advance_pending_events(state: WorldState) -> None:
    completed_door_ids: list[str] = []
    for door_id, event in state.pending_events.items():
        event.countdown -= 1
        if event.countdown <= 0:
            door_state = state.door_states.get(door_id)
            if door_state is not None and not door_state.is_open:
                door_state.is_locked = True
            completed_door_ids.append(door_id)

    for door_id in completed_door_ids:
        del state.pending_events[door_id]


def apply_remote_and_delayed_phases(
    config: WorldConfig,
    state: WorldState,
    pre_existing_event_ids: set[str],
    directly_opened_doors: set[str],
    directly_closed_doors: set[str],
) -> None:
    opened_colors = {
        config.doors[d_id].color
        for d_id in directly_opened_doors
        if d_id in config.doors
    }
    closed_colors = {
        config.doors[d_id].color
        for d_id in directly_closed_doors
        if d_id in config.doors
    }

    remotely_opened_doors: set[str] = set()
    for door_id in sorted(config.doors.keys()):
        door_cfg = config.doors[door_id]
        door_state = state.door_states[door_id]
        if door_state.is_locked:
            continue
        if door_id not in directly_opened_doors and door_cfg.color in opened_colors:
            if not door_state.is_open:
                door_state.is_open = True
                remotely_opened_doors.add(door_id)
        elif (
            door_id not in directly_closed_doors
            and door_cfg.color in closed_colors
        ):
            if door_state.is_open:
                door_state.is_open = False

    newly_created_event_ids: set[str] = set()
    for door_id in directly_opened_doors | remotely_opened_doors:
        state.pending_events.pop(door_id, None)

    for door_id in sorted(directly_closed_doors):
        state.pending_events[door_id] = PendingEvent(countdown=3)
        newly_created_event_ids.add(door_id)

    completed_door_ids: list[str] = []
    for door_id in sorted(pre_existing_event_ids):
        if door_id in newly_created_event_ids:
            continue
        event = state.pending_events.get(door_id)
        if event is None:
            continue
        event.countdown -= 1
        if event.countdown <= 0:
            door_state = state.door_states.get(door_id)
            if door_state is not None and not door_state.is_open:
                door_state.is_locked = True
            completed_door_ids.append(door_id)

    for door_id in completed_door_ids:
        del state.pending_events[door_id]


def _axial_neighbors(endpoint: DoorEndpointConfig) -> tuple[Coord, Coord]:
    r, c = endpoint.pos
    if endpoint.orientation == "horizontal":
        return ((r, c - 1), (r, c + 1))
    return ((r - 1, c), (r + 1, c))


def _is_door_accessible_from_snapshot(
    config: WorldConfig, state: WorldState, door_cfg: DoorConfig
) -> bool:
    for endpoint in (door_cfg.endpoint_a, door_cfg.endpoint_b):
        if endpoint.room_id != state.player_room:
            continue
        for neighbor in _axial_neighbors(endpoint):
            if neighbor == state.player_pos and _is_valid_spawn_cell(
                config, endpoint.room_id, neighbor
            ):
                return True
    return False


def apply_unlock(config: WorldConfig, state: WorldState) -> set[str]:
    carried_colors = set(state.inventory)
    eligible_door_ids: list[str] = []

    for door_id in sorted(config.doors.keys()):
        door_cfg = config.doors[door_id]
        door_state = state.door_states.get(door_id)
        if door_state is None or not door_state.is_locked:
            continue
        if door_cfg.color not in carried_colors:
            continue
        if _is_door_accessible_from_snapshot(config, state, door_cfg):
            eligible_door_ids.append(door_id)

    unlocked_door_ids: set[str] = set()
    for door_id in eligible_door_ids:
        state.door_states[door_id].is_locked = False
        unlocked_door_ids.add(door_id)

    return unlocked_door_ids


@dataclass(frozen=True)
class DirectOpenCloseEffects:
    """Targets whose state actually changed in the direct phase (§7 phase 2).

    No-op targets (already in the requested state) and failed targets
    (locked doors, inaccessible doors/safes) never appear here, so they
    cannot trigger R-remote or create/cancel events downstream.
    """

    opened_doors: frozenset[str] = frozenset()
    closed_doors: frozenset[str] = frozenset()
    opened_safes: frozenset[str] = frozenset()
    closed_safes: frozenset[str] = frozenset()


def _is_safe_accessible_from_snapshot(
    state: WorldState, safe_cfg: SafeConfig
) -> bool:
    return (
        safe_cfg.room_id == state.player_room
        and state.player_pos == _safe_access_cell(safe_cfg)
    )


def apply_open_close(
    config: WorldConfig, state: WorldState, action: OpenCloseAction
) -> DirectOpenCloseEffects:
    """Direct effects of `open` / `close` (§3.1, §3.4).

    Phase A discovers every eligible door and safe from the unmodified
    pre-action state; phase B applies all of them together. Doors are keyed
    by logical door_id, so two endpoint representations can never produce
    two targets. Remote synchronization and events are NOT handled here.
    """
    target_open = action == "open"

    # Phase A: target discovery on the pre-action snapshot.
    door_targets: list[str] = []
    for door_id in sorted(config.doors.keys()):
        door_state = state.door_states[door_id]
        if door_state.is_locked:
            continue  # locked doors can be neither opened nor closed
        if door_state.is_open == target_open:
            continue  # no-op: already in the requested state
        if _is_door_accessible_from_snapshot(config, state, config.doors[door_id]):
            door_targets.append(door_id)

    safe_targets: list[str] = []
    for safe_id in sorted(config.safes.keys()):
        if state.safe_states[safe_id].is_open == target_open:
            continue
        if _is_safe_accessible_from_snapshot(state, config.safes[safe_id]):
            safe_targets.append(safe_id)

    # Phase B: apply all successful direct effects simultaneously.
    for door_id in door_targets:
        state.door_states[door_id].is_open = target_open
    for safe_id in safe_targets:
        state.safe_states[safe_id].is_open = target_open

    doors = frozenset(door_targets)
    safes = frozenset(safe_targets)
    if target_open:
        return DirectOpenCloseEffects(opened_doors=doors, opened_safes=safes)
    return DirectOpenCloseEffects(closed_doors=doors, closed_safes=safes)

