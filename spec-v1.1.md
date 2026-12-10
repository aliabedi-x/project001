# PROJECT WESTWORLD — PROJECT 001

# Formal Specification v1.1 (`spec-v1.1.md`)

**Research project:** Does a Transformer Learn the World It Predicts?  
**Status:** Consolidated approved simulator behavior; remaining implementation configuration and deferred research decisions are identified in §12.  
**Scope:** Deterministic, partially observable, two-dimensional MicroWorld.  
**Sources:** The supplied consolidated `spec-v1.md` (Main Draft v2 and Addenda 01–04), approved Addendum 05, and the later approved visibility and hidden-lock-state corrections in the project conversation. Scientific protocol controls are retained from the attached `PROJECT WESTWORLD — PROJECT 001: RESEARCH SELECTION & LEARNING PROTOCOL`, especially §§16.10–16.13 and §17.  
**Base file SHA-256:** `ea8ae24b50276567863fbdae5ceb5739fb3edb7504cb1a7b0232b4111d1052db`  
**Pre-consolidation source SHA-256 recorded by v1:** `edaa4f6bc991d9d4ee3b585333503302c9c52d4972e1501df4303672b6aadf56`

This document supersedes `spec-v1.md` and incorporates the approved changes directly in the relevant sections. Later approved corrections take precedence over Addendum 05: visibility is two-dimensional, center-to-center, and whole-cell; door lock state is hidden. There is no 2.5D geometry, eye height, object bounding geometry, or partial-object visibility requirement.

The behavioral decisions formerly labeled U1–U6 are settled below. Exact serialization and generator settings must still be documented and frozen; this document assigns no invented defaults to those settings. Research choices under U7 remain deferred. Acceptance requirements are not claims that an implementation has already passed them.

## 1. Formal model and scientific purpose

The environment is discrete, deterministic, grid-based, and partially observable:

\[
s_{t+1}=T(s_t,a_t),\qquad o_t=O(s_t).
\]

`O` is non-injective: different complete states can produce identical observations. A complete state, together with its static configuration, contains everything needed to determine the next state without consulting earlier history. All rooms and their persistent objects belong to that complete state.

The five transition-rule classes are:

| Class | Meaning |
|---|---|
| R-local | Movement, collision, local door and safe interactions |
| R-possession | Key pickup, inventory, storage and dropping |
| R-compositional | Matching key and door colors for unlocking |
| R-delayed | Automatic relocking after three subsequent actions |
| R-remote | Immediate open/close synchronization of unlocked logical doors of the same color, for every color |

The research asks whether a Transformer learns persistent world structure from prediction. Observations and action history should support investigation of object persistence, hidden spatial structure, tracking unseen changes, recognition of previously visited locations, room connections, and consistent inferred state across actions and room transitions. Ground-truth state is available to evaluation, including possible hidden-state probes and behavioral-consistency measurements, but never through the ordinary observation stream.

Successful prediction of a held-out feature combination is evidence compatible with compositional generalization. It is not alone proof of a coherent or causally used internal world model.

## 2. World geometry and complete state

### 2.1 Four separate room maps

The world contains exactly four separate `10 × 10` maps:

- `BASE`
- `WHITE_ROOM`
- `BLACK_ROOM`
- `GRAY_ROOM`

They are not regions of one `10 × 10` grid. Every room uses local coordinates `(r,c)`, with `r,c ∈ {0,…,9}` and `(0,0)` at the top left. A position reference includes its room: `(room_id,r,c)`.

| Movement | Local coordinate change |
|---|---|
| `move_up` | `(-1,0)` |
| `move_down` | `(+1,0)` |
| `move_left` | `(0,-1)` |
| `move_right` | `(0,+1)` |

The fixed bidirectional room graph is:

| Room A | Room B | Logical door color |
|---|---|---|
| `BASE` | `WHITE_ROOM` | white |
| `BASE` | `BLACK_ROOM` | black |
| `BASE` | `GRAY_ROOM` | gray |
| `WHITE_ROOM` | `GRAY_ROOM` | gray |
| `BLACK_ROOM` | `GRAY_ROOM` | gray |

There is no direct `WHITE_ROOM`–`BLACK_ROOM` connection. The graph and connection colors do not vary with the seed. Each of these five connections has exactly one logical door and two endpoint representations, hence ten inter-room endpoint representations. Endpoint coordinates in the two rooms are generated independently and need not match.

### 2.2 Static configuration and mutable state

Static configuration contains dimensions, room layouts, wall positions, logical-door endpoint positions and orientations, safe positions and access directions, and initial placements. It may be stored separately if available to `T` and `O`.

Mutable state contains:

- Player room and local position, and inventory.
- The location of each of the three keys.
- Shared open/locked state of each logical door.
- Open/closed state and contents of each safe.
- Integer simulation time `t ≥ 0`.
- Every pending automatic-relock event, including its logical door target and remaining countdown.

Leaving a room resets nothing. A safe remains open, a dropped key remains in its room, door states persist, and pending events continue globally. A clone must not share mutable data in a way that permits changes in one state to mutate the other.

### 2.3 Keys and inventory

The color set is `{black, white, gray}`. Exactly one key of each color exists; color uniquely identifies a key. Inventory records key colors or equivalent identities, not a Boolean `has_key`, and can contain all three keys simultaneously.

Every key has exactly one location category:

| Category | Required reference |
|---|---|
| `carried` | Player inventory; no independent ground position |
| `on_ground` | Room and local coordinates |
| `inside_safe` | Safe identity, whose position includes its room |

Different-colored keys may share one ground cell. Keys cannot be duplicated or occupy multiple categories. Each safe holds at most one key.

### 2.4 Logical doors and endpoints

Each logical door has a unique `door_id`, a color, `is_open`, and `is_locked`. An inter-room door also has `endpoint_A` and `endpoint_B`, each recording room, local door-cell position, and orientation.

Both endpoints reference the same state. Unlocking, opening, closing, and automatic relocking are immediately reflected at both endpoints. Endpoint representations are not separate synchronization targets or event targets.

| `is_locked` | `is_open` | Valid state |
|---|---|---|
| true | false | Closed and locked |
| false | false | Closed and unlocked |
| false | true | Open and unlocked |

Locked and open is invalid. The player never occupies a door cell.

Orientation names specify the neighboring cells used for access and crossing:

- **Horizontal:** left and right.
- **Vertical:** above and below.

Only valid traversable cells on the orientation axis grant access to `open`, `close`, or `unlock`. Adjacency from an unrelated side grants no access. Each inter-room endpoint must have at least one valid axial neighbor; later spawn rules explicitly permit a boundary endpoint with only one valid neighbor. This replaces the earlier blanket requirement that both neighbors of every inter-room endpoint be traversable. If both axial neighbors are valid, approach is permitted from either.

Version 1.1 generates exactly these five inter-room logical doors and no internal doors. Historical internal-door rules are outside this version's generated-world scope; adding internal doors requires an explicit extension of that scope.

### 2.5 Safes

Each safe has a unique stable `safe_id`, a room-local position, `is_open`, a designated access side (`up`, `down`, `left`, or `right`), and capacity one key. Only the designated adjacent access position grants interaction; other adjacent positions do not.

Opening a safe never automatically collects its key. Collection requires a separate `pick_up(color)` action. Safes have no specified key lock or automatic-relock mechanism. Safe cells are non-traversable under §2.6. A visible closed safe conceals its contents; a visible open safe reveals its stored key color, if any (§9). Exactly three safes exist, all in `BASE`; no additional safes are generated.

### 2.6 Cell occupancy and placement compatibility

Wall cells, door endpoint cells, and safe cells are non-traversable and cannot be occupied by the player. An open door permits the specified doorway transition; it does not become an occupiable cell. Opening a safe does not make its cell traversable.

Walls, door endpoints, and safes cannot overlap one another. Two safes cannot occupy one cell, and two door endpoint representations cannot occupy one cell. Coordinates in different room maps do not constitute an overlap.

Ground keys are nonblocking and may occupy only traversable cells. Different-colored ground keys may share a cell, including the player's cell. Ground keys cannot overlap a wall, door endpoint, or safe. A stored key is safe content, not a ground key overlapping a solid. Reject invalid initial placements and preserve these constraints after every transition.

## 3. Actions and direct eligibility

The action space is:

| Action | Direct effect |
|---|---|
| `move_up`, `move_down`, `move_left`, `move_right` | Attempt ordinary movement or doorway crossing |
| `open` | Open every accessible eligible closed safe and closed unlocked door |
| `close` | Close every accessible eligible open safe and open unlocked door |
| `unlock` | Unlock every accessible locked door with a matching key in inventory |
| `pick_up(color)` | Collect the uniquely specified key if accessible |
| `drop(color)` | Drop or store the uniquely specified carried key |

Every issued action in this action space consumes exactly one simulation step, including failed, blocked, and no-op actions. The number of affected targets never changes that cost. Invalid API inputs outside this action space are not assigned a simulation behavior by the source.

### 3.1 Atomic multi-target interactions

Determine all direct targets and their eligibility from the same pre-action state. Apply successful direct effects simultaneously. A failed target does not prevent success on another. Mixed doors and safes are processed by the same `open` or `close` action.

A single `unlock` may unlock several doors of different colors if the required keys are carried. It never opens them, consumes keys, or triggers R-remote. A door already in the requested open/closed state is not a successful direct state change and cannot independently trigger synchronization, create or reset an event, or cancel an event.

Deduplicate endpoint representations by logical `door_id`. Directly changed doors remain classified as direct even if another direct target of the same color would also synchronize them. Results must not depend on target iteration order.

### 3.2 Movement and collision

Ordinary movement changes one coordinate by one cell if the destination is traversable. Movement into a wall or safe, outside the current room, or through a closed or locked door fails and leaves the player position unchanged. An unlocked but closed door still blocks crossing. Time and pending events advance even on failure.

Ground keys do not block ordinary movement and are not automatically collected by movement. Version 1.1 has no internal doors. Movement through every generated door follows §4.

### 3.3 Unlocking — R-compositional

For each accessible locked door `d`, unlocking succeeds exactly when inventory contains its matching-color key:

\[
\exists k\in Inventory:\ color(k)=color(d).
\]

Set `is_locked = false`; keep the door closed. The key is not consumed. A wrong or absent key leaves the door locked. Unlocking persists until an explicitly defined rule changes it; subsequent direct closing can create a delayed relock event.

### 3.4 Direct opening and closing

`open` changes every eligible closed, unlocked direct door to open, and every accessible closed safe to open. Locked doors cannot be opened. Door opening does not consume keys and cancels that door's pending event.

`close` changes every eligible open, unlocked direct door to closed, and every accessible open safe to closed. A direct door closure leaves the door immediately unlocked and creates its own countdown of three under §6. Closing a safe does not create a door-relock event.

### 3.5 Pickup — R-possession

`pick_up(color)` targets only the unique key of that color.

A ground key can be collected from the player's current cell or one of the four cardinal neighbors in the **current room**:

\[
|r_p-r_k|+|c_p-c_k|\leq1.
\]

Diagonals and other rooms are out of range. Other keys sharing the ground cell remain unchanged.

A stored key can be collected only if the player is at its safe's designated access cell, the safe is open, and the key is inside it. The ground-key distance rule does not bypass the stored-key access rule.

Successful pickup transfers the key to inventory, removes its former ground/safe location, and leaves the safe open. Ineligible pickup has no direct effect and still advances time.

### 3.6 Dropping and storage — R-possession

`drop(color)` fails without changing ownership when that key is not carried; time still advances.

For a carried key, determine eligible safes from the pre-action state. A safe is eligible exactly when the player occupies its designated access cell in the current room, the safe is open, and the safe is empty.

If one or more eligible safes exist, select the one with the smallest stable `safe_id`. Remove the specified key from inventory and store it in that safe. Identity assignment and the ordering used for `safe_id` comparison must be deterministic and independent of container iteration order. Closed or full safes do not compete with eligible open empty safes, even if their IDs are smaller.

If no eligible safe exists, remove the key from inventory and place it on the ground at the player's current room-local position. This includes cases in which all accessible safes are closed or full. Existing safe contents remain unchanged. Other ground keys may remain on the same cell.

Exactly one destination receives the key. Unlike multi-target `open` and `close`, `drop(color)` never stores one key in several safes. A successful drop does not close the selected safe. Each attempt consumes one step.

## 4. Inter-room movement

No separate `enter_door` action exists. Crossing occurs when:

1. The player stands on a valid traversable axial neighbor of a source endpoint.
2. The movement points into that endpoint's door cell.
3. Its shared logical door is open and unlocked.
4. The destination endpoint has a valid spawn candidate.

Locate the opposite endpoint of that logical door and set the player room and local position to its selected spawn. Crossing consumes one action and never places the player on a door cell. Entry direction at the source does not affect destination priority.

| Destination orientation | First candidate | Fallback |
|---|---|---|
| Horizontal | Immediately right | Immediately left |
| Vertical | Immediately above | Immediately below |

A candidate must be inside the destination map, traversable, and neither a wall, door cell, nor safe cell. Ground keys do not invalidate a spawn candidate. Choose the first valid candidate. If neither is valid, reject the generated map; this is a map-validity failure, not a new gameplay rule. Boundary/corner endpoints use the same test. A closed or locked source door blocks movement, leaves position unchanged, and consumes one step.

## 5. R-remote — all-color synchronization

The rule applies to **black, white, and gray** doors, globally across all rooms and over unique logical doors.

For every color represented among successful direct door openings, set all other unlocked logical doors of that color to open. For every color represented among successful direct door closings, set all other unlocked logical doors of that color to closed.

Remote targets exclude the successful directly changed door set. Locked doors are exempt. Synchronization changes only `is_open`, never `is_locked`. Safes do not trigger or receive this rule. Unlocking alone does not trigger it. A no-op direct `open` or `close` alone does not trigger it.

Remote opening cancels pending automatic-relock events for doors that become open. Remote closing creates no new event. An already-closed remote target with an existing countdown keeps that event, which advances normally. Setting an already-matching remote target to its current value adds no state-change side effects.

A directly changed door must retain its direct classification and, for closing, its own event, even when several accessible doors share a color. Remote effects do not recursively produce further actions or extra simulation steps.

Changes to hidden doors persist immediately in complete state. They are revealed only when the permitted observation later sees the door; no notification exposes hidden changes.

## 6. R-delayed — automatic relocking

A successful **direct** transition from open/unlocked to closed/unlocked creates one event targeted at the logical door with countdown `3`. No new event is created by a failed/no-op `close` or remote-only closing.

Each subsequent action decrements each surviving pre-existing event by one, including successful or blocked movement, successful or failed/no-op interaction, and inter-room crossing. Events are global and advance while the player is elsewhere.

| Moment | Door state | Countdown |
|---|---|---|
| Immediately after successful direct `close` | Closed, unlocked | 3 |
| After first subsequent action | Closed, unlocked | 2 |
| After second subsequent action | Closed, unlocked | 1 |
| After third subsequent action, unless canceled | Closed, locked | Event executed and removed |

The creation action does not decrement its new event. Every successful direct or remote opening cancels the pending event before due-event execution. If the countdown is `1` and the current action opens the door directly or remotely, it remains open/unlocked and does not relock.

Reopening and later directly closing creates a fresh countdown `3`, independent of the canceled event's previous value. Closing an already-closed door never resets its event: a pre-action countdown `2` becomes `1` after that no-op action.

There is at most one event per logical door. Different doors may have independent events. Simultaneous due events must resolve deterministically; they lock distinct doors and therefore commute under the current rule set. No generic conflicting-event last-writer rule is needed or authorized for future event types. Additional event types require a separate explicit specification.

## 7. Authoritative atomic transition sequence

For one action, execute the following phases in order:

1. **Snapshot and target discovery.** Read complete pre-action state; record direct eligibility, movement preconditions, and the set of pre-existing events. All direct targets use this same snapshot.
2. **Direct effects.** Apply successful direct effects simultaneously. Record unique doors actually opened or closed directly.
3. **Remote effects.** For every color with a successful direct open/close, synchronize the other unlocked logical doors of that color. Preserve direct classification; results are independent of iteration order.
4. **Event cancellation and creation.** Cancel events for every door successfully opened directly or remotely. Create countdown `3` for every door successfully closed directly. Mark new events as created in this action; remote-only closures create none.
5. **Pre-existing event advancement.** Decrement only events that existed before this action and survived cancellation. When one reaches zero, lock its still-closed door and remove the executed event. Do not decrement new events.
6. **Time and observation.** Increment `t` exactly once and generate `O(s_{t+1})` from the complete resulting state, after all direct, remote, and delayed effects.

No intermediate phase is emitted as an observation. Atomicity concerns a single simulation action; it does not mean suppressing required due events. Immediate direct and remote opening takes precedence over relocking due in this same transition.

## 8. Episode initialization and structured generation

### 8.1 Initial state

Generate a fresh world using a supplied seed and generation configuration. Identical seed/configuration must produce identical layouts, placements, player location, and entity states.

- Player begins in `BASE` at a seed-selected valid traversable cell, not a wall, door, or safe, with no keys.
- Every door, for every color and room, is initially closed and locked.
- `BASE` contains exactly three safes, each initially closed and containing one key; collectively they contain black, white, and gray.
- No key initially lies on the ground or is carried.
- Each safe has a valid designated access position.
- All three safe access positions and a valid axial interaction position for each of the three `BASE` door endpoints are reachable from the initial player position without obtaining a key or unlocking a door.
- Time starts at `0`; no automatic-relock event is pending.

### 8.2 Deterministic constructive generation

All random choices use a local pseudorandom generator initialized from the episode seed. Unrelated global random state must have no influence. Use a fixed ordering of operations and deterministic stable entity identities.

The generator follows this constructive sequence:

1. Initialize the four separate room grids.
2. Establish the fixed logical-door graph and colors in §2.1.
3. Generate valid door endpoints and orientations.
4. Reserve required doorway access and destination spawn cells.
5. Generate valid positions and access cells for exactly three `BASE` safes.
6. Establish required traversable connections.
7. Select a valid player starting position in `BASE` satisfying §8.3.
8. Add seed-controlled walls only where required connectivity remains intact; reject a proposed placement that disconnects a required route.
9. Populate the three safes with the three uniquely colored keys.
10. Initialize door states, safe states, inventory, simulation time, and pending events as in §8.1.
11. Validate structural, occupancy, reachability, gameplay-solvability, and state-invariant constraints.
12. Accept the episode only if validation succeeds.

The procedure must be bounded and deterministic. Invalid candidates must not cause unbounded retry loops. If generation cannot succeed within its documented bound, terminate with an explicit generation failure; never silently accept an invalid map. The concrete algorithm, PRNG, fixed operation/candidate ordering, seed handling, retry bound, obstacle-density distribution, and failure behavior must be documented in the generation configuration and frozen before dataset generation (§12).

Seed variation may alter endpoint positions/orientations, safe positions/access sides in `BASE`, walls, internal paths, and initial player coordinates. It must not alter room count/dimensions, room graph, connection colors, key count/colors, the three required initially filled `BASE` safes, initial closed/locked door states, or fundamental transition rules. There are exactly five logical doors, ten endpoints, and three safes in total: no optional internal doors or additional safes in any room.

### 8.3 Structural validity and key-free BASE access

Distinguish logical room connectivity from geometric reachability within a room. Both must hold. Within each room, required inter-room doorway access regions must be mutually reachable through traversable paths. For example, `WHITE_ROOM` must allow navigation between its `BASE` and `GRAY_ROOM` doorways. Test structural reachability treating corresponding logical doors as open, independently of initial locks; use actual non-occupiable door and destination-spawn semantics.

From the initial player position in `BASE`, require key-free reachability to all three designated safe access cells and a valid axial interaction cell for each of the three `BASE` inter-room doors. These are access-cell reachability guarantees, not permission to cross a closed or locked door. They must hold without collecting a key or unlocking a door, with the initial solid-cell constraints respected.

Reject configurations with an invalid player spawn; an endpoint with no valid spawn candidate; an inaccessible required safe; a disconnected required doorway route; invalid overlapping placement; or placement incompatible with interaction rules. Boundaries do not exempt endpoints from spawn validation. Walls may create detours but cannot break required paths.

### 8.4 Complete-world gameplay solvability

Every accepted world must admit a valid action sequence beginning at the initial player position that opens the required safes, collects the necessary keys, unlocks and opens the required doors, and successfully reaches each of the four rooms.

Validate this property with a deterministic reachability or planning check sufficient to establish it under the real transition rules: movement and collision, safe access and key pickup, shared logical-door state, destination spawn priority, color synchronization, automatic relocking, and atomic multi-target actions. Geometric connectivity alone is insufficient. A world that fails this property is invalid. The verification method is implementation configuration; the solvability requirement is settled behavior.

## 9. Observation and partial observability

### 9.1 Observation contract

\[
o_t=(LocalView_{5\times5},Inventory).
\]

The player-centered local window covers offsets `[-2,+2]` in row and column in the current room only. It remains exactly `5 × 5` near edges. Inventory is always observable and identifies carried key colors.

The observation contains no ground-truth room identifier, discovery-assigned room identifier, explicit room-recognition signal, complete map, out-of-window or occluded state, remote-change notification, pending-event record, or countdown. Internal IDs/coordinates in complete state are not permission to expose room identity through serialized tokens or metadata. Returning to a previously visited room provides no explicit identity label.

The model must infer room identity and connections from observation/action history. The evaluator may retain ground-truth room labels separately.

Cell categories include:

| Category | Meaning |
|---|---|
| `PLAYER` | Player's own cell |
| `EMPTY` | Visible traversable cell with no observable entity |
| `WALL` | Visible wall, or out-of-bounds observation slot |
| `UNKNOWN` | In-bounds cell hidden by occlusion |
| `DOOR`, `SAFE`, `KEY` | Visible entity contents with permitted observable attributes |

Each cell has a deterministic structured representation capable of retaining every permitted visible entity. The table names semantic categories, not an exclusive single-token precedence rule. `UNKNOWN` must never be treated as `EMPTY`.

- A visible door reveals its color and open/closed state only. `is_locked` is hidden. Closed/locked and closed/unlocked doors with the same color have identical current door observations.
- A visible safe reveals open/closed state. A closed safe conceals both occupancy and stored key color. An open safe reveals its key color if occupied, or that it is empty; visibility of its cell is sufficient, with no separate object-level visibility test.
- Every ground key in a visible cell is represented by color. Multiple ground keys are all retained in a fixed canonical color order. The concrete ordering is serialization configuration, not a license to omit any color.
- The player cell retains `PLAYER` and all co-located ground keys. Player rendering must not overwrite those keys.
- A hidden cell reveals no entity or attribute. Whole-cell visibility does not override closed-safe concealment or hidden door lock state.

Do not expose door/safe IDs, absolute room-qualified positions, or other internal metadata as additional observable entity attributes. Local window slots provide relative positions. Exact field names, delimiters, and token vocabulary are implementation configuration (§12).

The model must infer lock state through action/observation history. For example, a visible door remaining closed after `open` may support an inference; there is no explicit lock readout. No success/failure flag, reason string, event notification, reward/info field, auxiliary target, or diagnostic fed to the model may disclose hidden door state or a hidden change. Messages such as `door_was_locked` and `unlock_success` belong only in separate evaluator/debug logs. Ordinary permitted observation changes remain observable.

### 9.2 Approved two-dimensional cell visibility

Visibility is evaluated only within the player-centered `5 × 5` window in the current room. Each in-bounds cell is either wholly visible or `UNKNOWN`; there is no partial-cell or partial-object observation. If visible, reveal all contents permitted by §9.1. If hidden, reveal none.

For geometry, treat cell `(r,c)` as a unit square centered at `(r,c)`, with interior `(r−1/2,r+1/2) × (c−1/2,c+1/2)`. Draw a straight segment from the player-cell center to the target-cell center. The target is occluded exactly when the open segment intersects the interior of any intermediate wall cell, excluding the player and target cells. Contact confined to a wall's corner or boundary does not block.

Walls are the occluders in this rule. Door/safe non-traversability does not introduce an additional sight-blocking rule. No eye height, 2.5D/3D geometry, object dimensions, or object-specific sight-line test is used.

Out-of-bounds slots are always `WALL` for observation purposes, not actual world cells. In-bounds walls receive no visibility privilege: the first unoccluded wall is visible, but a wall hidden behind another is `UNKNOWN`. A target wall does not occlude itself.

An occluded cell reveals no information about its underlying entity through its token. Replacing an unseen key with an unseen wall must leave that cell's `UNKNOWN` unchanged, provided visibility elsewhere is not changed. Decide visibility before exposing in-bounds contents. Observation must be deterministic, consume no randomness, and never mutate state.

### 9.3 Normative visibility procedure

For each window slot, in order of semantic precedence:

1. Out of bounds → `WALL`.
2. Player cell → visible structured player-cell contents, including ground keys.
3. Center-to-center segment intersects an intermediate wall interior → `UNKNOWN`.
4. Otherwise → all permitted visible contents under §9.1, or `EMPTY` if none.

The mathematical intersection criterion is fixed behavior. An implementation may choose any deterministic intersection method that implements it correctly, including exact corner/boundary semantics; numerical details must not replace it with a different field-of-view algorithm.

The final approved correction makes O5 `UNKNOWN`. For player `P=(5,5)` and target `Q=(4,7)`, the ray is `(r,c)=(5−u,5+2u)`. It enters the interior of wall `(5,6)` for `1/4 < u < 1/2`. This is an interior intersection, not corner-only contact. The earlier visible result is superseded; no special-case exception is retained.

### 9.4 Required occlusion truth table

All coordinates are `(row,column)` in one room; player is `(5,5)`. Unspecified cells are traversable without walls. The wall column below lists **all specified walls**, including target walls where applicable; this corrects the misleading source heading “Intermediate walls” for O1/O4 without changing the fixtures.

| Test | Walls | Target | Required observation |
|---|---|---|---|
| O1 | `(5,6)` | `(5,6)` | `WALL` |
| O2 | `(5,6)` | `(5,7)` | `UNKNOWN` |
| O3 | `(5,7)` | `(5,7)` | `WALL` |
| O4 | `(5,6)`, `(5,7)` | `(5,7)` | `UNKNOWN` |
| O5 | `(5,6)` | `(4,7)` | `UNKNOWN` |
| O6 | `(4,6)`, `(5,6)` | `(4,7)` | `UNKNOWN` |
| O7 | `(4,6)` | `(3,7)` | `UNKNOWN` |
| O8 | `(4,5)`, `(5,6)` | `(4,6)` | Visible actual contents |
| O9 | `(4,6)` | `(5,7)` | Visible actual contents |

Additional required coverage includes all four cardinal directions, all four diagonal quadrants, map edges/corners, multiple intervening walls, corner-only and boundary-only ray contact, horizontal/vertical reflection symmetry where applicable, repeated evaluations, and state non-mutation.

## 10. State invariants

Validate after initialization and every transition:

1. Player occupies exactly one valid traversable cell in exactly one room, never a wall, door cell, or safe cell.
2. Exactly one key exists per color; each is carried, on ground, or in one safe, exclusively. Inventory and key-location records agree.
3. Every safe holds at most one key.
4. All endpoint representations of a logical door reference its one shared state.
5. `is_locked ⇒ not is_open`; unlocked doors may be open or closed.
6. A logical door has at most one pending automatic-relock event.
7. A door with a pending event is closed and unlocked. Opening cancels the event; expiration locks the still-closed door and removes the event.
8. R-remote changes only open/closed state; locked doors are exempt; remote-only closing creates no event.
9. Every valid issued action increments time exactly once, including failures and no-ops.
10. Identical complete state/configuration and action produce identical complete next state and observation, independently of dictionary order, entity order, and unrelated global random state.
11. Hidden state persists across view and room changes; observation does not mutate it.
12. Solid placements are pairwise non-overlapping; every ground key occupies a traversable cell. Player/key and multiple-ground-key co-location remain legal.
13. Version 1.1 contains exactly four `10 × 10` maps, five logical doors with ten endpoints, three `BASE` safes, and three uniquely colored keys. No internal doors or extra safes exist.
14. Model-facing observations and metadata obey §9: no lock-state readout, hidden event signal, concealed safe contents, or room-identity leakage.

## 11. Dataset design and scientific evaluation

### 11.1 Compositional objective

Evaluate combinations of familiar features withheld from training, rather than introducing unfamiliar components. A candidate is successful gray-key/gray-door unlocking while gray keys and gray doors occur separately in other training contexts. This candidate is not a finalized split decision.

Training must include successful and unsuccessful unlock examples. Avoid the shortcut “gray interactions fail.” Distinguish learning equality of colors from memorizing observed outcomes. The full three-by-three key/door color table belongs in simulator validation independently of which pairs training later withholds.

### 11.2 Splits

| Split | Purpose and constraints |
|---|---|
| `D_train` | Assigned seed-controlled layouts and permitted interactions; exclude reserved combinations |
| `D_id` | Held-out episodes from the familiar training distribution; no duplicated training trajectories |
| `D_comp` | Familiar layouts with deliberately held-out feature combinations; isolate compositional novelty from layout novelty |
| `D_layout` | Optional separate evaluation on unseen seeded layouts with familiar rule combinations |

Prefer episode-generation constraints that prevent held-out interactions over removing transitions from the middle of continuous trajectories. Prevent leakage of relevant held-out interactions. Seed assignments, layouts, episode construction, and split membership must be reproducible.

Final held-out combinations, generation policies, episode counts, dataset sizes, and the detailed evaluation procedures, probes, and behavioral-consistency measurements belong to the dataset/research phase and remain undecided. The existing scientific controls below remain in force; this mechanics consolidation does not choose the remaining experimental details. They do not prevent implementing settled simulator mechanics.

### 11.3 Scientific protocol and interpretation controls

The project combines reimplementation, conceptual replication, and extension; it is not a claim to reproduce another paper's numerical results in a different environment. The existing research/learning protocol remains applicable. Consolidating the simulator does not replace its learning tasks, experiment plan, or AI-assistance policy, nor require starting implementation or training as part of this document revision.

Preserve the following experimental controls from that protocol:

1. **Pre-registration and predictions.** Commit `preregistration.md` before the first main run. Record expected numerical outcomes before each experiment. Date and explain later changes, and label their results exploratory.
2. **Held-out evaluation barrier.** Use `D_id` for hyperparameter choice, early stopping, and checkpoint selection. Read `D_comp` only in registered evaluation runs; tuning against it invalidates a held-out compositional claim.
3. **All runs and traceability.** Report all runs, including failures. Exclude a run only under a preregistered technical criterion. Every result records its complete configuration, code revision, seed, and date. Generate research figures from `results/*.jsonl` rather than manually selected numbers.
4. **Seed protocol and statistics.** Retain five seeds for the main E1/E4 claims and three for ablations. Seeds vary initialization and batch order; E4 also regenerates data per seed because its claim concerns the data policy. Report all runs, effect sizes, 95% bootstrap confidence intervals over seeds, and paired differences for matched-seed comparisons. Apply the protocol's Holm–Bonferroni correction when testing rule classes separately. Preregister any rule for adding seeds; do not add them after inspecting the direction of the result.
5. **Controlled comparisons.** Policy comparisons hold token budget and model size fixed. Data-scaling experiments vary data volume while holding other factors fixed. Each ablation changes one factor. Record sensitivity to tokenization, observation size, context length, and probe regularization in the research phase; the standard simulator observation here remains `5 × 5`.
6. **Baselines before Transformer claims.** Retain B0 uniform, B1 persistence, B2 geometric movement, B3 training-only local transition lookup with B2 fallback, and B4 simulator oracle; B5 parameter-matched GRU remains optional. No baseline is fitted to `D_id` or `D_comp`. Use the same tokenization and metrics across models. Validate baselines and the evaluation pipeline before Transformer training. Beating persistence alone does not establish a world model; compare against B3 on rule-bearing steps and `D_comp`. If B3 nearly matches the oracle on `D_id`, place claims on harder compositional and consistency tests rather than easy in-distribution accuracy.
7. **Separate predictive, representational, and behavioral evidence.** Retain exact next-observation match, observation NLL, per-rule accuracy, open-loop rollout, controlled hidden-state probes, and behavioral-consistency evaluation as distinct measurements. A probe that decodes state does not by itself establish causal use. Preserve random-weight and shuffled-label probe controls, layer-wise reporting, and episode-level separation of probe data. Calibrate evaluation on known answers: the simulator oracle must score 100%; the protocol's synthetic linear probe check must reach at least 99%, and random-label control must stay within two percentage points of chance.
8. **Reproducibility and failures.** Reproduce results from a clean checkout with a documented command; deterministic data and baselines must reproduce their hashes. Retain per-rule error analysis, controlled interventions to investigate failures, and at least ten failure episodes showing ground truth alongside predictions. Separate implementation defects from differences in experimental conditions using minimal manually checkable cases.
9. **Scope of claims and extensions.** Report the limits of the chosen model/data scale. Preserve preregistration and a fresh literature check before claiming novelty. Negative findings remain results; follow the existing checkpoint and stop rules rather than expanding experiments merely to seek a favorable result.

These are preserved research controls, not additional transition rules. Concrete held-out combinations, policy implementations, budgets, split sizes, probe targets, and consistency-test definitions still require the U7 research-stage specification. Ground-truth evaluation labels and diagnostic logs remain separate from model-facing observations and prediction targets.

## 12. Implementation configuration and deferred research decisions

The former U1–U6 behavioral questions are resolved in their operative sections: U1 in §9.2–§9.4, U2 in §3.6, U3 in §2.6, U4 in §9.1, U5 in §8.2, and U6 in §8.3–§8.4. They are not outstanding design blockers. The following register distinguishes configuration work from new behavioral decisions.

| Item | Status and remaining work | Constraint |
|---|---|---|
| Visibility implementation | Choose and document a deterministic segment/interior intersection implementation and any numerical conventions. | Must implement the fixed 2D unit-square center-ray rule and all O1–O9 outcomes, including O5 `UNKNOWN`; no heights or object geometry to choose. |
| Observation serialization | Freeze the structured schema, token vocabulary, canonical color order, and deterministic serialization. | Preserve all permitted cell contents, player/key co-location, closed-safe concealment, hidden lock state, and metadata non-leakage. |
| Stable identities | Document deterministic internal `safe_id` assignment and its total ordering; door identities must remain stable as well. | Drop selects the smallest eligible safe ID; IDs do not become model-facing cues. |
| Generator configuration | Document concrete constructive algorithm, PRNG and seed handling, operation/candidate order, obstacle distribution, retry bound, and explicit failure behavior. | Local seeded randomness, bounded termination, fixed object counts, reproducibility, occupancy validity, and reachability are mandatory. No invented parameter defaults are supplied here. |
| Solvability verification | Select and document a deterministic validation method. | Must establish §8.4 under real transition/crossing/spawn rules, rather than only assuming geometric connectivity. |
| U7 — Research protocol details | Final held-out interactions, split construction, generation policies, episode counts, dataset sizes, evaluation procedures, probes, and consistency measures remain for the later research phase. | Preserve §11 and the existing research protocol; do not silently finalize an experimental choice while implementing the simulator. |

No training dataset may be generated until observation encoding, the visibility implementation contract, and map-generator configuration have been documented and frozen. Freeze requirements do not reopen the settled semantics or authorize a different observation stream. Dataset/research acceptance additionally requires finalizing U7.

Implementation representations may be chosen freely where they preserve these contracts (for example sets versus equivalent inventory records, or a stable ordering for commuting due events). Such choices do not require new scientific decisions. Choices affecting behavior or the observation stream must not be hidden as implementation details.

## 13. Required validation and acceptance

The test requirements below preserve the original Phase/Stage 1 suite, Addendum 03 truth table, and Addendum 04 transition suite. They are requirements, not claims that a simulator has already passed them.

### 13.1 Original Stage 1 tests

| Test | Scenario | Required result |
|---|---|---|
| T1 | Same seed/configuration and same action sequence | Identical observations and final state hash |
| T2 | Attempt movement into wall | Same player position; time advances |
| T3 | Complete three-by-three key/door color truth table | Matching key unlocks eligible locked door; nonmatching key does not; check other access preconditions |
| T4 | Direct closure and three subsequent actions | Exact relock timing, cancellation, and advancement on failed actions |
| T5 | Hidden remote state change | Complete state changes without current-view leakage; later visible observation shows it |
| T6 | Clone state and mutate one copy | Other copy remains unchanged |

### 13.2 Required transition tests
| Test | Scenario | Expected result |
|---|---|---|
| TR1 | Unlock one endpoint of an inter-room door | Both endpoints reflect the shared unlocked state |
| TR2 | Move into an open inter-room door | One-step transition to the destination room |
| TR3 | Move into a closed door | Player stays in place; time advances |
| TR4 | Approach an open inter-room door from either valid side | Both entry directions succeed |
| TR5 | Directly open one unlocked white door | Other unlocked white doors open |
| TR6 | Directly close one unlocked gray door | Other unlocked gray doors close |
| TR7 | Remote synchronization with a locked door | Locked door remains unchanged |
| TR8 | Directly close A and remotely close B | Only A receives a new countdown |
| TR9 | Directly close two accessible doors | Both receive independent countdowns of three |
| TR10 | Close an already-closed door | No new event; existing countdown progresses |
| TR11 | Open a door with a pending countdown | Pending event is canceled |
| TR12 | Remotely open a door with a pending countdown | Pending event is canceled |
| TR13 | Reopen and directly close a door again | Fresh countdown of three |
| TR14 | Execute three subsequent actions after direct close | Door relocks exactly on the third action |
| TR15 | Execute failed actions while an event is pending | Countdown still advances |
| TR16 | Execute direct multi-target close with remote effects | Result is independent of target iteration order |
| TR17 | Execute open/close on an already-matching door state | No remote synchronization triggered by that no-op alone |
| TR18 | Cross into another room with a pending event elsewhere | Event continues advancing |
| TR19 | Observe a remote change outside the current view | Hidden change persists without direct observation leakage |
| TR20 | Repeat the same state/action transition | Identical next state and observation |

### 13.3 Additional coverage derived from the approved contracts

These cases make settled rules testable; they add no new behavior:

- Assert all four maps are separate `10 × 10` maps and the five logical connections have ten endpoint representations with the fixed colors.
- Check endpoint shared state after direct/remote opening and closing, unlocking, and delayed locking; never schedule one event per endpoint.
- Check both destination orientation priorities, one-valid-neighbor fallbacks, boundary/corner cases, independent endpoint coordinates, blocked locked/closed crossings, and rejection when neither spawn candidate is valid.
- Cover black, white and gray synchronization for opening and closing, including locked exemptions and multiple directly changed colors.
- For two same-color directly closed doors and another remotely closed door, assert both direct doors have countdown `3`, while the remote-only door receives none.
- Permute direct-target and logical-door iteration order; assert identical results, including mixed safe/door targets and partially failing target sets.
- Check no-op `open` and `close` produce no propagation on their own; a successful other direct target may still trigger synchronization.
- Check a no-op `close` advances an existing countdown without resetting it, and remote closing of an already-closed pending door preserves then advances its event.
- At countdown `1`, check both direct and remote opening cancel expiration in the same action.
- Check ground pickup from the same cell and four cardinal neighbors, failure diagonally or in another room, and targeted selection among co-located keys.
- Check wrong safe access side, closed-safe pickup failure, separate open/pickup, specific-key drop failure, empty-safe storage, full/closed-safe ground fallback, capacity and key conservation.
- Check initial closed/locked doors, closed filled safes, empty inventory, time zero, no events, and required structural/reachability validation.
- Check observation shape, inventory, out-of-bounds `WALL`, in-bounds occluded-wall `UNKNOWN`, hidden-room-ID absence, no room-recognition signal, and persistence without leakage across room changes.
- Run all O1–O9, including corrected O5 `UNKNOWN`, and the additional symmetry/edge/leakage/non-mutation requirements in §9.4.

Additional acceptance coverage for the now-settled U2–U6 contracts:

- Multiple accessible safes: choose the smallest stable ID among open empty safes only; ignore smaller closed/full safes; fall back to ground only when none is eligible. Permuting safe iteration order must not change the result.
- Both open and closed safes block movement. Reject all solid overlaps, duplicate solid occupancy, and ground keys on solids. Verify movement through ground-key cells without automatic pickup.
- Visible cells retain every ground key and the player when co-located. Closed safes with different hidden contents produce identical observations; visible open safes reveal their key color or emptiness. Hidden open safes still reveal nothing.
- Same-color closed doors differing only in `is_locked` produce identical current door observations. Unlocking without a visible open/closed change emits no success flag. A hidden remote change or automatic relock emits no model-facing event/countdown/diagnostic; later permitted visible effects can support inference.
- Verify all key-free `BASE` spawn-to-safe and spawn-to-door access paths, every required intra-room doorway route, and a valid full-world action sequence under the actual rules.
- Repeat initial-state generation with the same seed/configuration after perturbing unrelated global RNG state; require identical complete states and serialization. Assert the exact object counts and absence of internal doors or extra safes.
- Exercise the documented retry bound and explicit generation-failure path; invalid maps must never be accepted or retried indefinitely.

The configured serialization and generator must receive reproducibility checks once selected. Tests must enforce approved behavior without introducing unapproved defaults for the remaining configuration or U7.

### 13.4 Completion criteria

The simulator is accepted when the original T1–T6 tests, TR1–TR20, finalized O1–O9 and geometric edge coverage, initialization/generation constraints, observation non-leakage constraints, and all state invariants pass. This includes deterministic safe selection, solid-cell collision rules, key conservation, independent cloning, bounded reproducible generation, key-free `BASE` access, and real-rule full-world solvability.

End-to-end reproducibility also requires recording the implementation configuration in §12. A behaviorally consistent specification is not evidence that these checks already pass. Research acceptance additionally requires finalizing U7 and applying the scientific protocol in §11.

## 14. Consolidation audit record

- Retained four independent room maps, room-qualified complete-state positions, and the fixed five-edge graph with one shared logical state per door and ten endpoints.
- Retained all-color R-remote, locked-door exemptions, snapshot eligibility, atomic multi-target effects, direct-target classification, one-action cost, one-event-per-logical-door constraint, and the authoritative six-phase update order.
- Retained exact three-subsequent-action relock timing, no-op behavior, cancellation by direct/remote opening, persistence across room transitions, and clone independence.
- Retained axial access, one-valid-neighbor endpoint support, both destination orientation priorities, and crossing without occupying door cells.
- Incorporated deterministic minimum-eligible-`safe_id` drop selection and ground fallback; retained capacity one, targeted pickup/drop, pickup distance, and key conservation.
- Settled collision and placement: wall/door/safe cells are non-traversable; solids do not overlap; ground keys are nonblocking, may share cells with each other/player, and cannot overlap solids.
- Replaced the earlier visibility conflict and superseded 2.5D proposal with 2D center-to-center wall-interior occlusion, whole-cell visibility, and nonblocking corner/boundary-only contact. Corrected O5 to `UNKNOWN` while preserving O1–O4 and O6–O9.
- Settled structured observation semantics, retaining all co-located ground keys, closed-safe concealment, visible open-safe contents, and visible door color/open state while hiding lock state and all leaking success/failure/event signals.
- Fixed generated scope to four `10 × 10` maps, five logical doors, three `BASE` safes, and three uniquely colored keys; excluded optional internal doors and extra safes.
- Incorporated local seeded constructive generation, fixed order, bounded failure, key-free `BASE` access to all safe/door access cells, intra-room connectivity, and full-world solvability under real rules.
- Preserved named T, O, and TR tests, scientific aims, split constraints, leakage controls, reproducibility, and the distinction between simulator acceptance and deferred research acceptance.
- Removed the obsolete unresolved U1–U6 register and separated remaining implementation configuration from behavioral decisions and deferred U7.

**End of consolidated specification.**
