"""gen-v1 procedural world generator (spec §8.1, §8.2, §13.3)."""

from __future__ import annotations

import itertools
import random

import numpy as np
import pytest

import microworld.generator as gen
from microworld.config import VALID_ROOMS
from microworld.generator import (
    DEFAULT_GENERATOR_CONFIG,
    DOOR_GRAPH,
    GENERATOR_VERSION,
    GenerationError,
    GeneratorConfig,
    attempt_rng,
    generate_world,
    generate_world_with_report,
    generation_manifest,
)
from microworld.canonical import world_digest
from microworld.rules import _select_destination_spawn
from microworld.solvability import SolvabilityWitnessError, verify_solvability
from microworld.state import WorldState
from microworld.validation import WorldConfigError, validate_world_config

SEEDS = range(150)


@pytest.fixture(scope="module")
def reports():  # type: ignore[no-untyped-def]
    return [generate_world_with_report(s) for s in SEEDS]


# --------------------------------------------------------------------------
# Reproducibility
# --------------------------------------------------------------------------


def test_same_seed_same_world() -> None:
    assert generate_world(7) == generate_world(7)


def test_global_random_state_has_no_influence() -> None:
    before = generate_world(11)
    random.seed(999)
    random.random()
    np.random.seed(999)
    np.random.random()
    assert generate_world(11) == before


# SHA-256 of world-canon-v1 bytes: freezes EVERY part of the generated world
# (walls, endpoints, orientations, safes, access sides, keys, start, states).
# A change here means a new generator version (map-generator-v1.md §8).
GOLDEN_DIGESTS = {
    0: "aec374bc183f5299a33feb4bfea0503fbc606749bd93e1d7df203ee1a48b295b",
    1: "1b40e0e5a363b4a9296ff8244f393a8ece56a867f7b4c751671303ccbfac4f69",
    2: "9db54dbd072e36d3e5e31563057d281882c7da049c6c8a7702cb6387868f4ad3",
    12345: "cb23e6f298d7e35570c8ab142146f6697850f15d704b35b0bb642578453788be",
}


@pytest.mark.parametrize("seed", sorted(GOLDEN_DIGESTS))
def test_golden_world_digests_are_frozen(seed: int) -> None:
    assert GENERATOR_VERSION == "gen-v1"
    assert world_digest(generate_world(seed)) == GOLDEN_DIGESTS[seed]


def test_golden_seed_0_readable_summary() -> None:
    # Human-readable companion to the digest, to make a failure easier to diagnose.
    r = generate_world_with_report(0)
    assert (r.attempt, r.wall_targets, r.config.initial_player_pos) == (0, (16, 15, 13, 13), (7, 6))


def test_accepted_attempt_is_replayable_on_its_own(reports) -> None:  # type: ignore[no-untyped-def]
    for r in reports[:20]:
        config, targets = gen._build_candidate(attempt_rng(r.seed, r.attempt), DEFAULT_GENERATOR_CONFIG)
        assert config == r.config and targets == r.wall_targets


def test_initial_state_is_reproducible() -> None:
    assert WorldState.from_config(generate_world(3)) == WorldState.from_config(generate_world(3))


# --------------------------------------------------------------------------
# Every generated world meets the contract
# --------------------------------------------------------------------------


def test_fixed_graph_counts_and_colors(reports) -> None:  # type: ignore[no-untyped-def]
    expected = {(d, color, frozenset({a, b})) for d, color, a, b in DOOR_GRAPH}
    for r in reports:
        c = r.config
        got = {(d.door_id, d.color, frozenset({d.endpoint_a.room_id, d.endpoint_b.room_id})) for d in c.doors.values()}
        assert got == expected
        assert all(d.endpoint_a.room_id != d.endpoint_b.room_id for d in c.doors.values())  # no internal doors
        assert len(c.safes) == 3 and all(s.room_id == "BASE" for s in c.safes.values())
        assert set(c.walls_by_room) == VALID_ROOMS


def test_initial_entity_states(reports) -> None:  # type: ignore[no-untyped-def]
    for r in reports:
        c = r.config
        assert all(not d.initial_is_open and d.initial_is_locked for d in c.doors.values())
        assert all(not s.initial_is_open for s in c.safes.values())
        assert c.initial_player_room == "BASE"
        locs = c.initial_key_locations
        assert all(loc[0] == "inside_safe" for loc in locs.values())
        assert sorted(loc[3] for loc in locs.values()) == ["s1", "s2", "s3"]  # one key per safe
        state = WorldState.from_config(c)
        assert state.inventory == set() and state.time == 0 and state.pending_events == {}


def test_wall_counts_match_targets_within_range(reports) -> None:  # type: ignore[no-untyped-def]
    g = DEFAULT_GENERATOR_CONFIG
    for r in reports:
        for room, target in zip(gen.ROOM_ORDER, r.wall_targets):
            assert g.wall_count_min <= target <= g.wall_count_max
            assert len(r.config.walls_by_room[room]) == target


def test_every_world_validates_and_is_solvable(reports) -> None:  # type: ignore[no-untyped-def]
    for r in reports:
        validate_world_config(r.config)
        assert verify_solvability(r.config).visited_rooms == VALID_ROOMS


def test_reserved_spawn_is_the_simulator_spawn(reports) -> None:  # type: ignore[no-untyped-def]
    # The generator predicts spawns before walls exist; walls must never shift them.
    for r in reports:
        for d in r.config.doors.values():
            for ep in (d.endpoint_a, d.endpoint_b):
                first = gen._spawn_candidates(ep.pos, ep.orientation)
                spawn = _select_destination_spawn(r.config, ep)
                assert spawn is not None and spawn in first


# --------------------------------------------------------------------------
# Seed variation
# --------------------------------------------------------------------------


def test_seeds_vary_layouts(reports) -> None:  # type: ignore[no-untyped-def]
    assert len({world_digest(r.config) for r in reports}) == len(reports)
    assert len({r.config.initial_player_pos for r in reports}) > 30


def test_variation_covers_all_options(reports) -> None:  # type: ignore[no-untyped-def]
    orientations = {ep.orientation for r in reports for d in r.config.doors.values() for ep in (d.endpoint_a, d.endpoint_b)}
    sides = {s.access_side for r in reports for s in r.config.safes.values()}
    perms = {tuple(r.config.initial_key_locations[c][3] for c in ("black", "white", "gray")) for r in reports}
    targets = {t for r in reports for t in r.wall_targets}
    assert orientations == {"horizontal", "vertical"}
    assert sides == {"up", "down", "left", "right"}
    assert perms == set(itertools.permutations(["s1", "s2", "s3"]))
    assert {DEFAULT_GENERATOR_CONFIG.wall_count_min, DEFAULT_GENERATOR_CONFIG.wall_count_max} <= targets


# --------------------------------------------------------------------------
# Bounded retry and explicit failure
# --------------------------------------------------------------------------


def test_impossible_config_fails_explicitly_after_bound() -> None:
    g = GeneratorConfig(wall_count_min=95, wall_count_max=95, max_attempts=3)
    with pytest.raises(GenerationError) as exc:
        generate_world(0, g)
    assert exc.value.attempts == 3 and len(exc.value.reasons) == 3


def test_retry_count_is_exactly_the_bound(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def always_fails(rng, g):  # type: ignore[no-untyped-def]
        calls.append(1)
        raise gen._AttemptFailed("forced")

    monkeypatch.setattr(gen, "_build_candidate", always_fails)
    with pytest.raises(GenerationError):
        generate_world(0, GeneratorConfig(max_attempts=7))
    assert len(calls) == 7


def test_validation_rejection_moves_to_next_attempt(monkeypatch: pytest.MonkeyPatch) -> None:
    real = gen.validate_world_config
    seen = []

    def reject_first(config):  # type: ignore[no-untyped-def]
        seen.append(1)
        if len(seen) == 1:
            raise WorldConfigError(["forced rejection"])
        real(config)

    monkeypatch.setattr(gen, "validate_world_config", reject_first)
    r = generate_world_with_report(5)
    assert r.attempt == 1  # the forced rejection consumed attempt 0
    assert r.config == gen._build_candidate(attempt_rng(5, 1), DEFAULT_GENERATOR_CONFIG)[0]


def test_witness_error_stops_generation_and_is_not_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def broken(config):  # type: ignore[no-untyped-def]
        calls.append(1)
        raise SolvabilityWitnessError("forced defect")

    monkeypatch.setattr(gen, "verify_solvability", broken)
    with pytest.raises(SolvabilityWitnessError):
        generate_world(0)
    assert len(calls) == 1  # not swallowed as a rejection, no next seed/attempt


@pytest.mark.parametrize("bad", [-1, 1.5, True, "3"])
def test_bad_seed_is_refused(bad) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(ValueError):
        generate_world(bad)


@pytest.mark.parametrize(
    "kwargs", [dict(wall_count_min=6, wall_count_max=5), dict(wall_count_min=-1), dict(max_attempts=0), dict(max_placement_tries=0)]
)
def test_bad_generator_config_is_refused(kwargs) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(ValueError):
        GeneratorConfig(**kwargs)


def test_experiment_dense_walls_first_attempt_rate() -> None:
    """Recorded experiment EXP-GEN-1 (map-generator-v1.md §4), not a law.

    Setup: gen-v1, 30 walls/room, seeds 0..39, max_attempts=3.
    Measured: 40/40 accepted on attempt 0 with the per-wall check; about 3% with
    whole-map retry only (seeds 0..299). The threshold 36/40 sits well between
    the two and is tied to these seeds and to gen-v1: re-measure on any new
    generator version instead of loosening it blindly.
    """
    g = GeneratorConfig(wall_count_min=30, wall_count_max=30, max_attempts=3)
    first_try = sum(generate_world_with_report(s, g).attempt == 0 for s in range(40))
    assert first_try >= 36


@pytest.mark.parametrize("field", ["wall_count_min", "wall_count_max", "max_attempts", "max_placement_tries"])
@pytest.mark.parametrize("bad", [True, False, 5.5, 5.0, "5", None, np.int64(5)])
def test_generator_config_requires_strict_int(field, bad) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(TypeError, match=field):
        GeneratorConfig(**{field: bad})


# --------------------------------------------------------------------------
# Reproducibility metadata
# --------------------------------------------------------------------------


def test_manifest_records_everything_needed_to_reproduce() -> None:
    import json
    import platform

    m = generation_manifest(DEFAULT_GENERATOR_CONFIG, "abc123")
    assert m == {
        "generator_version": "gen-v1",
        "generator_config": {"wall_count_min": 5, "wall_count_max": 20, "max_attempts": 100, "max_placement_tries": 200},
        "prng": "numpy.random.PCG64",
        "seed_derivation": "SeedSequence([seed, attempt])",
        "world_canon_version": "world-canon-v1",
        "solvability_method": "solv-witness-v1",
        "numpy_version": np.__version__,
        "python_version": platform.python_version(),
        "code_revision": "abc123",
    }
    json.dumps(m)  # must be JSON-serializable


@pytest.mark.parametrize("bad", ["", "   ", None, 123])
def test_manifest_requires_code_revision(bad) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(ValueError):
        generation_manifest(DEFAULT_GENERATOR_CONFIG, bad)


def test_world_record_identifies_the_world(reports) -> None:  # type: ignore[no-untyped-def]
    import json

    r = reports[0]
    rec = r.record()
    assert rec == {"seed": 0, "attempt": r.attempt, "wall_targets": list(r.wall_targets), "world_sha256": world_digest(r.config)}
    json.dumps(rec)
    # The record alone suffices to regenerate and check the world.
    assert world_digest(generate_world(rec["seed"])) == rec["world_sha256"]
