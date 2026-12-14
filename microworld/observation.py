"""Model-facing observation (spec §9).

    o_t = (LocalView_{5x5}, Inventory)

This module contains the observation data model (§9.1), exact 2D visibility
(§9.2–§9.3) and `observe()`. Serialization (schema, token vocabulary,
canonical color order; §12) is not implemented yet.

Non-leakage by construction: no type below has a field for a door/safe id,
a room id, absolute coordinates, a door's `is_locked`, a pending event, or a
closed safe's contents. Positions are implicit in the window slot
(row, col) ∈ {0..4}², where slot (2, 2) is the player.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Iterable, Literal

from microworld.config import ALL_KEY_COLORS, Coord, KeyColor, WorldConfig
from microworld.state import WorldState

VIEW_RADIUS = 2
VIEW_SIZE = 2 * VIEW_RADIUS + 1  # 5
CENTER = (VIEW_RADIUS, VIEW_RADIUS)

CellKind = Literal["UNKNOWN", "WALL", "FLOOR", "DOOR", "SAFE"]
"""Base category of a window slot.

- UNKNOWN: in-bounds cell hidden by occlusion; reveals nothing.
- WALL:    visible wall, or an out-of-bounds slot.
- FLOOR:   visible traversable cell; may hold the player and/or ground keys.
           (The spec's EMPTY / PLAYER / KEY are FLOOR cells with no entity,
           with the player, or with keys respectively.)
- DOOR:    visible door endpoint.
- SAFE:    visible safe.
"""


@dataclass(frozen=True)
class DoorView:
    """Permitted door attributes: color and open/closed only (`is_locked` is hidden)."""

    color: KeyColor
    is_open: bool

    def __post_init__(self) -> None:
        if self.color not in ALL_KEY_COLORS:
            raise ValueError(f"Invalid door color: {self.color!r}")
        if not isinstance(self.is_open, bool):
            raise ValueError("DoorView.is_open must be bool")


@dataclass(frozen=True)
class SafeView:
    """Permitted safe attributes.

    Closed safe: only `is_open=False`; `stored_key` must be None, because a
    closed safe conceals both occupancy and color.
    Open safe: `stored_key` is the stored color, or None meaning visibly empty.
    """

    is_open: bool
    stored_key: KeyColor | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.is_open, bool):
            raise ValueError("SafeView.is_open must be bool")
        if self.stored_key is not None and self.stored_key not in ALL_KEY_COLORS:
            raise ValueError(f"Invalid stored key color: {self.stored_key!r}")
        if not self.is_open and self.stored_key is not None:
            raise ValueError("A closed safe must not reveal its contents")


@dataclass(frozen=True)
class CellObservation:
    """Everything permitted to be seen in one window slot.

    Valid combinations:
        UNKNOWN / WALL : no other fields set
        FLOOR          : has_player and ground_keys may be set
        DOOR           : door is set, nothing else
        SAFE           : safe is set, nothing else

    `ground_keys` is a frozenset: the data model is order-free, and the fixed
    canonical color order belongs to serialization (§9.1, §12).
    """

    kind: CellKind
    has_player: bool = False
    ground_keys: frozenset[KeyColor] = frozenset()
    door: DoorView | None = None
    safe: SafeView | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "ground_keys", frozenset(self.ground_keys))

        if self.kind not in ("UNKNOWN", "WALL", "FLOOR", "DOOR", "SAFE"):
            raise ValueError(f"Invalid cell kind: {self.kind!r}")
        if not isinstance(self.has_player, bool):
            raise ValueError("has_player must be bool")
        if not self.ground_keys <= ALL_KEY_COLORS:
            raise ValueError(f"Invalid ground key colors: {set(self.ground_keys)!r}")

        if self.kind != "FLOOR" and (self.has_player or self.ground_keys):
            raise ValueError(f"Player and ground keys may only appear on FLOOR, not {self.kind}")
        if (self.kind == "DOOR") != (self.door is not None):
            raise ValueError("`door` must be set exactly when kind == 'DOOR'")
        if (self.kind == "SAFE") != (self.safe is not None):
            raise ValueError("`safe` must be set exactly when kind == 'SAFE'")

    # Convenience constructors -------------------------------------------------

    @classmethod
    def unknown(cls) -> CellObservation:
        return cls(kind="UNKNOWN")

    @classmethod
    def wall(cls) -> CellObservation:
        return cls(kind="WALL")

    @classmethod
    def floor(
        cls, *, has_player: bool = False, ground_keys: frozenset[KeyColor] | set[KeyColor] = frozenset()
    ) -> CellObservation:
        return cls(kind="FLOOR", has_player=has_player, ground_keys=frozenset(ground_keys))

    @classmethod
    def door_cell(cls, color: KeyColor, is_open: bool) -> CellObservation:
        return cls(kind="DOOR", door=DoorView(color=color, is_open=is_open))

    @classmethod
    def safe_cell(cls, is_open: bool, stored_key: KeyColor | None = None) -> CellObservation:
        return cls(kind="SAFE", safe=SafeView(is_open=is_open, stored_key=stored_key))

    # Derived semantic categories (§9.1 table) ---------------------------------

    @property
    def is_empty(self) -> bool:
        """Spec category EMPTY: visible traversable cell with no observable entity."""
        return self.kind == "FLOOR" and not self.has_player and not self.ground_keys

    def visible_key_colors(self) -> frozenset[KeyColor]:
        """Key colors this cell reveals (ground keys, or an open safe's content)."""
        if self.safe is not None and self.safe.stored_key is not None:
            return frozenset({self.safe.stored_key})
        return self.ground_keys


LocalView = tuple[tuple[CellObservation, ...], ...]


@dataclass(frozen=True)
class Observation:
    """o_t = (LocalView_{5x5}, Inventory).

    `local_view[i][j]` is the slot at offset (i - 2, j - 2) from the player.
    """

    local_view: LocalView
    inventory: frozenset[KeyColor]

    def __post_init__(self) -> None:
        view = tuple(tuple(row) for row in self.local_view)
        object.__setattr__(self, "local_view", view)
        object.__setattr__(self, "inventory", frozenset(self.inventory))

        if len(view) != VIEW_SIZE or any(len(row) != VIEW_SIZE for row in view):
            raise ValueError(f"local_view must be exactly {VIEW_SIZE}x{VIEW_SIZE}")
        for row in view:
            for cell in row:
                if not isinstance(cell, CellObservation):
                    raise ValueError(f"local_view entries must be CellObservation, got {cell!r}")

        if not self.inventory <= ALL_KEY_COLORS:
            raise ValueError(f"Invalid inventory colors: {set(self.inventory)!r}")

        # Exactly one player, always at the center slot.
        if not view[CENTER[0]][CENTER[1]].has_player:
            raise ValueError("The center slot must contain the player")
        players = sum(cell.has_player for row in view for cell in row)
        if players != 1:
            raise ValueError(f"Exactly one player expected in the view, found {players}")

        # Sanity check on visible information only, NOT a proof of key
        # conservation: keys outside the window are invisible here. Full
        # conservation over WorldState remains validate_invariants()'s job.
        seen: list[KeyColor] = [c for row in view for cell in row for c in cell.visible_key_colors()]
        if len(seen) != len(set(seen)):
            raise ValueError(f"A key color is visible in more than one place: {seen!r}")
        if self.inventory & set(seen):
            raise ValueError("A carried key cannot also be visible in the view")

    def cell(self, d_row: int, d_col: int) -> CellObservation:
        """Slot at offset (d_row, d_col) ∈ [-2, 2]² relative to the player."""
        if not (-VIEW_RADIUS <= d_row <= VIEW_RADIUS and -VIEW_RADIUS <= d_col <= VIEW_RADIUS):
            raise IndexError(f"Offset out of window: {(d_row, d_col)}")
        return self.local_view[d_row + VIEW_RADIUS][d_col + VIEW_RADIUS]


# =============================================================================
# Visibility (§9.2–§9.3): exact 2D center-to-center ray vs. open wall squares
# =============================================================================
#
# Cell (r, c) is the unit square with OPEN interior (r-1/2, r+1/2) x (c-1/2, c+1/2).
# The ray from P to Q is  X(u) = P + u * (Q - P),  u in (0, 1)  (open segment).
#
# Slab method: X(u) is inside the open square of W exactly when BOTH
#     |r_p + u*dr - r_w| < 1/2     (row slab)
#     |c_p + u*dc - c_w| < 1/2     (column slab)
# Each condition holds on an open u-interval. The ray enters the interior iff
# the intersection of the two intervals with (0, 1) is non-empty, i.e.
#     max(lows) < min(highs)      (strict).
# Strictness is what makes corner-only and boundary-only contact non-blocking:
# touching a corner gives lo == hi, an empty open interval.
# All arithmetic uses Fraction, so there is no floating-point tolerance.

_HALF = Fraction(1, 2)
_UnitInterval = tuple[Fraction, Fraction]


def _open_slab_interval(p: int, d: int, w: int) -> _UnitInterval | None:
    """Open u-interval where |p + u*d - w| < 1/2, or None if it is empty.

    For d == 0 the coordinate is constant: either always inside (p == w,
    returned as the whole unit range) or never inside (p != w, since
    integers differ by at least 1 > 1/2).
    """
    if d == 0:
        return (Fraction(0), Fraction(1)) if p == w else None
    a = Fraction(w - p) - _HALF
    b = Fraction(w - p) + _HALF
    lo, hi = a / d, b / d
    return (lo, hi) if lo < hi else (hi, lo)


def segment_crosses_cell_interior(p: Coord, q: Coord, cell: Coord) -> bool:
    """True iff the open segment between the centers of p and q enters the
    open interior of `cell`'s unit square. Pure geometry; no world state."""
    dr, dc = q[0] - p[0], q[1] - p[1]
    row_iv = _open_slab_interval(p[0], dr, cell[0])
    col_iv = _open_slab_interval(p[1], dc, cell[1])
    if row_iv is None or col_iv is None:
        return False
    lo = max(Fraction(0), row_iv[0], col_iv[0])
    hi = min(Fraction(1), row_iv[1], col_iv[1])
    return lo < hi


def is_occluded(p: Coord, q: Coord, walls: Iterable[Coord]) -> bool:
    """True iff some intermediate wall (not p, not q) blocks the ray p -> q.

    Only walls inside the bounding box of p and q can meet the segment, since
    the segment never leaves that box; others are skipped as an optimization
    that does not change the result.
    """
    r_lo, r_hi = sorted((p[0], q[0]))
    c_lo, c_hi = sorted((p[1], q[1]))
    for w in walls:
        if w == p or w == q:
            continue  # player cell and target cell never occlude
        if not (r_lo <= w[0] <= r_hi and c_lo <= w[1] <= c_hi):
            continue
        if segment_crosses_cell_interior(p, q, w):
            return True
    return False


def is_cell_visible(config: WorldConfig, state: WorldState, target_pos: Coord) -> bool:
    """Whether in-bounds `target_pos` in the player's current room is visible.

    Geometry only: considers walls of the current room as occluders; doors,
    safes and keys never block sight (§9.2). Reads `state` without mutating it,
    consumes no randomness, and does not inspect entity contents.
    """
    r, c = target_pos
    if not (0 <= r < config.room_height and 0 <= c < config.room_width):
        raise ValueError(f"is_cell_visible expects an in-bounds cell, got {target_pos}")
    if target_pos == state.player_pos:
        return True
    walls = config.walls_by_room.get(state.player_room, frozenset())
    return not is_occluded(state.player_pos, target_pos, walls)


# =============================================================================
# observe(): O(s) = (LocalView_{5x5}, Inventory)   (§9.1, §9.3)
# =============================================================================


@dataclass(frozen=True)
class _RoomIndex:
    """Per-call lookup of the current room's static and mutable entities.

    Built fresh from config/state on each observe() call: nothing is cached
    across calls, so observation can never go stale or mutate state.

    Shallowly immutable only: `frozen=True` stops field reassignment, but the
    dicts themselves are mutable. Safe because the index is private, short-lived,
    and never mutated after construction; do not treat it as deeply immutable.

    Assumes a valid config: if two endpoints or two safes shared a cell, the
    later one would silently overwrite the earlier here. Rejecting such
    overlaps (§2.6) is world validation's job, not observation's.
    """

    walls: frozenset[Coord]
    door_at: dict[Coord, str]  # local pos -> logical door_id (internal only)
    door_color: dict[str, KeyColor]  # door_id -> static color
    safe_at: dict[Coord, str]  # local pos -> safe_id (internal only)
    keys_at: dict[Coord, frozenset[KeyColor]]  # ground keys only


def _build_room_index(config: WorldConfig, state: WorldState) -> _RoomIndex:
    room = state.player_room

    door_at: dict[Coord, str] = {}
    for door_id, door_cfg in config.doors.items():
        for ep in (door_cfg.endpoint_a, door_cfg.endpoint_b):
            if ep.room_id == room:
                door_at[ep.pos] = door_id

    safe_at = {
        safe_cfg.pos: safe_id
        for safe_id, safe_cfg in config.safes.items()
        if safe_cfg.room_id == room
    }

    keys: dict[Coord, set[KeyColor]] = {}
    for color, loc in state.key_locations.items():
        if loc.category == "on_ground" and loc.room_id == room and loc.pos is not None:
            keys.setdefault(loc.pos, set()).add(color)

    return _RoomIndex(
        walls=frozenset(config.walls_by_room.get(room, frozenset())),
        door_at=door_at,
        door_color={door_id: config.doors[door_id].color for door_id in door_at.values()},
        safe_at=safe_at,
        keys_at={pos: frozenset(cs) for pos, cs in keys.items()},
    )


def _visible_contents(state: WorldState, index: _RoomIndex, pos: Coord) -> CellObservation:
    """Permitted contents of a cell already known to be visible (§9.1).

    Only permitted attributes are read: a door's color and is_open (via its
    one shared logical DoorState, never is_locked); a safe's is_open, and its
    content only when open.
    """
    if pos in index.walls:
        return CellObservation.wall()

    door_id = index.door_at.get(pos)
    if door_id is not None:
        # Both endpoints map to the same door_id, hence the same shared state.
        return CellObservation.door_cell(
            color=index.door_color[door_id],
            is_open=state.door_states[door_id].is_open,
        )

    safe_id = index.safe_at.get(pos)
    if safe_id is not None:
        if not state.safe_states[safe_id].is_open:
            return CellObservation.safe_cell(is_open=False)  # contents never read
        return CellObservation.safe_cell(is_open=True, stored_key=state.stored_key_in_safe(safe_id))

    return CellObservation.floor(ground_keys=index.keys_at.get(pos, frozenset()))


def observe(config: WorldConfig, state: WorldState) -> Observation:
    """Model-facing observation of `state` (§9). Pure: deterministic, no
    randomness, no mutation. Internal ids, room id and absolute coordinates
    are used for lookup only and never reach the returned Observation."""
    index = _build_room_index(config, state)
    pr, pc = state.player_pos

    rows: list[tuple[CellObservation, ...]] = []
    for dr in range(-VIEW_RADIUS, VIEW_RADIUS + 1):
        row: list[CellObservation] = []
        for dc in range(-VIEW_RADIUS, VIEW_RADIUS + 1):
            pos = (pr + dr, pc + dc)
            # §9.3 precedence. Visibility is decided BEFORE any content is read.
            if not (0 <= pos[0] < config.room_height and 0 <= pos[1] < config.room_width):
                cell = CellObservation.wall()  # 1. out of bounds
            elif pos == state.player_pos:
                cell = CellObservation.floor(  # 2. player cell (+ co-located keys)
                    has_player=True, ground_keys=index.keys_at.get(pos, frozenset())
                )
            elif is_occluded(state.player_pos, pos, index.walls):
                cell = CellObservation.unknown()  # 3. occluded
            else:
                cell = _visible_contents(state, index, pos)  # 4. visible contents
            row.append(cell)
        rows.append(tuple(row))

    return Observation(local_view=tuple(rows), inventory=frozenset(state.inventory))
