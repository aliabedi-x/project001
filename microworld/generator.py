"""Procedural world generation (spec §8.1, §8.2): `gen-v1`.

Specified in `map-generator-v1.md`. In short:

- PRNG: numpy PCG64. Attempt k of seed s uses its own generator seeded from
  SeedSequence([s, k]), so attempts are independent and individually replayable.
  No global random state is read.
- Hybrid strategy:
  * skeleton (endpoints, safes, player start) is sampled; if it cannot be
    completed or its required cells are not mutually connected, the attempt
    fails and the next attempt starts from scratch;
  * walls are then added one at a time from a shuffled candidate list; a wall
    that would disconnect the room's required cells is skipped on its own
    (spec §8.2 step 8);
  * the finished config must pass validate_world_config() and
    verify_solvability(); a WorldConfigError fails the attempt.
- Bounded: at most `max_attempts` attempts, each with a bounded amount of work;
  then GenerationError. SolvabilityWitnessError is never caught: on a config
  that passed validation it signals an implementation defect (see
  solvability-verification-v1.md §7), and generation must stop.
"""

from __future__ import annotations

import platform
from collections import deque
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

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
from microworld.canonical import WORLD_CANON_VERSION, world_digest
from microworld.solvability import SOLVABILITY_METHOD, verify_solvability
from microworld.validation import ROOM_SIZE, WorldConfigError, validate_world_config

GENERATOR_VERSION = "gen-v1"
PRNG_NAME = "numpy.random.PCG64"
SEED_DERIVATION = "SeedSequence([seed, attempt])"

# Fixed, seed-independent structure (spec §2.1). Order is part of the algorithm.
ROOM_ORDER: tuple[RoomId, ...] = ("BASE", "WHITE_ROOM", "BLACK_ROOM", "GRAY_ROOM")
DOOR_GRAPH: tuple[tuple[str, KeyColor, RoomId, RoomId], ...] = (
    ("d_base_white", "white", "BASE", "WHITE_ROOM"),
    ("d_base_black", "black", "BASE", "BLACK_ROOM"),
    ("d_base_gray", "gray", "BASE", "GRAY_ROOM"),
    ("d_white_gray", "gray", "WHITE_ROOM", "GRAY_ROOM"),
    ("d_black_gray", "gray", "BLACK_ROOM", "GRAY_ROOM"),
)
SAFE_IDS: tuple[str, ...] = ("s1", "s2", "s3")
KEY_COLOR_ORDER: tuple[KeyColor, ...] = ("black", "white", "gray")
ORIENTATIONS: tuple[Orientation, ...] = ("horizontal", "vertical")
ACCESS_SIDES: tuple[AccessSide, ...] = ("up", "down", "left", "right")
_SIDE_DELTA: dict[AccessSide, Coord] = {"up": (-1, 0), "down": (1, 0), "left": (0, -1), "right": (0, 1)}
_ALL_CELLS: tuple[Coord, ...] = tuple((r, c) for r in range(ROOM_SIZE) for c in range(ROOM_SIZE))


@dataclass(frozen=True)
class GeneratorConfig:
    """Frozen generation parameters (spec §12). Recorded with every dataset."""

    wall_count_min: int = 5
    wall_count_max: int = 20  # inclusive; per room, drawn uniformly
    max_attempts: int = 100
    max_placement_tries: int = 200  # per endpoint / safe / player start, within one attempt

    def __post_init__(self) -> None:
        # Strict ints: frozen research settings must not silently accept 5.5, True or "5".
        for name in ("wall_count_min", "wall_count_max", "max_attempts", "max_placement_tries"):
            value = getattr(self, name)
            if type(value) is not int:
                raise TypeError(f"{name} must be an int, got {type(value).__name__} {value!r}")
        if not 0 <= self.wall_count_min <= self.wall_count_max:
            raise ValueError("need 0 <= wall_count_min <= wall_count_max")
        if self.max_attempts < 1 or self.max_placement_tries < 1:
            raise ValueError("max_attempts and max_placement_tries must be >= 1")


DEFAULT_GENERATOR_CONFIG = GeneratorConfig()


class GenerationError(RuntimeError):
    """No valid world within the documented attempt bound (explicit failure, §8.2)."""

    def __init__(self, seed: int, attempts: int, reasons: list[str]) -> None:
        self.seed, self.attempts, self.reasons = seed, attempts, reasons
        tail = "; ".join(reasons[-3:])
        super().__init__(f"[{GENERATOR_VERSION}] seed={seed}: no valid world in {attempts} attempt(s); last: {tail}")


class _AttemptFailed(Exception):
    """Internal: this attempt cannot produce a valid world; try the next one."""


@dataclass(frozen=True)
class GenerationResult:
    config: WorldConfig
    seed: int
    attempt: int  # 0-based index of the accepted attempt
    wall_targets: tuple[int, ...]  # per room, in ROOM_ORDER

    def record(self) -> dict[str, Any]:
        """Per-world manifest entry (map-generator-v1.md §7)."""
        return {
            "seed": self.seed,
            "attempt": self.attempt,
            "wall_targets": list(self.wall_targets),
            "world_sha256": world_digest(self.config),
        }


def generation_manifest(gen_config: GeneratorConfig, code_revision: str) -> dict[str, Any]:
    """Dataset-level reproducibility metadata (map-generator-v1.md §7).

    `code_revision` (for example the git commit) must be supplied by the
    dataset writer; the library does not shell out to git.
    """
    if not isinstance(code_revision, str) or not code_revision.strip():
        raise ValueError("code_revision must be a non-empty string")
    return {
        "generator_version": GENERATOR_VERSION,
        "generator_config": asdict(gen_config),
        "prng": PRNG_NAME,
        "seed_derivation": SEED_DERIVATION,
        "world_canon_version": WORLD_CANON_VERSION,
        "solvability_method": SOLVABILITY_METHOD,
        "numpy_version": np.__version__,
        "python_version": platform.python_version(),
        "code_revision": code_revision,
    }


# =============================================================================
# Public API
# =============================================================================


def generate_world(seed: int, gen_config: GeneratorConfig = DEFAULT_GENERATOR_CONFIG) -> WorldConfig:
    return generate_world_with_report(seed, gen_config).config


def generate_world_with_report(
    seed: int, gen_config: GeneratorConfig = DEFAULT_GENERATOR_CONFIG
) -> GenerationResult:
    if not isinstance(seed, (int, np.integer)) or isinstance(seed, bool) or seed < 0:
        raise ValueError(f"seed must be a non-negative int, got {seed!r}")
    reasons: list[str] = []
    for attempt in range(gen_config.max_attempts):
        rng = attempt_rng(int(seed), attempt)
        try:
            config, wall_targets = _build_candidate(rng, gen_config)
            validate_world_config(config)
        except _AttemptFailed as exc:
            reasons.append(f"attempt {attempt}: {exc}")
            continue
        except WorldConfigError as exc:
            reasons.append(f"attempt {attempt}: validation: {exc.violations[0]}")
            continue
        verify_solvability(config)  # SolvabilityWitnessError propagates on purpose
        return GenerationResult(config, int(seed), attempt, wall_targets)
    raise GenerationError(int(seed), gen_config.max_attempts, reasons)


def attempt_rng(seed: int, attempt: int) -> np.random.Generator:
    """The local PRNG of attempt `attempt` of `seed`."""
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence([seed, attempt])))


# =============================================================================
# One attempt
# =============================================================================


def _in_bounds(p: Coord) -> bool:
    return 0 <= p[0] < ROOM_SIZE and 0 <= p[1] < ROOM_SIZE


def _add(p: Coord, d: Coord) -> Coord:
    return (p[0] + d[0], p[1] + d[1])


def _spawn_candidates(pos: Coord, orientation: Orientation) -> tuple[Coord, Coord]:
    # Same order as rules._select_destination_spawn (right/left, up/down).
    r, c = pos
    return ((r, c + 1), (r, c - 1)) if orientation == "horizontal" else ((r - 1, c), (r + 1, c))


def _choice(rng: np.random.Generator, items: tuple) -> object:  # type: ignore[type-arg]
    return items[int(rng.integers(len(items)))]


def _connected(blocked: set[Coord], required: set[Coord]) -> bool:
    """All `required` cells lie in one 4-connected component of non-blocked cells."""
    if not required:
        return True
    start = min(required)
    if start in blocked:
        return False
    seen = {start}
    queue = deque([start])
    while queue:
        r, c = queue.popleft()
        for nxt in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
            if nxt not in seen and _in_bounds(nxt) and nxt not in blocked:
                seen.add(nxt)
                queue.append(nxt)
    return required <= seen


def _component(blocked: set[Coord], start: Coord) -> list[Coord]:
    seen = {start}
    queue = deque([start])
    while queue:
        r, c = queue.popleft()
        for nxt in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
            if nxt not in seen and _in_bounds(nxt) and nxt not in blocked:
                seen.add(nxt)
                queue.append(nxt)
    return sorted(seen)


def _build_candidate(rng: np.random.Generator, g: GeneratorConfig) -> tuple[WorldConfig, tuple[int, ...]]:
    # Per room: solid cells (endpoints, safes, walls) and required cells that must
    # stay traversable and mutually connected (spawns, safe access, player start).
    solid: dict[RoomId, set[Coord]] = {r: set() for r in ROOM_ORDER}
    required: dict[RoomId, set[Coord]] = {r: set() for r in ROOM_ORDER}

    # Steps 2–4: fixed graph; endpoints in DOOR_GRAPH order, a then b; reserve each spawn.
    def place_endpoint(room: RoomId) -> DoorEndpointConfig:
        for _ in range(g.max_placement_tries):
            pos = _choice(rng, _ALL_CELLS)
            orientation = _choice(rng, ORIENTATIONS)
            if pos in solid[room] or pos in required[room]:
                continue
            # First valid candidate, exactly as the simulator will pick it. Later
            # solids cannot change it: earlier candidates are already invalid,
            # and the chosen one is reserved.
            spawn = next(
                (c for c in _spawn_candidates(pos, orientation) if _in_bounds(c) and c not in solid[room]),  # type: ignore[arg-type]
                None,
            )
            if spawn is None:
                continue
            solid[room].add(pos)  # type: ignore[arg-type]
            required[room].add(spawn)
            return DoorEndpointConfig(room, pos, orientation)  # type: ignore[arg-type]
        raise _AttemptFailed(f"no endpoint position in {room}")

    doors: dict[str, DoorConfig] = {}
    for door_id, color, room_a, room_b in DOOR_GRAPH:
        ep_a = place_endpoint(room_a)
        ep_b = place_endpoint(room_b)
        doors[door_id] = DoorConfig(door_id, color, ep_a, ep_b, initial_is_open=False, initial_is_locked=True)

    # Step 5: three BASE safes with designated access cells.
    safes_pos: dict[str, tuple[Coord, AccessSide]] = {}
    for safe_id in SAFE_IDS:
        for _ in range(g.max_placement_tries):
            pos = _choice(rng, _ALL_CELLS)
            side = _choice(rng, ACCESS_SIDES)
            access = _add(pos, _SIDE_DELTA[side])  # type: ignore[arg-type, index]
            if pos in solid["BASE"] or pos in required["BASE"]:
                continue
            if not _in_bounds(access) or access in solid["BASE"]:
                continue
            solid["BASE"].add(pos)  # type: ignore[arg-type]
            required["BASE"].add(access)
            safes_pos[safe_id] = (pos, side)  # type: ignore[assignment]
            break
        else:
            raise _AttemptFailed(f"no position for safe {safe_id}")

    # Step 6: required cells of each room must already be mutually connected.
    for room in ROOM_ORDER:
        if not _connected(solid[room], required[room]):
            raise _AttemptFailed(f"required cells of {room} disconnected by endpoints/safes")

    # Step 7: player start, uniformly among cells connected to BASE's required cells.
    region = _component(solid["BASE"], min(required["BASE"]))
    start = region[int(rng.integers(len(region)))]
    required["BASE"].add(start)

    # Step 8: walls, room by room; a wall that disconnects required cells is skipped.
    wall_targets: list[int] = []
    walls: dict[RoomId, frozenset[Coord]] = {}
    for room in ROOM_ORDER:
        target = int(rng.integers(g.wall_count_min, g.wall_count_max + 1))
        wall_targets.append(target)
        free = [c for c in _ALL_CELLS if c not in solid[room] and c not in required[room]]
        order = rng.permutation(len(free))
        placed: set[Coord] = set()
        for idx in order:
            if len(placed) == target:
                break
            cell = free[int(idx)]
            if _connected(solid[room] | placed | {cell}, required[room]):
                placed.add(cell)
        if len(placed) < target:
            raise _AttemptFailed(f"only {len(placed)} of {target} walls placeable in {room}")
        walls[room] = frozenset(placed)

    # Step 9: one key per safe, by a seeded permutation of the colors.
    colors = [KEY_COLOR_ORDER[int(i)] for i in rng.permutation(len(KEY_COLOR_ORDER))]
    safes = {
        safe_id: SafeConfig(safe_id, "BASE", safes_pos[safe_id][0], safes_pos[safe_id][1], initial_is_open=False)
        for safe_id in SAFE_IDS
    }
    key_locations = {color: ("inside_safe", None, None, safe_id) for safe_id, color in zip(SAFE_IDS, colors)}

    # Step 10: initial states are carried by the config defaults (closed, locked, time 0).
    config = WorldConfig(
        room_width=ROOM_SIZE,
        room_height=ROOM_SIZE,
        walls_by_room=walls,
        doors=doors,
        safes=safes,
        initial_player_room="BASE",
        initial_player_pos=start,
        initial_key_locations=key_locations,  # type: ignore[arg-type]
    )
    return config, tuple(wall_targets)
