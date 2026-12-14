"""Full-world solvability (spec §8.4) by constructive witness: `solv-witness-v1`.

Specified in `solvability-verification-v1.md`. The planner knows only static
geometry and the static initial config; every outcome is checked against the
real `MicroWorldEnv` state after the step that should produce it.

Failure semantics: on a config that passed validate_world_config() (A–H) the
witness cannot fail (doc §5). A failure therefore signals an implementation
defect and raises SolvabilityWitnessError, which deliberately does NOT derive
from ValueError / WorldConfigError: code that rejects bad maps by catching
ValueError must not swallow it. Dataset generation has to stop on it.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from microworld.config import ALL_KEY_COLORS, VALID_ROOMS, Coord, DoorEndpointConfig, RoomId, WorldConfig
from microworld.env import MicroWorldEnv
from microworld.reachability import endpoint_access_cells, solid_cells
from microworld.rules import MOVE_DELTAS, Action, MoveAction, PickUpAction, _select_destination_spawn
from microworld.state import WorldState
from microworld.validation import _ACCESS_DELTAS, validate_world_config

SOLVABILITY_METHOD = "solv-witness-v1"
MAX_WITNESS_LENGTH = 3 * (99 + 2) + 3 * (99 + 5)  # 615 (doc §4.4)

# Fixed BFS expansion order (doc §4.1).
_MOVE_ORDER: tuple[MoveAction, ...] = ("move_up", "move_down", "move_left", "move_right")
_MOVE_FOR_DELTA: dict[Coord, MoveAction] = {delta: move for move, delta in MOVE_DELTAS.items()}


class SolvabilityWitnessError(RuntimeError):
    """The witness failed on a config that passed validation: an implementation
    defect (simulator, validator, or the sufficiency argument). Not a map rejection."""


@dataclass(frozen=True)
class SolvabilityCertificate:
    method: str
    actions: tuple[Action, ...]
    visited_rooms: frozenset[RoomId]


# =============================================================================
# Deterministic shortest path
# =============================================================================


def shortest_path(
    config: WorldConfig, room_id: RoomId, start: Coord, targets: frozenset[Coord] | set[Coord]
) -> tuple[MoveAction, ...] | None:
    """Shortest cardinal path from `start` to the nearest cell in `targets`.

    BFS over traversable cells, expanding neighbors in the fixed order
    up, down, left, right; the target returned is the first one dequeued, so
    ties are broken deterministically. Returns () if `start` is a target and
    None if no target is reachable.
    """
    solids = solid_cells(config, room_id)

    def ok(p: Coord) -> bool:
        return 0 <= p[0] < config.room_height and 0 <= p[1] < config.room_width and p not in solids

    if not ok(start):
        return None
    parent: dict[Coord, tuple[Coord, MoveAction] | None] = {start: None}
    queue = deque([start])
    while queue:
        cell = queue.popleft()
        if cell in targets:
            moves: list[MoveAction] = []
            while parent[cell] is not None:
                prev, move = parent[cell]  # type: ignore[misc]
                moves.append(move)
                cell = prev
            return tuple(reversed(moves))
        for move in _MOVE_ORDER:
            dr, dc = MOVE_DELTAS[move]
            nxt = (cell[0] + dr, cell[1] + dc)
            if nxt not in parent and ok(nxt):
                parent[nxt] = (cell, move)
                queue.append(nxt)
    return None


# =============================================================================
# Witness execution on the real simulator
# =============================================================================


class _WitnessRun:
    """Executes witness actions on a real env and checks postconditions."""

    def __init__(self, config: WorldConfig) -> None:
        self.config = config
        self.env = MicroWorldEnv.from_config(config)
        self.actions: list[Action] = []
        self.visited: set[RoomId] = {self.env.state.player_room}
        self.phase = "init"

    # --- failure reporting ------------------------------------------------------

    def fail(self, expected: str) -> None:
        s = self.env.state
        raise SolvabilityWitnessError(
            f"[{SOLVABILITY_METHOD}] phase={self.phase} step={len(self.actions)} "
            f"expected: {expected}; observed: room={s.player_room} pos={s.player_pos} "
            f"inventory={sorted(s.inventory)} time={s.time}"
        )

    def check(self, condition: bool, expected: str) -> None:
        if not condition:
            self.fail(expected)

    # --- primitives -----------------------------------------------------------

    def run(self, action: Action) -> None:
        if len(self.actions) >= MAX_WITNESS_LENGTH:
            self.fail(f"witness length <= {MAX_WITNESS_LENGTH}")
        try:
            self.env.step(action, validate=True)
        except ValueError as exc:  # state invariant broken by a real transition
            self.fail(f"step {action!r} keeps state invariants ({exc})")
        self.actions.append(action)
        self.visited.add(self.env.state.player_room)
        # The witness never closes anything, so no relock event can ever exist.
        self.check(not self.env.state.pending_events, "no pending relock events")

    def walk_to(self, targets: frozenset[Coord]) -> None:
        room = self.env.state.player_room
        path = shortest_path(self.config, room, self.env.state.player_pos, targets)
        if path is None:
            self.fail(f"a path in {room} from {self.env.state.player_pos} to {sorted(targets)}")
        for move in path:  # type: ignore[union-attr]
            r, c = self.env.state.player_pos
            dr, dc = MOVE_DELTAS[move]
            self.run(move)
            # The BFS model of solids must agree with the real movement rules.
            self.check(
                self.env.state.player_room == room and self.env.state.player_pos == (r + dr, c + dc),
                f"{move} moves from {(r, c)} to {(r + dr, c + dc)} in {room}",
            )
        self.check(self.env.state.player_pos in targets, f"arrival at one of {sorted(targets)}")

    def step_into(self, endpoint: DoorEndpointConfig) -> None:
        r, c = self.env.state.player_pos
        delta = (endpoint.pos[0] - r, endpoint.pos[1] - c)
        move = _MOVE_FOR_DELTA.get(delta)
        if move is None:
            self.fail(f"player adjacent to endpoint {endpoint.pos} in {endpoint.room_id}")
        self.run(move)  # type: ignore[arg-type]


def _safe_access_cell(config: WorldConfig, safe_id: str) -> Coord:
    s = config.safes[safe_id]
    dr, dc = _ACCESS_DELTAS[s.access_side]
    return (s.pos[0] + dr, s.pos[1] + dc)


def verify_solvability(config: WorldConfig) -> SolvabilityCertificate:
    """Establish spec §8.4 for a complete world by executing `solv-witness-v1`.

    Raises WorldConfigError (a ValueError) if the config is not valid; this is
    the precondition and no witness is executed. Raises SolvabilityWitnessError
    if the witness fails on a valid config.
    """
    certificate, _final_state = execute_witness(config)
    return certificate


def execute_witness(config: WorldConfig) -> tuple[SolvabilityCertificate, WorldState]:
    """verify_solvability(), also returning an independent copy of the final
    state of the original witness run (for replay checks)."""
    validate_world_config(config)
    w = _WitnessRun(config)

    # --- Phase 1: collect all three keys (doc §4.2) -------------------------------
    w.phase = "collect_keys"
    key_in_safe = {
        safe_id: color for color, (_cat, _room, _pos, safe_id) in config.initial_key_locations.items()
    }
    for safe_id in sorted(config.safes):
        color = key_in_safe[safe_id]
        w.walk_to(frozenset({_safe_access_cell(config, safe_id)}))
        w.run("open")
        w.check(w.env.state.safe_states[safe_id].is_open, f"safe {safe_id} is open after 'open'")
        w.run(PickUpAction(color))
        w.check(color in w.env.state.inventory, f"key {color} carried after pick_up")
        w.check(w.env.state.safe_states[safe_id].is_open, f"safe {safe_id} stays open after pick_up")
    w.check(w.env.state.inventory == set(ALL_KEY_COLORS), "all three keys carried after phase 1")

    # --- Phase 2: visit the other rooms through the BASE doors (doc §4.3) ----------
    w.phase = "visit_rooms"
    for door_id in sorted(config.doors):
        d = config.doors[door_id]
        if d.endpoint_a.room_id == "BASE":
            base_ep, other_ep = d.endpoint_a, d.endpoint_b
        elif d.endpoint_b.room_id == "BASE":
            base_ep, other_ep = d.endpoint_b, d.endpoint_a
        else:
            continue

        w.walk_to(endpoint_access_cells(config, base_ep))
        w.run("unlock")
        w.check(not w.env.state.door_states[door_id].is_locked, f"door {door_id} unlocked after 'unlock'")
        w.run("open")
        w.check(w.env.state.door_states[door_id].is_open, f"door {door_id} open after 'open'")

        w.step_into(base_ep)
        w.check(
            w.env.state.player_room == other_ep.room_id
            and w.env.state.player_pos == _select_destination_spawn(config, other_ep),
            f"crossed door {door_id} into {other_ep.room_id} at its spawn",
        )
        w.step_into(other_ep)
        w.check(
            w.env.state.player_room == "BASE"
            and w.env.state.player_pos == _select_destination_spawn(config, base_ep),
            f"crossed door {door_id} back into BASE at its spawn",
        )

    # --- Final postconditions -----------------------------------------------------
    w.phase = "final"
    w.check(w.visited == set(VALID_ROOMS), "all four rooms visited")
    certificate = SolvabilityCertificate(
        method=SOLVABILITY_METHOD,
        actions=tuple(w.actions),
        visited_rooms=frozenset(w.visited),
    )
    return certificate, w.env.state.clone()


def replay_witness(config: WorldConfig, certificate: SolvabilityCertificate) -> tuple[frozenset[RoomId], MicroWorldEnv]:
    """Replay a certificate on a fresh environment; return visited rooms and the env."""
    env = MicroWorldEnv.from_config(config)
    visited: set[RoomId] = {env.state.player_room}
    for action in certificate.actions:
        env.step(action, validate=True)
        visited.add(env.state.player_room)
    return frozenset(visited), env
