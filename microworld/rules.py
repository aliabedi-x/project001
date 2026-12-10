from typing import Literal

from microworld.config import (
    Coord,
    DoorConfig,
    DoorEndpointConfig,
    Orientation,
    RoomId,
    WorldConfig,
)
from microworld.state import WorldState

MoveAction = Literal["move_up", "move_down", "move_left", "move_right"]

MOVE_DELTAS: dict[MoveAction, Coord] = {
    "move_up": (-1, 0),
    "move_down": (1, 0),
    "move_left": (0, -1),
    "move_right": (0, 1),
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


def apply_local_move(config: WorldConfig, state: WorldState, action: MoveAction) -> None:
    dr, dc = MOVE_DELTAS[action]
    target_pos: Coord = (state.player_pos[0] + dr, state.player_pos[1] + dc)

    if not _in_bounds(config, target_pos):
        return

    door_match = _find_door_endpoint_at(config, state.player_room, target_pos)
    if door_match is not None:
        door_cfg, _src_ep, dst_ep = door_match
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