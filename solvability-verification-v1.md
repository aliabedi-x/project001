# PROJECT WESTWORLD — PROJECT 001

# Solvability Verification `solv-witness-v1`

**Status:** Draft for freezing (spec §12, "Solvability verification"). Not yet implemented.
**Scope:** The deterministic method that establishes spec §8.4 (complete-world gameplay solvability) for a generated `WorldConfig`.
**Precondition:** The config has already passed `validate_world_config()` sections A–H (structure, overlaps, access and spawn cells, initial state, and §8.3 reachability).
**Out of scope:** Policies that generate training trajectories (U7). The witness defined here is a verification artifact only; it is not a data-generation policy and must not be reused as one without a separate research decision.

## 1. What §8.3 and §8.4 each establish

| Section | Claim | Kind of check |
|---|---|---|
| §8.3 | Required geometric routes exist inside rooms | BFS over grid cells (done: section H) |
| §8.4 | A player obeying the real transition rules can actually reach every room | Needs keys, doors, safes and events, so not a grid property |

Geometric connectivity alone does not satisfy §8.4 (spec §8.4 says so explicitly).

## 2. Goal

> **Goal.** There exists a finite sequence of actions, starting from the initial state `WorldState.from_config(config)`, such that during its execution the player occupies each of the four rooms `BASE`, `WHITE_ROOM`, `BLACK_ROOM`, `GRAY_ROOM` at least once. `BASE` counts as visited at time 0.

The goal is a property of the whole trajectory, not of a final state: the set of visited rooms is part of what is checked.

**One sequence vs. each room separately.** Requiring one sequence that visits all four rooms is the stronger reading. It costs nothing here: keys are never consumed, so once all three keys are carried any relocked door can be unlocked again, and §8.3 H2 guarantees routes between the doors of each room. The stronger reading is used.

## 3. Why not a full state-space search

A complete search would need a state of: player room and position; location of each of the three keys; `is_open` and `is_locked` of each of the five doors; `is_open` of each of the three safes; every pending relock event with its countdown; and the visited-room set. That space is large, and a search over it is easy to get subtly wrong (for example by re-implementing transition rules). It is unnecessary, because §4 gives a constructive witness whose success follows from checks that already run.

## 4. The constructive witness

The witness is a fixed, deterministic plan built from static geometry and the static initial config only. The planner never predicts mutable state; all state is observed by executing the plan (§6).

### 4.1 Deterministic primitives

- **Path.** `path(room, from, targets)` is a shortest path by breadth-first search over the traversable cells of `room` (in-bounds, not a wall, door endpoint or safe), with cardinal moves expanded in the fixed order `move_up, move_down, move_left, move_right`. The target reached is the first one dequeued among `targets`; this makes the choice deterministic when several targets are equally near. The result is a list of move actions (possibly empty).
- **Access cells of an endpoint.** Its valid axial neighbors (`endpoint_access_cells`).
- **Safe access cell.** The cell on the safe's designated access side.
- **Step toward a door.** From a cell axially adjacent to an endpoint, the single move whose delta equals `endpoint.pos − cell`.

### 4.2 Phase 1: collect all three keys

For each safe in ascending `safe_id`:

1. `path(BASE, current, {access cell of the safe})`
2. `open`
3. `pick_up(c)`, where `c` is the key color assigned to that safe in `initial_key_locations`.

After phase 1 the inventory is expected to be `{black, white, gray}`.

### 4.3 Phase 2: visit the other rooms through the three BASE doors

For each door with an endpoint in `BASE`, in ascending `door_id`:

1. `path(BASE, current, access cells of the BASE endpoint)`
2. `unlock`
3. `open`
4. Step toward the BASE endpoint. Expected: the player is now in the door's other room, at `Spawn(other endpoint)`.
5. Step toward the other endpoint. Expected: the player is back in `BASE`, at `Spawn(BASE endpoint)`.

By the fixed room graph (§2.1), the three BASE doors lead to `WHITE_ROOM`, `BLACK_ROOM` and `GRAY_ROOM`. The doors `WHITE_ROOM–GRAY_ROOM` and `BLACK_ROOM–GRAY_ROOM` are never used.

### 4.4 Length bound

Each path has at most 99 moves (a room has 100 cells). Phase 1 has at most `3 × (99 + 2)` actions and phase 2 at most `3 × (99 + 5)`, so the witness has at most **615** actions. The executor aborts if this bound is exceeded.

## 5. Why the witness succeeds on every config that passed A–H

Each step's success follows from an existing check or from a transition rule:

| Step | Justification |
|---|---|
| Phase 1, reach each safe's access cell | H1: every safe access cell is in the start region `R0`. The player stays in `R0` throughout phase 1, because every target is in `R0` and paths stay inside one connected component. |
| `open` opens the safe | The player is on its designated access cell (§2.5). The safe starts closed (G). |
| `pick_up(c)` succeeds | The safe is open, the key is inside it (G), and the player is on its access cell (§3.5). |
| Side effects of `open` in phase 1 | All doors are still locked (G), so `open` cannot open a door; it can only open other safes accessible from the same cell, which is harmless. |
| Phase 2, reach the first BASE door | H1: at least one access cell of each BASE endpoint is in `R0`, and after phase 1 the player is still in `R0`. |
| Reach each later BASE door | H2 for `BASE`: from `Spawn(e_i)` at least one access cell of every other BASE endpoint is reachable, and after step 5 the player is exactly at `Spawn(e_i)` of the previous door. |
| `unlock` unlocks the door | The player is on an axial access cell and carries the matching key (§3.3). |
| `open` opens the door | The door is accessible, unlocked and closed (§3.4). |
| Step 4 crosses | The player is on an axial neighbor, the move points into the door cell, the logical door is open and unlocked, and the destination endpoint has a valid spawn (E) (§4). |
| Step 5 crosses back | `Spawn(e) ∈ Access(e)` (spawn candidates are the axial neighbors), so the player is on an axial neighbor of the other endpoint; the door is still open (see next row); the BASE endpoint has a valid spawn (E). |
| No door closes or relocks | The witness never issues `close`. Remote closing is triggered only by a direct close, and relock events are created only by a direct close (§5, §6). No events exist initially (G). So no door ever closes or relocks during the witness. |
| Side effects of `unlock` / `open` in phase 2 | They can only unlock or open other accessible doors and remotely open other unlocked doors of the same color. Opening never blocks a later step. |
| Moves along paths succeed | BFS uses exactly the simulator's solids: walls, door endpoints (open or closed) and safes (open or closed) block; ground keys do not (§2.6, §3.2). |

**Conclusion.** Sections E, H1 and H2 restricted to `BASE` together are sufficient for §8.4. H2 for the other three rooms is required by §8.3 but is not needed for §8.4.

## 6. Execution on the real simulator

The witness is checked by running it, not by reasoning about a separate model of the rules:

1. Create `MicroWorldEnv.from_config(config)` and execute every action with `env.step(action, validate=True)`, so state invariants are checked after every transition.
2. After every step, record `env.state.player_room` into the visited set.
3. Check expectations from the real state at these points:
   - after each `pick_up(c)`: `c ∈ env.state.inventory`;
   - after phase 1: `env.state.inventory == {black, white, gray}`;
   - after phase 2 step 4: `player_room` is the door's other room;
   - after phase 2 step 5: `player_room == BASE`;
   - at the end: the visited set is all four rooms.
4. The planner does not read `env.state` to choose actions, except to know the current position for the next `path` call. Expected outcomes are only asserted, never assumed.

## 7. Output and failure semantics

**On success** the check returns a certificate:

- `method = "solv-witness-v1"`
- the action sequence (the witness)
- its length
- the visited-room set (always all four)

Because the simulator is deterministic, anyone can replay the witness from `WorldState.from_config(config)` and must observe the same visits.

**On failure** the check raises `SolvabilityWitnessError` with the phase, the step index, the expected outcome and the observed state. By §5 this cannot happen for a config that passed A–H. A failure therefore means an implementation defect, either in the simulator, in `validate_world_config()`, or in this argument. It must stop dataset generation loudly. It must not be counted as an ordinary map rejection, which would silently hide the defect.

## 8. Limitations

- **Sufficient, not necessary.** The witness proves solvability; it does not show that every solvable world passes. A world that fails H2 might be solvable by a stranger route, but it is already invalid under §8.3, so this never changes the final accept/reject decision.
- **Two doors are not exercised.** `WHITE_ROOM–GRAY_ROOM` and `BLACK_ROOM–GRAY_ROOM` are covered by geometric checks (E, H2) but not by real-rule execution. A later, optional extension could also traverse them; it is not required by §8.4 and is not part of `solv-witness-v1`.
- **Not a training policy.** The witness always opens safes in `safe_id` order and visits doors in `door_id` order. Using it to generate data would bias trajectories and must be decided separately (U7).

## 9. Acceptance tests (for the implementation)

1. **Reference world.** The witness succeeds on the reference world of `tests/test_world_validation.py`, visits all four rooms, and is at most 615 actions long.
2. **Replay.** Replaying the returned action sequence on a fresh environment reproduces the same visited set and final state hash.
3. **Determinism.** Running the check twice, or after perturbing unrelated global random state, returns an identical certificate.
4. **Real rules only.** The check uses `MicroWorldEnv.step(validate=True)`; a test that injects a deliberately broken transition (for example `open` that never opens doors) makes the check raise `SolvabilityWitnessError`, not silently pass.
5. **Hard layouts.** Worlds where the BASE spawn of a door lies on the far side of that door from the start region, where paths need long detours, and where a door access cell is also a safe access cell all succeed.
6. **Precondition.** Calling the check on a config that fails `validate_world_config()` is refused with that validation error, before any witness is executed.
7. **No close, no events.** The witness contains no `close` action, and no pending relock event exists at any step of its execution.

## 10. Versioning

This method is identified as `solv-witness-v1` and recorded with every generated dataset. Changing the goal, the plan, the ordering rules or the failure semantics requires a new version.
