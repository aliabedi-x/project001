"""Canonical, versioned representation of a WorldConfig: `world-canon-v1`.

The source of truth for golden tests and dataset manifests. It deliberately
does not depend on repr(), dict insertion order or dataclass field order:

- every collection is emitted in an explicit sorted order (rooms, doors and
  safes by id, keys by color, walls by (row, col));
- coordinates are 2-element lists; absent values are null;
- JSON with sorted object keys, no whitespace, ASCII only, UTF-8 bytes.

It is a representation of the *config*: endpoint_a / endpoint_b are kept as
given, so swapping them gives a different digest even though the logical
world is the same.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from microworld.config import DoorEndpointConfig, WorldConfig

WORLD_CANON_VERSION = "world-canon-v1"


def _pos(p: tuple[int, int] | None) -> list[int] | None:
    return None if p is None else [int(p[0]), int(p[1])]


def _endpoint(ep: DoorEndpointConfig) -> dict[str, Any]:
    return {"room_id": ep.room_id, "pos": _pos(ep.pos), "orientation": ep.orientation}


def canonical_world(config: WorldConfig) -> dict[str, Any]:
    """Plain, JSON-ready, order-independent structure of a WorldConfig."""
    return {
        "canon": WORLD_CANON_VERSION,
        "room_height": config.room_height,
        "room_width": config.room_width,
        "walls": {room: [_pos(c) for c in sorted(cells)] for room, cells in sorted(config.walls_by_room.items())},
        "doors": [
            {
                "door_id": d.door_id,
                "color": d.color,
                "endpoint_a": _endpoint(d.endpoint_a),
                "endpoint_b": _endpoint(d.endpoint_b),
                "initial_is_open": d.initial_is_open,
                "initial_is_locked": d.initial_is_locked,
            }
            for _, d in sorted(config.doors.items())
        ],
        "safes": [
            {
                "safe_id": s.safe_id,
                "room_id": s.room_id,
                "pos": _pos(s.pos),
                "access_side": s.access_side,
                "initial_is_open": s.initial_is_open,
                "initial_stored_key": s.initial_stored_key,
            }
            for _, s in sorted(config.safes.items())
        ],
        "player": {"room_id": config.initial_player_room, "pos": _pos(config.initial_player_pos)},
        "keys": [
            {"color": color, "where": where, "room_id": room, "pos": _pos(pos), "safe_id": safe_id}
            for color, (where, room, pos, safe_id) in sorted(config.initial_key_locations.items())
        ],
    }


def canonical_world_bytes(config: WorldConfig) -> bytes:
    return json.dumps(
        canonical_world(config), sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("utf-8")


def world_digest(config: WorldConfig) -> str:
    """SHA-256 hex digest of the canonical bytes."""
    return hashlib.sha256(canonical_world_bytes(config)).hexdigest()
