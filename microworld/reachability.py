"""Within-room geometric reachability (spec §8.3).

Pure functions over static geometry (WorldConfig) only: no WorldState, no
door open/locked state, no keys. Movement is 4-connected (cardinal moves);
traversable cells are in-bounds cells that are not walls, door endpoints or
safes (§2.6). Diagonal contact does not connect cells.
"""

from __future__ import annotations

from collections import deque

from microworld.config import Coord, DoorEndpointConfig, RoomId, WorldConfig

_CARDINAL: tuple[Coord, ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


def solid_cells(config: WorldConfig, room_id: RoomId) -> frozenset[Coord]:
    """Walls, door endpoint cells and safe cells of one room."""
    solids: set[Coord] = set(config.walls_by_room.get(room_id, ()))
    for door in config.doors.values():
        for ep in (door.endpoint_a, door.endpoint_b):
            if ep.room_id == room_id:
                solids.add(ep.pos)
    for safe in config.safes.values():
        if safe.room_id == room_id:
            solids.add(safe.pos)
    return frozenset(solids)


def is_traversable(config: WorldConfig, room_id: RoomId, pos: Coord) -> bool:
    r, c = pos
    in_bounds = 0 <= r < config.room_height and 0 <= c < config.room_width
    return in_bounds and pos not in solid_cells(config, room_id)


def reachable_cells(config: WorldConfig, room_id: RoomId, start: Coord) -> frozenset[Coord]:
    """All cells of `room_id` reachable from `start` by cardinal moves through
    traversable cells (including `start`). Empty if `start` is not traversable."""
    solids = solid_cells(config, room_id)

    def ok(p: Coord) -> bool:
        return 0 <= p[0] < config.room_height and 0 <= p[1] < config.room_width and p not in solids

    if not ok(start):
        return frozenset()
    seen = {start}
    queue = deque([start])
    while queue:
        r, c = queue.popleft()
        for dr, dc in _CARDINAL:
            nxt = (r + dr, c + dc)
            if nxt not in seen and ok(nxt):
                seen.add(nxt)
                queue.append(nxt)
    return frozenset(seen)


def endpoint_access_cells(config: WorldConfig, endpoint: DoorEndpointConfig) -> frozenset[Coord]:
    """The valid axial neighbors of an endpoint: the cells from which the door can
    be operated or crossed (§2.4). One or two cells in a valid world."""
    r, c = endpoint.pos
    if endpoint.orientation == "horizontal":
        candidates = ((r, c - 1), (r, c + 1))
    else:
        candidates = ((r - 1, c), (r + 1, c))
    return frozenset(p for p in candidates if is_traversable(config, endpoint.room_id, p))
