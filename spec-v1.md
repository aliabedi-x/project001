# PROJECT WESTWORLD — PROJECT 001

# Formal Specification (`spec.md`)

**Research project:** Does a Transformer Learn the World It Predicts?  
**Status:** Consolidated approved mechanics; explicit unresolved implementation contracts in §12.  
**Scope:** Deterministic, partially observable MicroWorld.  
**Source:** Main Draft v2, Addenda 01–04, and the intervening color-synchronization and hidden-room-identity decisions in the supplied document.  
**Source SHA-256:** `edaa4f6bc991d9d4ee3b585333503302c9c52d4972e1501df4303672b6aadf56`

This document replaces the accumulated main specification and addenda. Later approved decisions take precedence. Proposed implementation techniques are not promoted to approved rules. No unresolved choice receives an invented default. The simulator core can be implemented from the settled contracts below; full end-to-end acceptance remains conditional on §12, especially the visibility conflict.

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

Internal doors, if present, follow the same locking, interaction, color-synchronization, and delayed-event rules. They connect two valid traversable cells within one room and do not change rooms. Their inclusion in generated layouts is not mandated; see §12.

### 2.5 Safes

Each safe has a unique identity, a room-local position, `is_open`, a designated access side (`up`, `down`, `left`, or `right`), and capacity one key. Only the designated adjacent access position grants interaction; other adjacent positions do not.

Opening a safe never automatically collects its key. Collection requires a separate `pick_up(color)` action. Safes have no specified key lock or automatic-relock mechanism. Their cell occupancy and rendering contracts need the remaining decisions in §12.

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

Ordinary movement changes one coordinate by one cell if the destination is traversable. Movement into a wall, outside the current room, or through a closed or locked door fails and leaves the player position unchanged. An unlocked but closed door still blocks crossing. Time and pending events advance even on failure.

For an internal open unlocked door, an axial movement into its adjacent door cell moves directly to the opposite traversable cell in the same room. The door cell is skipped in one action. For example, player `(3,4)`, door `(4,4)`, destination `(5,4)` requires `move_down` (the source's `move_right` example was a coordinate error).

Movement through an inter-room door follows §4 instead of an internal-door geometric jump.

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

When the specified carried key is dropped at the access position of a single applicable open empty safe, remove it from inventory and store it in that safe. When the applicable safe is closed or open but full, drop the key onto the ground at the player's current room-local position; a full safe's contents remain unchanged. Elsewhere, drop onto that ground position. Ground cells can hold multiple keys of different colors.

If several safes share the same access position, the destination-selection rule is unresolved (§12). Do not duplicate the key, silently choose an iteration-order winner, or invent an object-placement prohibition to resolve that case.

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

A candidate must be inside the destination map, traversable, and neither a wall nor a door cell. Choose the first valid candidate. If neither is valid, reject the generated map; this is a map-validity failure, not a new gameplay rule. Boundary/corner endpoints use the same test. A closed or locked source door blocks movement, leaves position unchanged, and consumes one step.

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

- Player begins in `BASE` at a seed-selected valid traversable cell, not a wall or door, with no keys.
- Every door, for every color and room, is initially closed and locked.
- `BASE` contains exactly three safes, each initially closed and containing one key; collectively they contain black, white, and gray.
- No key initially lies on the ground or is carried.
- Each safe has a valid designated access position.
- All three safe access positions are reachable from the initial player position without obtaining any key or unlocking a door.
- Time starts at `0`; no automatic-relock event is pending.

### 8.2 Generation stages

Use structured, seed-controlled generation rather than unrestricted random wall placement:

1. Establish the fixed graph in §2.1.
2. Generate door endpoint positions and orientations compatible with connections and spawn constraints.
3. Establish valid traversable routes between required connection points.
4. Place the three `BASE` safes and their valid access positions.
5. Establish initial-player reachability to all three safe access positions.
6. Add additional walls/obstacles under seed control.
7. Validate every required connectivity, interaction, spawn, and invariant constraint.
8. Accept only valid maps; deterministic regeneration must preserve seed reproducibility.

The exact generation algorithm is not approved yet (§12).

Seed variation may alter door positions, safe positions in `BASE`, walls, internal paths, and initial player coordinates. It must not alter room count/dimensions, room graph, connection colors, key count/colors, the three required initially filled `BASE` safes, initial closed/locked door states, or fundamental transition rules.

### 8.3 Structural validity

Distinguish logical room connectivity from geometric reachability within a room. Both must hold. Within each room, traversable regions associated with required inter-room doors must be mutually reachable. For example, `WHITE_ROOM` must allow navigation between its `BASE` and `GRAY_ROOM` doorways. Test structural reachability treating relevant doors as open, independently of initial locks; use actual non-occupiable door and spawn semantics.

Reject configurations with an invalid player spawn; an endpoint with no valid spawn candidate; an inaccessible required safe; a disconnected required doorway route; invalid overlapping placement; or placement incompatible with interaction rules. Boundaries do not exempt endpoints from spawn validation. Walls may create detours but cannot break required paths.

The source requires safe access from spawn and connectivity among doorway regions separately. Their connection to one another in `BASE`, and a complete gameplay-solvability acceptance condition, need clarification (§12).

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

Visible entities expose relevant visible attributes, including door/safe state. Exact multi-entity encoding and safe-content visibility remain in §12. `UNKNOWN` must never be treated as `EMPTY`.

### 9.2 Geometric Visibility and Occlusion

The environment uses deterministic geometric visibility rather than discrete grid-path visibility.

The world remains a two-dimensional grid for movement and state transitions. Visibility is computed using a simplified three-dimensional geometric representation of the environment.

Walls are modeled as opaque volumetric obstacles. The player has a fixed eye position, and observable entities have defined geometric bounds.

A target is visible if at least one unobstructed line segment connects the player's eye position to a visible part of that target's geometry.

If every such line segment is blocked by opaque geometry, the target is occluded.

The visibility mechanism does not simulate lighting intensity, shadows, reflections, refraction, or human visual perception.

### 9.3 Visibility Algorithm

For each candidate cell within the local 5 × 5 observation window:

1. Determine its geometric extent and any entities occupying it.
2. Construct visibility rays from the player's eye position to the relevant visible surfaces of the target geometry.
3. Test whether opaque obstacles intersect those rays before they reach the target.
4. Mark the target visible if an unobstructed ray exists.
5. Otherwise, represent the target as `UNKNOWN`.

A visible wall is represented as `WALL`. A wall fully hidden behind another wall is represented as `UNKNOWN`.

Out-of-bounds observation slots remain `WALL`.

Visibility computation must be deterministic and must not mutate the complete world state.

**Implementation parameters still to be specified:** eye height, wall height and thickness, object geometry, treatment of partially visible cells, and the exact visibility-intersection algorithm.

### 9.4 Revised Visibility Acceptance Criteria

The previous occlusion truth table O1–O9 is superseded wherever a manually specified expectation conflicts with geometric visibility.

In particular, O5 is no longer required to return `Visible`.

Its expected result must be derived from the finalized geometric configuration.

The implementation must be tested against a geometric reference model, including:

- Direct and diagonal obstruction.
- Partial visibility around obstacle edges.
- Fully hidden walls and objects.
- Adjacent diagonal visibility.
- Occlusion at map boundaries.
- Determinism and state non-mutation.
- Absence of hidden-state information leakage.

The finalized geometric parameters and visibility algorithm must be fixed before generating experimental datasets.


## 10. State invariants

Validate after initialization and every transition:

1. Player occupies exactly one valid traversable cell in exactly one room, never a wall or door cell.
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

Final held-out combinations, generation policies, episode counts, dataset sizes, evaluation procedures, probes, and behavioral-consistency measurements belong to the dataset/research phase and remain undecided. They do not prevent implementing settled simulator mechanics.

## 12. Genuine remaining decisions and implementation limits

This is the single register of unresolved choices. Resolved historical OPENs are removed; future unspecified event types and hypothetical unknown edge cases are not treated as present blockers.

| ID | Unresolved contract | Impact / decision needed |
|---|---|---|
| U1 | General visibility algorithm | Approved O5 conflicts with the proposed center-ray algorithm (§9.3). Approve a deterministic general rule matching the table, or explicitly revise approved behavior. Visibility acceptance is blocked until then. |
| U2 | `drop(color)` with multiple accessible safes | Multi-safe access is explicitly allowed, but placement of one unique key into several candidate safes is undefined. Specify selection/priority, including mixed empty/full/closed safes. Do not infer this from multi-target open/close. |
| U3 | Safe-cell occupancy and placement compatibility | Define whether the player may occupy/pass through safe cells and which overlaps with walls, doors, other safes, or ground keys are legal. “Traversable” alone does not settle these entity cases. This affects movement, generation, spawn validity and observation layering. |
| U4 | Exact observation representation | Define how multiple ground keys in a cell and keys sharing the player cell are represented, whether/how an open safe reveals its stored key (and closed-safe concealment), and permitted entity attributes. `PLAYER` precedence alone does not specify whether co-located keys are retained in a structured token. Prevent implicit room-ID leakage. Exact model-ready observations depend on this contract. |
| U5 | Concrete deterministic generator and supported optional objects | Choose the seeded algorithm/configuration, obstacle/path distribution and rejection/termination behavior. Clarify whether generated episodes include optional internal doors or additional safes outside `BASE`; the source does not require either. Same-seed reproducibility is settled, but exact layouts are not. |
| U6 | Global gameplay reachability | The source guarantees spawn-to-safes and doorway-to-doorway reachability separately. It does not explicitly connect the safe/spawn component to the `BASE` doorway component. Confirm the intended solvability condition and validate it with real crossing/spawn mechanics; do not silently strengthen the approved generator contract. |
| U7 | Research protocol | Final held-out interactions, split construction, sizes and evaluation procedures remain for the later dataset phase (§11). Not a simulator-core blocker. |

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
- Run all O1–O9 and the additional symmetry/edge/leakage/non-mutation requirements in §9.4 after U1 is resolved.

Cases requiring U2–U6 must receive explicit expected behavior only after those decisions are made; the test suite must not accidentally establish unapproved defaults.

### 13.4 Completion criteria

The simulator is accepted when the original T1–T6 tests, TR1–TR20, approved visibility truth table and edge coverage, initialization/generation constraints, observation non-leakage constraints, and all state invariants pass. Visibility additionally requires a deterministic general algorithm compatible with the approved geometric behavior. Outstanding behavior/encoding/generator contracts in U1–U6 must be settled for a fully executable, reproducible end-to-end specification. Dataset/research acceptance additionally requires U7.

## 14. Consolidation audit record

- Replaced the single-grid description with four independent maps and room-qualified positions.
- Replaced paired independent/unspecified doors with one shared logical door per connection; eliminated obsolete paired-state OPENs.
- Applied all-color R-remote everywhere, removing black-only restrictions and duplicate remote-rule sections.
- Incorporated unique keys, color-parameterized pickup/drop, safe capacity, ground pickup distance, co-located ground keys, and mixed multi-target interactions from Addendum 01.
- Applied Addendum 04 snapshot eligibility, direct-target classification, one-action cost, one-event-per-logical-door constraint, cancellation, no-op behavior, and exact three-subsequent-action timing.
- Replaced overlapping update orders with the authoritative six-phase order; removed generic conflicting-event semantics that do not apply to the sole approved event type.
- Applied later one-valid-neighbor inter-room spawn rules instead of the earlier universal two-neighbor requirement; retained two-sided access wherever both neighbors are valid.
- Corrected the internal-door coordinate example from `move_right` to `move_down`.
- Removed room-ID disclosure OPENs: room identity and recognition signals are hidden by approved decision.
- Replaced cardinal-only visibility text with approved cardinal/diagonal behavior and the full truth table. Kept the center-ray algorithm explicitly proposed and documented its O5 incompatibility instead of silently adopting it.
- Preserved all named T, O and TR tests, scientific aims, split design constraints, leakage concerns, persistence, reproducibility, and clone-independence requirements.
- Removed resolved and catch-all historical OPEN lists. §12 contains concrete remaining behavioral choices and clearly separates later research work.

**End of consolidated specification.**

# Formal Specification — Addendum 05
## Final Implementation Contracts and Stage 1 Readiness

**Project:** PROJECT WESTWORLD — PROJECT 001  
**Status:** Approved design decisions  
**Applies to:** U1–U6 in Section 12 of `spec-v1.md`

---

## 1. U1 — Geometric Visibility and Occlusion

### 1.1 Visibility Model

The environment uses deterministic geometric visibility in a simplified 2.5D world.

Movement, entity placement, and state transitions continue to operate on four independent two-dimensional 10 × 10 grids.

For visibility calculations, grid cells and entities are assigned three-dimensional geometric representations.

The standard geometric scale is:

- Grid cell width: 1 world unit.
- Grid cell length: 1 world unit.
- Player eye height: 1.6 world units.
- Wall height: 2.5 world units.

Walls are opaque volumetric obstacles occupying their designated grid cells.

The player observes the environment from a fixed eye position located horizontally at the center of the player's current cell.

### 1.2 Object Visibility

Keys, doors, and safes have explicit geometric representations.

A geometric target is visible if at least one unobstructed line segment connects the player's eye position to a visible part of that target.

A target is fully occluded if all such sight lines are obstructed by opaque geometry.

Partially visible targets may be observed.

The visibility algorithm must account for the geometric extent of objects rather than examining only their center points.

The simulation does not model illumination, shadows, reflections, refraction, or physiological human vision.

### 1.3 Observation Constraints

Visibility is evaluated only within the existing player-centered 5 × 5 observation window.

Out-of-bounds observation slots remain `WALL`.

A fully occluded in-bounds cell is represented as `UNKNOWN`.

A visible wall is represented as `WALL`.

A wall fully concealed behind another wall is represented as `UNKNOWN`.

No room identity, hidden object attributes, or delayed-event countdowns are exposed through this mechanism.

### 1.4 Determinism and Acceptance

Visibility must:

- Be deterministic.
- Consume no randomness.
- Preserve the complete world state.
- Produce consistent results for identical geometry.
- Distinguish full occlusion from partial visibility.
- Prevent leakage of fully hidden entity contents.

The earlier O1–O9 truth table is no longer authoritative where its manually assigned outcomes conflict with the finalized geometric model.

In particular, O5 is no longer required to return `Visible`.

Expected results must be derived from the fixed geometric reference implementation.

**Required implementation freeze:** Exact wall thickness and placement convention, object bounding geometry, partial-cell visibility semantics, and a deterministic visibility-intersection procedure must be specified and frozen before experimental dataset generation. The chosen procedure must test visibility of target geometry, rather than relying on an arbitrary finite sample of surface points without an accuracy guarantee.

---

## 2. U2 — Deterministic Safe Selection for Dropping

The action `drop(color)` targets exactly one carried key of the specified color.

Unlike `open`, `close`, and `unlock`, a single `drop(color)` action cannot place the same key into multiple safes.

### 2.1 Eligible Safes

A safe is eligible to receive a key when:

1. The player occupies its designated access cell.
2. The safe is open.
3. The safe is empty.

### 2.2 Selection Priority

If multiple eligible safes exist, select the safe with the smallest stable `safe_id`.

Safe identities and their ordering must be deterministic and independent of container iteration order.

The selected key is removed from inventory and placed in that safe.

### 2.3 Ground Fallback

If no eligible open empty safe is available, the key is dropped onto the ground at the player's current room-local position.

This includes situations where accessible safes are closed or full.

Other safe contents remain unchanged.

Every `drop(color)` action consumes exactly one simulation step, including failed attempts.

### 2.4 Invariants

A dropped key must have exactly one resulting location.

The selection procedure must never duplicate or destroy keys.

---

## 3. U3 — Cell Occupancy and Entity Placement

### 3.1 Solid Entities

The following entities occupy non-traversable grid cells:

- Walls.
- Door endpoint representations.
- Safes.

The player cannot occupy these cells.

An open door is traversed using the existing doorway transition rule; the player never stands on its cell.

### 3.2 Placement Exclusion

Walls, doors, and safes must not overlap one another.

Two safes may not occupy the same cell.

Two door endpoint representations may not occupy the same cell.

The map generator must reject placements violating these constraints.

### 3.3 Ground Keys

Ground keys are non-blocking entities.

They may occupy traversable cells.

Multiple keys of different colors may occupy the same traversable cell.

A ground key may share a cell with the player.

Ground keys may not be placed inside wall, door, or safe cells.

Keys stored inside safes are represented through safe contents rather than as independent ground entities.

### 3.4 Movement

Ordinary movement into a valid traversable cell remains permitted regardless of whether ground keys occupy it.

Ground keys do not obstruct movement.

Collision and doorway traversal retain their previously approved behavior.

---

## 4. U4 — Structured Observation Encoding

### 4.1 General Structure

The observation retains the formal structure:

\[
o_t=(LocalView_{5\times5},Inventory)
\]

Each cell has a deterministic structured representation capable of describing all permitted visible contents of that cell.

A cell is not restricted to a single entity token when multiple non-blocking entities occupy it.

### 4.2 Multiple Ground Keys

When multiple ground keys occupy the same visible cell, all geometrically visible keys are represented.

Visible key colors are ordered using a fixed canonical ordering.

For example, the canonical order may be:

`black`, `white`, `gray`

The exact serialized format must preserve this ordering.

### 4.3 Player and Ground Key Co-location

The player may stand on a cell containing one or more ground keys.

The observation must retain both:

- The player's presence.
- Any geometrically visible ground keys occupying the same cell.

Representing the player must not silently erase co-located key information.

### 4.4 Safe Contents

A closed safe does not expose its stored key color through the observation.

When a safe is open, its stored key color is observable only if the stored key is geometrically visible under the approved visibility mechanism.

Opening a safe does not automatically transfer its contents into inventory.

### 4.5 Door and Safe Attributes

Visible doors and safes expose their permitted observable attributes.

Visible door observations include color and open/closed state.

The final encoding must explicitly define whether the lock state is visually distinguishable or can only be inferred from interactions.

Visible safes expose their open/closed state.

### 4.6 No Hidden-State Leakage

Observation serialization must not expose:

- Ground-truth room identifiers.
- Discovery-assigned room identifiers.
- Complete maps.
- Unseen entity states.
- Hidden safe contents.
- Pending delayed-event records.
- Internal countdown values.
- Information about entities in other rooms that is not geometrically observable.

The serialization schema and token vocabulary must be fixed before generating training data.

---

## 5. U5 — Deterministic Structured Map Generation

### 5.1 Generated Object Scope

The initial implementation generates:

- Exactly four separate 10 × 10 room maps.
- Exactly five inter-room logical doors.
- Exactly ten corresponding physical door endpoints.
- Exactly three safes in `BASE`.
- Exactly three keys, one per color.

The initial version does not generate additional internal doors or additional safes outside `BASE`.

The fixed room graph and door colors remain unchanged.

### 5.2 Seeded Generation

All random choices must use a locally controlled pseudorandom generator initialized from the episode seed.

No uncontrolled global random state may influence map generation.

The generation procedure must follow a fixed ordering of operations.

Identical seeds and generation configurations must produce identical initial complete world states.

### 5.3 Constructive Generation

The generator follows this sequence:

1. Initialize the four room grids.
2. Establish the fixed logical-door connection graph.
3. Generate valid door endpoints and orientations.
4. Reserve required doorway access and destination spawn cells.
5. Generate valid positions and access cells for the three Base safes.
6. Establish required traversable connections.
7. Select a valid player starting position.
8. Add additional obstacles only where required connectivity remains intact.
9. Populate the safes with the three uniquely colored keys.
10. Initialize door states, safe states, inventory, simulation time, and pending events.
11. Validate all structural, occupancy, reachability, and state invariants.
12. Accept the generated episode only if validation succeeds.

### 5.4 Obstacle Generation

Additional walls are placed under seed control.

The generator must preserve every required traversable route.

A proposed wall placement that disconnects a required route must be rejected.

The generator may create detours and variable path lengths.

It must not make a required destination permanently unreachable.

### 5.5 Failure and Termination

Generation must use a bounded, deterministic procedure.

Invalid candidates must not cause unbounded retry loops.

If valid generation cannot be completed within the defined bound, generation must terminate with an explicit failure rather than silently accepting an invalid map.

The retry limit, obstacle-density distribution, and specific generation algorithm are implementation parameters that must be recorded and frozen before dataset generation.

---

## 6. U6 — Global Reachability and Solvability

### 6.1 Base Reachability

From the initial player position in `BASE`, the player must be able to reach:

- The designated access position of each of the three safes.
- A valid interaction position for each of the three inter-room doors connected to `BASE`.

This reachability must hold without requiring any key or door unlock.

### 6.2 Intra-Room Connectivity

Within every room, all required inter-room doorway access regions must be mutually reachable through traversable paths.

The structural connectivity test treats the corresponding logical doors as open when evaluating passage availability.

### 6.3 Complete World Solvability

The generated world must admit a valid action sequence that:

1. Begins at the initial player position.
2. Opens the required safes.
3. Collects the necessary keys.
4. Unlocks the required logical doors.
5. Opens those doors as necessary.
6. Successfully reaches each of the four rooms.

The validation must use the actual transition rules, including:

- Movement and collision.
- Shared logical-door states.
- Destination spawn priority.
- Color-based synchronization.
- Automatic relocking.
- Multi-target actions.

Geometric connectivity alone is not sufficient evidence of gameplay solvability.

### 6.4 Solvability Verification

The map generator must validate the required access constraints and use a deterministic reachability or planning check sufficient to establish the required room-access property.

A generated episode that cannot satisfy the global reachability condition is invalid.

---

## 7. Stage 1 Implementation Acceptance

After incorporating this addendum, the Stage 1 simulator must satisfy:

- The original T1–T6 tests.
- The TR1–TR20 transition tests.
- Updated geometric visibility tests.
- Key uniqueness and inventory consistency.
- Safe capacity and deterministic drop targeting.
- Cell occupancy and collision invariants.
- Deterministic initial-state reproduction.
- Structural and gameplay reachability.
- Complete-state cloning independence.
- Observation non-leakage.
- Correct delayed-event timing.

Implementation-specific geometric parameters, serialization details, and generator settings must be recorded in a frozen configuration before experimental data collection.

---

## 8. Superseded and Deferred Requirements

This addendum resolves the behavioral decisions previously identified as U1–U6.

Earlier statements inconsistent with the approved decisions in this addendum are superseded.

The earlier manually specified occlusion expectations are not normative where inconsistent with the finalized geometric visibility model.

The optional internal-door and extra-safe mechanisms are excluded from the initial generated-world configuration.

U7, covering final dataset splits, generation policies, dataset sizes, and scientific evaluation procedures, remains deferred to the appropriate research phase.

No training dataset may be generated until the environment's observation encoding, geometric visibility contract, and map-generator configuration have been frozen.

---

**End of Addendum 05 — Final Implementation Contracts.**