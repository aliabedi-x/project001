# PROJECT WESTWORLD — PROJECT 001

# Map Generator `gen-v1`

**Status:** Implemented in `microworld/generator.py`, tested in `tests/test_generator.py`. Draft for freezing (spec §12, "Generator configuration").
**Scope:** The generation configuration that spec §8.2 requires to be documented: algorithm, PRNG and seed handling, operation order, obstacle distribution, retry bound and failure behavior.
**Spec refs:** §2.1, §8.1, §8.2, §8.3, §8.4, §12, §13.3.

## 1. Contract

```python
generate_world(seed: int, gen_config: GeneratorConfig = DEFAULT_GENERATOR_CONFIG) -> WorldConfig
generate_world_with_report(seed, gen_config) -> GenerationResult  # config, seed, attempt, wall_targets
```

Every returned world:

1. has the fixed graph of 4 rooms and 5 logical doors, with fixed colors and door ids;
2. has seed-dependent endpoint positions and orientations, safe positions and access sides, walls, player start and key-to-safe assignment;
3. passes `validate_world_config()` (sections A–H);
4. passes `verify_solvability()` (`solv-witness-v1`);
5. is identical for an identical `(seed, gen_config)`, independent of global random state.

## 2. Parameters (`GeneratorConfig`)

| Parameter | Value in `gen-v1` | Meaning |
|---|---|---|
| `wall_count_min` | 5 | Minimum wall count per room |
| `wall_count_max` | 20 | Maximum wall count per room, inclusive |
| `max_attempts` | 100 | Attempt bound per seed |
| `max_placement_tries` | 200 | Sampling tries per endpoint, safe, within one attempt |

All four parameters must be built-in `int`; `bool`, `float` (even `5.0`), `str`, `None` and numpy integers are refused with `TypeError`.

The wall range 5–20 is a deliberately conservative first choice for 10×10 rooms. It may be changed later as a research variable.

## 3. PRNG and seed handling

- **PRNG:** numpy `PCG64`.
- **Per-attempt seeding:** attempt `k` of seed `s` uses `Generator(PCG64(SeedSequence([s, k])))`.
  - Attempts are independent: attempt `k` can be rebuilt alone, and a change in how much randomness attempt 0 consumes does not change attempt 1.
- **Seeds:** non-negative integers only. `bool`, floats and strings are refused.
- **No global state:** neither Python's `random` nor numpy's global generator is read.

## 4. Algorithm (hybrid)

One attempt follows the order of spec §8.2. Every sampling step uses the attempt's own generator, in the fixed order below.

| Step | Operation |
|---|---|
| 1–2 | Empty rooms; fixed `DOOR_GRAPH` in order `d_base_white, d_base_black, d_base_gray, d_white_gray, d_black_gray`. |
| 3–4 | For each door in that order, endpoint `a` then `b`: sample a cell and an orientation. Reject the sample if the cell is solid or reserved, or if no spawn candidate is valid. Otherwise reserve the spawn as a **required cell**. |
| 5 | Safes `s1, s2, s3` in `BASE`: sample a cell and an access side. The cell must be free and the access cell in bounds and not solid. Reserve the access cell as a required cell. |
| 6 | In every room, all required cells must lie in one 4-connected component. Otherwise the **attempt fails**. |
| 7 | Player start: uniform over the `BASE` component that contains the required cells. The start becomes a required cell. |
| 8 | Walls, rooms in order `BASE, WHITE_ROOM, BLACK_ROOM, GRAY_ROOM`. Draw `target ~ U{min..max}`, then go through the free cells in a seeded random permutation. A cell becomes a wall only if the room's required cells stay connected; **otherwise only that cell is skipped**. If fewer than `target` walls fit, the attempt fails. |
| 9 | Keys: a seeded permutation of `(black, white, gray)` is assigned to `(s1, s2, s3)`. |
| 10 | Doors closed and locked, safes closed, no keys carried or on the ground. Time 0 and no events come from `WorldState.from_config`. |
| 11 | `validate_world_config()`. A `WorldConfigError` fails the attempt. |
| 12 | `verify_solvability()`, then accept. |

**Why the spawn prediction is stable.** The simulator's spawn is the first valid candidate (§4). When an endpoint is placed, any earlier candidate is already invalid and stays invalid. The chosen candidate is reserved, so it can never become solid. A test checks that the reserved spawn equals the simulator's spawn in every generated world.

**Why hybrid and not whole-map retry.** Measured on seeds 0–299, the share of first attempts that are valid:

| Walls per room | With per-wall check | Whole-map retry only |
|---|---|---|
| 12 | 99% | 79% |
| 20 | 99% | 42% |
| 30 | 99% | 3% |
| 45 | 99% | 0% |

Without the per-wall check, the success rate falls roughly exponentially with density.

**Recorded experiment EXP-GEN-1** (`test_experiment_dense_walls_first_attempt_rate`):

- setup: `gen-v1`, 30 walls per room, seeds 0–39, `max_attempts=3`;
- measured: 40 of 40 accepted on attempt 0;
- threshold in the test: at least 36 of 40, about halfway in the gap to whole-map retry (about 3%).

This is a statistical measurement tied to these seeds and to `gen-v1`, not a law. On a new generator version it must be measured again, not loosened blindly.

## 5. Failure behavior

| Event | Handling |
|---|---|
| Skeleton cannot be completed, required cells disconnected, or walls do not fit | Attempt fails; next attempt |
| `WorldConfigError` from validation | Attempt fails; next attempt |
| `max_attempts` attempts failed | `GenerationError(seed, attempts, reasons)`: explicit failure, never a silently accepted map |
| `SolvabilityWitnessError` | **Not caught.** It means an implementation defect (`solvability-verification-v1.md` §7). Dataset generation stops; it never moves on to the next attempt or seed. |

With the default parameters, about 0.9% of first attempts fail, all in step 6, and the validator has never rejected a generated candidate (seeds 0–1999).

## 6. Known distribution restrictions

- **Stronger connectivity than §8.3.** The generator keeps all required cells of a room in one component. §8.3 only needs, from each spawn and from the start, *some* access cell of each other endpoint. Valid worlds where a door's spawn lies in a separate pocket of `BASE` (as in the "split BASE" test world of `test_solvability.py`) are therefore never generated. This is a property of the data distribution and should be kept in mind for `D_layout` evaluation.
- **Sampling bias of the wall procedure.** Walls are chosen in a random order, and a wall is skipped if it would disconnect required cells. This guarantees the routes, but it shapes the distribution:
  - a uniform `wall_target` does **not** give a uniform distribution over layouts with that many walls;
  - cells whose walling would cut a route are never walls, so the area around required cells is systematically more open;
  - layouts that can be reached by many insertion orders are more likely than layouts reachable by few.

  This is not a bug, but it is a property of the dataset distribution and must be stated in the dataset documentation.
- **Wall count is not difficulty.** More walls do not necessarily make navigation harder. Better candidate measures are shortest-path lengths between required cells, dead-end count and connectivity patterns. These are not computed yet.

## 7. Reproducibility metadata (manifest contract)

Every generated dataset records two levels of metadata.

**Dataset level**, from `generation_manifest(gen_config, code_revision)`:

| Field | Example |
|---|---|
| `generator_version` | `gen-v1` |
| `generator_config` | all four `GeneratorConfig` values |
| `prng` | `numpy.random.PCG64` |
| `seed_derivation` | `SeedSequence([seed, attempt])` |
| `world_canon_version` | `world-canon-v1` |
| `solvability_method` | `solv-witness-v1` |
| `numpy_version` | `2.5.5` |
| `python_version` | `3.12.13` |
| `code_revision` | supplied by the dataset writer, for example the git commit; required and non-empty |

**Per world**, from `GenerationResult.record()`: `seed`, `attempt`, `wall_targets`, `world_sha256`.

The per-world record is enough to regenerate the world and check it: `world_digest(generate_world(seed)) == world_sha256`.

## 8. Canonical representation and golden tests

`microworld/canonical.py` defines `world-canon-v1`, the long-term source of truth for comparing worlds:

- explicit sorted order: rooms, doors and safes by id, keys by color, walls by `(row, col)`;
- JSON with sorted keys, no whitespace, ASCII, UTF-8;
- the digest is SHA-256 of those bytes.

It never uses `repr()`, dict insertion order or object display. `endpoint_a` / `endpoint_b` keep their given order, so this is a representation of the config rather than of the logical world.

`test_golden_world_digests_are_frozen` pins the digests of seeds 0, 1, 2 and 12345. Any change to walls, endpoints, orientations, safes, access sides, keys, the start or the initial states changes the digest.

## 9. Versioning

Recorded as `gen-v1` together with the manifest of §7. Any change to the algorithm, the order of random draws, the PRNG or the default parameters needs a new generator version and new golden digests. Any change to the canonical form needs a new `world-canon` version.
