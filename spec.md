# PROJECT WESTWORLD — PROJECT 001

# Formal Specification (`spec.md`)

**Project:** Does a Transformer Learn the World It Predicts?

**Document status:** Draft v2 — Consolidated from independently developed design decisions

**Scope:** Deterministic, partially observable MicroWorld

---

## 1. World Overview

The environment is a deterministic, partially observable, discrete, grid-based world.

The world consists of a 10 × 10 grid containing multiple rooms, walls, doors, keys, safes, and a player.

The player can move through the environment, interact with objects, collect and drop keys, unlock doors, and open or close doors and safes.

The environment contains five classes of transition rules:

1. **R-local:** Movement, collision, and local interactions.
2. **R-possession:** Key pickup, storage, and dropping.
3. **R-compositional:** Color matching between keys and doors.
4. **R-delayed:** Automatic door locking after a three-step delay.
5. **R-remote:** Synchronized opening and closing of unlocked black doors.

The player observes only a limited portion of the world. The complete world state persists independently of the player's observations.

The transition function is deterministic:

\[
s_{t+1}=T(s_t,a_t)
\]

The observation function is:

\[
o_t=O(s_t)
\]

The observation function is non-injective: different complete world states may produce identical observations.

A state must contain all information necessary to determine the next state from the current state and action, without consulting earlier history.

---

## 2. State Space — S

A complete state contains the information described below.

### 2.1 World Geometry

The world has fixed dimensions:

\[
H=W=10
\]

Coordinates use the convention:

\[
(r,c),\quad r,c\in\{0,\ldots,9\}
\]

where:

- `r` is the row index.
- `c` is the column index.
- `(0,0)` is the top-left corner.

Coordinate changes associated with movement:

| Action | Coordinate change |
|---|---|
| `move_up` | \((-1,0)\) |
| `move_down` | \((+1,0)\) |
| `move_left` | \((0,-1)\) |
| `move_right` | \((0,+1)\) |

The static world configuration contains:

- Grid dimensions.
- Wall positions.
- Room layouts.
- Door positions.
- Safe positions and access directions.
- Initial object placements.

Static geometry may be stored separately from the mutable state, provided it remains available to the transition and observation functions.

### 2.2 Player State

The player has:

- `player_position`: current grid coordinates.
- `inventory`: the collection of keys currently carried.

The original Boolean `has_key` representation is replaced by an inventory representation that preserves key colors.

The inventory must support possession of keys of different colors at the same time.

A Boolean alone is insufficient because unlocking depends on the color of an available key.

**OPEN:** The exact representation of individual key identities and duplicate keys of the same color has not yet been finalized.

### 2.3 Keys

Keys have one of three colors:

\[
C=\{\text{black},\text{white},\text{gray}\}
\]

Each key has:

- A color.
- A location status.
- A location reference when applicable.

Possible location statuses are:

- `carried`: inside the player's inventory.
- `on_ground`: present at a grid coordinate.
- `inside_safe`: stored inside a particular safe.

When a key is carried, it has no independent ground position.

When a key is dropped onto the ground, its position becomes the player's current coordinate.

When a key is placed inside a safe, it is associated with that safe's position.

A key cannot simultaneously be carried, lie on the ground, and be stored inside a safe.

The original design used equality between the key's coordinates and the safe's coordinates to indicate that the key was inside the safe. The location status preserves this meaning while avoiding ambiguity between storage and ground placement.

**OPEN:** Whether the world permits multiple keys in one safe, multiple keys in the same ground cell, or duplicate keys of the same color has not yet been decided.

### 2.4 Doors

Each door has:

- A unique identity.
- A grid position.
- A color.
- An open/closed state.
- A locked/unlocked state.
- The two traversable cells it connects.

Door colors are:

\[
C=\{\text{black},\text{white},\text{gray}\}
\]

The open/closed state and locked/unlocked state are represented separately:

- `door_open`
- `door_locked`

The three ordinary valid configurations are:

| Locked | Open | Interpretation |
|---|---|---|
| True | False | Closed and locked |
| False | False | Closed and unlocked |
| False | True | Open and unlocked |

The player cannot occupy a door cell.

A door is modeled as a passage connecting two adjacent traversable cells.

When moving through an open door, the player moves directly from one side to the other without stopping on the door cell.

Map generation must guarantee that both sides of each door are traversable.

**OPEN:** The precise layout constraints for door placement and room connectivity have not yet been fully specified.

### 2.5 Safes

Each safe has:

- A unique identity.
- A grid position.
- An open/closed state.
- A designated access side.

Possible access directions are:

- `up`
- `down`
- `left`
- `right`

The player can interact with a safe only from its designated access side.

Standing behind or beside the safe does not provide access unless that position is its defined access side.

A safe can contain keys.

Opening a safe does not automatically transfer its contents into the player's inventory.

The player must execute a separate `pick_up` action.

### 2.6 Time

The state contains an integer simulation step:

\[
t\in\mathbb{Z}_{\geq0}
\]

Every player action advances time by exactly one step, including unsuccessful actions.

For example, an unsuccessful attempt to move into a wall still advances the simulation clock.

Simulation time is distinct from the success or failure of an action's direct effect.

### 2.7 Pending Events

The state contains a collection of pending delayed events.

Each pending event records:

- `event_type`: the type of effect to execute.
- `target`: the entity affected by the event.
- `countdown`: the remaining number of steps before execution.

For the currently defined delayed rule, the event type is automatic door locking.

Multiple delayed events may exist simultaneously.

Events due on the same step execute in a deterministic, predefined order.

The order of event execution must not depend on randomness or unstable iteration ordering.

Events targeting the same entity are processed sequentially. If their effects conflict, the later executed effect determines the final value of the affected variable.

---

## 3. Action Space — A

The available action names are:

| Action | Purpose |
|---|---|
| `move_up` | Move upward |
| `move_down` | Move downward |
| `move_left` | Move left |
| `move_right` | Move right |
| `open` | Open accessible doors or safes |
| `close` | Close accessible doors or safes |
| `unlock` | Unlock an accessible door |
| `pick_up` | Collect an accessible key |
| `drop` | Drop a carried key |

Every attempted action advances simulation time by one step.

An unsuccessful action may leave the player's position and relevant object states unchanged, but simulation time and pending events continue to progress.

### 3.1 Multiple Accessible Objects

If two safes are simultaneously accessible from the player's current position, a single `open` action opens both.

This is an intentional rule selected for the environment.

**OPEN:** The general targeting behavior for mixed object types, multiple doors, multiple keys, and the `close`, `pick_up`, `drop`, and `unlock` actions requires further specification.

---

## 4. Transition Function — T

The transition function applies a player action and updates the complete world state.

The transition is deterministic.

### 4.1 General Update Ordering

The following ordering has been established:

1. Process the player's attempted action.
2. Apply the action's immediate effects.
3. Apply any immediate remote effects.
4. Cancel pending events invalidated by those state changes.
5. Advance simulation time by one step.
6. Advance pending events that existed before the current action and remain active.
7. Execute events whose countdown reaches zero in deterministic order.
8. Return the resulting complete state.

New delayed events created by the current action do **not** consume one countdown step immediately.

Their countdown starts advancing from the next player action.

Player actions and their immediate remote effects take precedence over delayed events that would otherwise become due during the same step.

This ordering is essential for resolving conflicts between direct actions, remote effects, and automatic locking.

### 4.2 Movement and Collision — R-local

The player can attempt movement in four cardinal directions.

Ordinary movement changes the player's position by one grid cell when the destination is traversable.

Movement fails when the destination is:

- A wall.
- Outside the grid.
- A closed door.

A failed movement leaves the player at the original position.

However, simulation time still advances.

#### Movement Through Doors

Doors are not occupiable cells.

If the adjacent cell contains an open door, the player crosses the doorway directly to the valid traversable cell on the opposite side.

Example:

- Player: `(3,4)`
- Open door: `(4,4)`
- Destination: `(5,4)`

After `move_right`, the player moves to `(5,4)`.

Map generation guarantees that the destination cell is traversable.

A closed door prevents this movement, even if the door has already been unlocked.

Unlocking and opening are separate operations.

### 4.3 Key Pickup — R-possession

The player can pick up a key when the relevant interaction preconditions are satisfied.

For a key inside a safe, successful pickup requires:

1. The player stands at the safe's designated access position.
2. The safe is open.
3. The key is inside that safe.

When pickup succeeds:

- The key is transferred into the player's inventory.
- The key's location status becomes `carried`.
- The key no longer has a ground position.
- The safe remains open.

If the safe is closed, pickup fails.

If the player is not at the correct access position, pickup fails.

An unsuccessful pickup still advances simulation time.

**OPEN:** The precise permitted distance and targeting convention for picking up keys lying on the ground have not yet been fully defined.

### 4.4 Key Dropping — R-possession

The player can execute `drop` only meaningfully when carrying a key.

If the player carries no key, the action has no direct effect on key ownership or location.

Time still advances.

#### Dropping Into an Open Safe

If the player stands at a safe's designated access position and that safe is open:

- The carried key is removed from the inventory.
- The key is placed inside the safe.
- Its location status becomes `inside_safe`.
- Its associated location is the safe.

#### Dropping Near a Closed Safe

If the player stands in front of a closed safe:

- The key is removed from the inventory.
- The key is placed on the ground at the player's current position.
- Its location status becomes `on_ground`.

#### Dropping Elsewhere

At other permitted positions, the key is dropped onto the ground at the player's position.

**OPEN:** Selection of the key to drop when multiple keys are carried has not yet been defined.

---

## 5. Color-Matching Unlocking — R-compositional

### 5.1 Entity Features

Keys and doors share the color attribute:

\[
C=\{\text{black},\text{white},\text{gray}\}
\]

Unlocking is governed by equality between key and door colors.

A successful attempt requires:

- The target door is locked.
- The player is at a permitted interaction position.
- The player's inventory contains at least one key whose color matches the target door.

Formally, the color-matching condition is:

\[
\exists k\in\text{Inventory}:
\text{color}(k)=\text{color}(d)
\]

When all preconditions hold, `unlock` changes:

\[
\text{door_locked}\leftarrow\text{False}
\]

The door does not automatically open.

The key is not consumed.

If the player has no matching key, the door remains locked.

An unsuccessful unlock attempt still advances time.

### 5.2 Persistent Unlocking

Unlocking is persistent unless another explicitly defined world rule changes the lock state.

After a successful `unlock`, the player must execute `open` separately.

If the player closes an unlocked door, it remains unlocked immediately after closing.

However, the automatic delayed-locking rule may subsequently lock it after three steps.

### 5.3 Compositional Generalization

The intended research evaluation includes testing combinations of familiar features that were excluded from training.

For example, gray keys and gray doors may both occur during training, while their successful gray–gray unlocking interaction is withheld.

The model should still encounter gray entities in other contexts.

This distinction is important because compositional generalization should test unseen **combinations of familiar components**, rather than unfamiliar components themselves.

The dataset design must also avoid shortcuts that could lead the model to associate gray with failed unlocking.

The final train/test split construction belongs to the dataset-design phase.

---

## 6. Door Opening and Closing

### 6.1 Opening Doors

An unlocked door can be opened from either side.

A locked door cannot be opened through the ordinary `open` action.

Successful opening changes:

\[
\text{door_open}\leftarrow\text{True}
\]

Opening a door does not consume a key.

### 6.2 Closing Doors

A door can be closed from an accessible position.

Successful closing changes:

\[
\text{door_open}\leftarrow\text{False}
\]

Closing does not immediately change the lock state.

If the door is unlocked when directly closed by the player, closing schedules an automatic locking event with a three-step delay.

### 6.3 Reopening Before Automatic Locking

If a door is reopened before its scheduled automatic locking event executes, that event is canceled.

Opening can cancel the pending locking event whether the opening occurs:

- Directly through the player's `open` action.
- Indirectly through the R-remote rule.

### 6.4 Repeated Closing

Each successful direct closing of an unlocked door creates a new three-step automatic-lock event.

If the player closes a door, reopens it, and closes it again, the original event is canceled and a new three-step countdown begins.

---

## 7. Delayed Rule — R-delayed

### 7.1 Trigger

The trigger is the successful direct closing of an unlocked door by the player.

### 7.2 Delayed Effect

The door automatically locks after three subsequent simulation steps, provided it has remained closed and the pending event has not been canceled.

The scheduled effect is:

\[
\text{door_locked}\leftarrow\text{True}
\]

### 7.3 Countdown Semantics

A newly scheduled event begins with a countdown of three.

The creation step does not decrement the new countdown.

Each subsequent attempted player action advances the countdown by one step.

This includes unsuccessful actions.

The event executes when its countdown reaches zero.

### 7.4 Cancellation

If the affected door opens before the delayed event executes, the pending automatic-lock event is canceled.

The event does not execute later.

### 7.5 Multiple Pending Events

Different doors may have independent pending locking events.

The complete state stores all pending events.

When multiple events become due simultaneously, they execute in a deterministic order.

### 7.6 Direct and Remote Effects

Only a door directly closed by the player schedules a new automatic-lock event.

A door closed indirectly through R-remote does not schedule an automatic-lock event merely because it was remotely closed.

However, opening a door indirectly through R-remote cancels an existing pending locking event for that door.

### 7.7 Same-Step Conflicts

If a door has a pending locking event with one step remaining and a player action causes it to open during that same transition:

1. The player action and immediate remote effects execute first.
2. The pending locking event is canceled.
3. The canceled event does not execute.
4. The door remains open and unlocked.

This rule ensures deterministic resolution of same-step conflicts.

---

## 8. Remote Rule — R-remote

### 8.1 Mechanism

Unlocked black doors have synchronized opening and closing behavior across rooms.

When the player directly opens a black door, other unlocked black doors open as an immediate remote effect.

When the player directly closes a black door, other unlocked black doors close as an immediate remote effect.

### 8.2 Locked-Door Exemption

Locked black doors are excluded from remote synchronization.

Remote synchronization does not unlock them.

The R-remote rule modifies door open/closed states, but does not directly modify door locked/unlocked states.

This preserves the separate color-matching unlock mechanic.

### 8.3 Remote Opening

When a valid direct opening of an unlocked black door occurs:

- Other unlocked black doors are opened.
- Locked black doors remain unchanged.
- Any pending automatic-lock event for a door that opens is canceled.

The player may be unable to observe some of these changes because the affected doors are outside the visible region.

### 8.4 Remote Closing

When a valid direct closing of an unlocked black door occurs:

- Other unlocked black doors are closed.
- Locked black doors remain unchanged.
- The directly closed door schedules a three-step automatic-lock event.
- Remotely closed doors do not schedule new automatic-lock events.

### 8.5 Visibility

Remote effects modify the complete state immediately.

The effects do not automatically become visible to the player.

A remotely modified door becomes observable when the player reaches a position from which the door is visible under the observation function.

### 8.6 Interaction with Delayed Locking

Remote opening can cancel a pending delayed-locking event.

Remote closing does not independently create delayed-locking events.

If remote opening and a pending automatic-lock event would occur during the same player step, immediate remote opening and cancellation are processed before due delayed events.

---

## 9. Observation Space — Ω

The player's observation consists of two components:

\[
o_t=(\text{LocalView}_{5\times5},\text{Inventory})
\]

### 9.1 Local View

The local observation is a fixed-size 5 × 5 grid centered on the player.

It includes the two nearest rows and columns around the player's position in each direction.

Observation categories include:

- `EMPTY`
- `WALL`
- `DOOR`
- `SAFE`
- `KEY`
- `UNKNOWN`

Visible entities expose their observable attributes, including relevant visible door and safe states.

The player does not receive the complete world state.

### 9.2 Inventory Observation

The player's inventory is always observable to the player.

Inventory visibility does not depend on the 5 × 5 local window.

The observation must contain enough information to identify the colors of the keys the player possesses.

### 9.3 Map Boundaries

Cells outside the 10 × 10 world are represented as `WALL` in the local observation.

This keeps the observation shape fixed at 5 × 5, including when the player is near the map boundary.

Outside-world cells are represented as walls for observation purposes; they are not actual cells in the world state.

### 9.4 Unknown Cells

An occluded cell is represented as `UNKNOWN`, not `EMPTY`.

`EMPTY` means the player can observe that the cell is empty.

`UNKNOWN` means the cell's contents are not visible.

These categories must remain distinct.

---

## 10. Observation Function — O

The observation function maps the complete world state to the player's current observation.

\[
O:S\rightarrow\Omega
\]

The function:

1. Locates the player's current position.
2. Extracts the surrounding 5 × 5 local region.
3. Represents cells outside map boundaries as `WALL`.
4. Applies the visibility and occlusion rules.
5. Replaces occluded cells with `UNKNOWN`.
6. Includes the player's inventory information.

### 10.1 Partial Observability

Objects and state changes outside the local 5 × 5 region are not directly visible.

For example, a remote door may open without the player immediately observing it.

The change persists in the complete world state.

When the door subsequently enters a visible, unoccluded region, its current state appears in the observation.

### 10.2 Simplified Occlusion

The environment uses a simplified occlusion mechanism.

A wall blocks visibility of cells directly behind it along the corresponding cardinal direction from the player.

For example:

- Player at `(5,5)`.
- Wall at `(5,6)`.
- Key at `(5,7)`.

The player observes the wall, while the key cell is represented as `UNKNOWN`.

However, a key at `(4,7)` remains visible in this example because it is not directly behind the wall under the selected simplified-occlusion rule.

The same basic principle applies in the four cardinal directions.

For example:

- Player at `(5,5)`.
- Wall at `(4,5)`.
- Cell at `(3,5)`.

The cell `(3,5)` is `UNKNOWN`.

The design intentionally does not implement full geometric line of sight.

**OPEN:** The formal behavior for more complicated diagonal configurations and multiple-wall arrangements still requires a precise, exhaustive rule.

### 10.3 Persistent Hidden State

The observation function does not modify the world.

An opened safe remains open after the player moves out of view.

A remotely opened door remains open unless a subsequent transition changes it.

Pending delayed events continue to exist even when their targets are not visible.

### 10.4 Hidden Information

The following information is not directly exposed as raw variables in the observation:

- The complete map.
- Out-of-view entity states.
- Occluded entity states.
- Pending delayed-event records.
- Internal countdown values.
- The complete state of objects outside the observation window.

The player's own inventory is observable.

---

## 11. Determinism and State Invariants

### 11.1 Deterministic Transitions

For identical valid states and identical actions, the transition function must produce identical next states.

\[
T(s,a)=T(s,a)
\]

No transition rule may depend on uncontrolled randomness.

### 11.2 Key Ownership Consistency

A key must not simultaneously be:

- Carried by the player.
- On the ground.
- Stored inside a safe.

### 11.3 Door State Consistency

A door's open/closed state is distinct from its locked/unlocked state.

Ordinary successful `open` requires an unlocked door.

Ordinary `close` does not immediately lock an unlocked door.

Automatic locking is handled by the delayed-event mechanism.

### 11.4 Movement Consistency

The player cannot:

- Occupy a wall.
- Occupy a door cell.
- Move beyond map boundaries.
- Pass through a closed door.

Door placement guarantees valid traversable cells on both sides.

### 11.5 Delayed-Event Consistency

New events do not decrement on the step in which they are created.

Opening a door cancels its pending automatic-lock event.

Multiple events execute in a stable order.

An unsuccessful player action still advances simulation time.

### 11.6 Remote-Effect Consistency

Remote opening and closing affect only eligible unlocked black doors.

Remote effects do not themselves unlock doors.

Remote closing does not create new automatic-lock events.

Remote opening may cancel pending automatic-lock events.

---

## 12. Initial Compositional Evaluation Plan

The environment supports testing whether a Transformer can generalize a learned equality rule to a held-out combination.

The intended color set is:

\[
\{\text{black},\text{white},\text{gray}\}
\]

A candidate held-out combination is:

- Gray key interacting with a gray door.

Training data should contain gray keys and gray doors in other combinations.

Training should also contain successful and unsuccessful unlock interactions.

The goal is to distinguish learning a general color-matching relationship from memorizing observed outcomes.

### 12.1 Data Leakage Prevention

If a combination is reserved for compositional evaluation, its relevant interaction must not enter the training data.

The preferred design is to generate training episodes under constraints that prevent the reserved interaction from occurring.

Removing individual interactions from the middle of otherwise continuous trajectories is not the preferred approach because it can disrupt temporal continuity.

### 12.2 Potential Shortcut

A possible failure mode is that the model learns:

> Interactions involving gray objects fail.

Rather than the intended general rule:

> Matching colors permit successful unlocking.

This shortcut risk must be considered when designing the final compositional split and interpreting results.

### 12.3 Evaluation Limitations

Successful prediction of an unseen combination is evidence compatible with compositional generalization.

It is not, by itself, proof that the model has learned a coherent or causally used internal world model.

The complete experimental evaluation must consider additional behavioral-consistency and hidden-state measurements.

**OPEN:** Exact episode-generation constraints, final held-out combinations, dataset sizes, and evaluation procedures belong to later project phases.

---

## 13. Remaining Open Design Decisions

The following details have not yet been fully specified through independent design decisions.

### 13.1 Object Identity and Inventory

- Whether multiple keys of the same color can coexist.
- How individual keys are identified.
- Which key is dropped when multiple keys are carried.
- Whether one safe can contain multiple keys.

### 13.2 Action Targeting

- How `unlock` selects among multiple accessible doors.
- Whether `close` applies to every accessible safe or door.
- How mixed accessible objects are handled by `open`.
- How `pick_up` selects among multiple accessible keys.
- How `drop` selects the key being dropped.

### 13.3 Ground-Key Interaction

- The exact valid position for picking up a key on the ground.
- Whether pickup requires standing on the same cell or an adjacent cell.
- Whether ground cells may contain multiple objects.

### 13.4 Map Generation

- Exact room-generation rules.
- Door placement constraints beyond requiring traversable cells on both sides.
- Initial key, door, and safe configurations.
- Required reachability conditions.
- Seeded initialization rules and deterministic layout generation.

### 13.5 Observation Geometry

- Exhaustive formal definition of simplified occlusion.
- Behavior with multiple aligned or diagonal walls.
- Exact representation of multiple visible entities in one cell.

### 13.6 Remote and Delayed Edge Cases

- Whether remote synchronization may modify doors whose open/closed state already matches the requested value.
- Detailed targeting behavior when multiple accessible black doors are opened or closed in one action.
- Whether simultaneous multi-target actions schedule separate delayed events for every directly targeted door.
- Any additional impossible-state or event-conflict cases discovered during testing.

These items must be resolved before treating the document as a fully executable formal specification.

---

## 14. Required Validation Before Implementation Completion

The world implementation must eventually support tests corresponding to the project's Phase 1 requirements.

### T1 — Deterministic Reproduction

The same seed and action sequence must reproduce identical observations and an identical final state hash.

### T2 — Wall Collision

Attempting to move into a wall must not change the player's position.

Simulation time must still advance.

### T3 — Compositional Rule Truth Table

Color-matching behavior must be checked across the complete combination table for the three colors.

The tests must distinguish matching and nonmatching pairs, including relevant interaction preconditions.

### T4 — Delayed Event Timing

Automatic locking must occur after exactly three subsequent simulation steps.

The tests must also cover event cancellation and countdown behavior following unsuccessful actions.

### T5 — Remote Hidden State Changes

A remote action must change the complete state of an affected door without exposing that change in the current local observation when the door is outside the visible region.

The new state must become observable when the player can see the door.

### T6 — State Clone Independence

Cloning a world state and subsequently modifying one copy must not mutate the other copy.

---

## 15. Specification Status

The primary world mechanics and all five required rule classes have been independently selected and discussed.

The current draft specifies:

- A 10 × 10 partially observable grid world.
- Walls, doors, keys, safes, and a player.
- Four-directional movement.
- Door collision and direct crossing.
- Key possession and storage.
- Three-color compositional unlocking.
- Persistent unlocking followed by delayed automatic relocking.
- Synchronized remote behavior for unlocked black doors.
- A fixed 5 × 5 local observation with simplified occlusion.
- Inventory visibility.
- Deterministic time progression and delayed-event processing.

The specification remains a **draft** because the open decisions listed in Section 13 must be resolved before independent implementation can reproduce the intended world without inventing additional rules.

**End of Formal Specification — Draft v2.**

# Formal Specification — Addendum 01
## Inventory, Key Interactions, and Multi-Target Actions

**Project:** PROJECT WESTWORLD — PROJECT 001

**Status:** Approved design decisions to incorporate into `spec.md` Draft v2.

### 1. Key Uniqueness and Inventory

The world contains exactly three keys, one of each color:

- Black
- White
- Gray

No two keys share the same color. Consequently, key color uniquely identifies a key.

The player's inventory stores the identities or colors of currently possessed keys, rather than a single Boolean `has_key` flag.

The player may possess multiple keys of different colors simultaneously.

A key can exist in exactly one location at a time: carried by the player, lying on the ground, or stored inside a safe.

### 2. Safe Capacity

Each safe has a maximum capacity of one key.

If a safe already contains a key, another key cannot be placed inside it.

When a player drops a key while standing at the designated access position of an open but full safe:

- The selected key is removed from the player's inventory.
- The key is placed on the ground at the player's current position.
- The contents of the safe remain unchanged.

This operation consumes one simulation step.

### 3. Targeted Key Actions

The key-related actions are parameterized by key color:

- `pick_up(color)`
- `drop(color)`

The specified color uniquely identifies the target key.

#### 3.1 Picking Up Keys from the Ground

The player may pick up a key from:

- The player's current cell.
- Any of the four cardinally adjacent cells.

Diagonal cells are not within pickup range.

For a ground key at position \((r_k,c_k)\) and player at position \((r_p,c_p)\), the spatial pickup condition is:

\[
|r_p-r_k|+|c_p-c_k|\leq1
\]

If the specified key satisfies the relevant pickup preconditions, it is transferred to the player's inventory.

If the key is outside the permitted pickup range, the pickup attempt fails, but simulation time still advances.

#### 3.2 Multiple Keys in One Cell

Multiple keys of different colors may occupy the same ground cell.

Executing `pick_up(color)` affects only the key with the specified color.

All other keys remain in their current locations.

#### 3.3 Dropping a Specific Key

The player chooses which key to drop using `drop(color)`.

If the specified key is not in the player's inventory, the drop attempt fails without modifying key ownership or location.

Simulation time still advances.

If the key is available, the previously established safe-storage and ground-dropping rules apply.

### 4. Multi-Target `open` Action

The `open` action applies to all accessible entities that satisfy their individual opening preconditions.

This includes both doors and safes.

For example, if the player can simultaneously access an unlocked closed door and a closed safe, one `open` action opens both.

Similarly, if two safes are accessible, both are opened by a single `open` action.

Failure to open one accessible entity does not prevent other eligible entities from opening.

Regardless of the number of entities affected, the action advances simulation time by exactly one step.

#### 4.1 Multi-Target Opening and R-remote

If the player directly opens one or more eligible black doors, the R-remote rule also opens all other unlocked black doors.

Locked black doors are excluded.

For example, if doors A and B are directly accessible and unlocked, and door C is an unlocked black door elsewhere, a single `open` action may open all three doors.

The entire transition consumes one simulation step.

Pending automatic-locking events are canceled for doors opened either directly or remotely, according to the existing delayed-event cancellation rule.

### 5. Multi-Target `close` Action

The `close` action applies to all accessible entities that satisfy their individual closing preconditions.

If an accessible door and safe are both open, one `close` action closes both.

If multiple eligible entities are accessible, they are all processed in the same transition.

The action advances simulation time by exactly one step.

#### 5.1 Multi-Target Closing and R-remote

If one or more black doors are directly closed, the R-remote rule closes all other unlocked black doors.

Locked black doors remain unaffected.

Only doors directly and successfully closed by the player's action schedule new automatic-locking events.

Doors closed solely through R-remote do not schedule new delayed-locking events.

Each directly closed unlocked door receives its own three-step automatic-locking event.

### 6. Multi-Target `unlock` Action

The `unlock` action applies to all accessible locked doors for which the player possesses a matching-color key.

For each eligible door, unlocking succeeds if:

- The door is locked.
- The player is positioned at one of its valid interaction cells.
- The player's inventory contains the key matching the door's color.

A single `unlock` action may unlock multiple doors of different colors.

For example, if the player can access a locked black door and a locked white door while carrying black and white keys, both are unlocked by the same action.

If the player possesses only the black key, the black door is unlocked while the white door remains locked.

Unlocking does not automatically open doors.

Keys are not consumed.

The entire multi-target action consumes exactly one simulation step.

### 7. Door Interaction Geometry

Each door connects exactly two traversable cells on opposite sides.

The player may interact with a door only while occupying one of those two connected cells.

This restriction applies to:

- `open`
- `close`
- `unlock`

Being adjacent to a door from an unrelated side does not grant interaction access.

The two connected cells must be valid and traversable by construction.

### 8. Deterministic Multi-Target Transitions

Multi-target actions are processed as a single simulation step, regardless of how many entities are affected.

All eligible direct targets are determined according to the current world state and the action's preconditions.

The transition must produce deterministic results for identical states and actions.

Immediate remote effects and delayed-event cancellation follow the previously established transition ordering.

Action failures on individual targets do not prevent successful effects on other eligible targets.

### 9. Remaining Scope

This addendum resolves the previously identified ambiguities concerning:

- Duplicate keys and key identity.
- Safe capacity.
- Selecting keys for pickup and dropping.
- Ground-key pickup range.
- Multiple keys occupying the same cell.
- Multi-target opening and closing.
- Multi-target unlocking.
- Door interaction geometry.
- Interaction of multi-target actions with R-remote and R-delayed.

The following areas remain to be finalized separately:

- Map and room generation.
- Initial world configuration and seeded reproducibility.
- Exhaustive formal occlusion rules.
- Remaining edge cases involving multiple interacting world effects.

**End of Addendum 01.**

# Formal Specification — Addendum 02
## Map Generation, World Initialization, and Inter-Room Transitions

**Project:** PROJECT WESTWORLD — PROJECT 001

**Status:** Consolidated design decisions for incorporation into `spec.md`

---

## 1. World Structure

The world consists of four separate 10 × 10 grid maps:

1. `BASE`
2. `WHITE_ROOM`
3. `BLACK_ROOM`
4. `GRAY_ROOM`

Each room has its own local coordinate system:

\[
(r,c),\quad r,c\in\{0,\ldots,9\}
\]

The four rooms are separate maps, rather than regions of one larger grid.

The player occupies exactly one room at a time.

The complete player position must therefore include the current room identifier and the local grid coordinates:

\[
p=(room\_id,r,c)
\]

All rooms and their persistent contents belong to the same complete world state.

Moving between rooms does not reset the state of the room being left.

### 1.1 Fixed Room Connectivity

The room connectivity graph remains fixed across all generated episodes.

The following bidirectional connections exist:

| Room A | Room B | Door color |
|---|---|---|
| `BASE` | `WHITE_ROOM` | White |
| `BASE` | `BLACK_ROOM` | Black |
| `BASE` | `GRAY_ROOM` | Gray |
| `WHITE_ROOM` | `GRAY_ROOM` | Gray |
| `BLACK_ROOM` | `GRAY_ROOM` | Gray |

There is no direct connection between `WHITE_ROOM` and `BLACK_ROOM`.

Each connection has corresponding door locations in its two endpoint rooms.

The door positions on opposite sides of a connection are generated independently and do not need to share the same local coordinates.

The room connectivity graph and the colors assigned to connections remain fixed across seeds.

---

## 2. Inter-Room Doors

### 2.1 Door Placement

For every room connection, the map generator places its corresponding door locations in the connected rooms.

Door positions are generated using a deterministic, seed-controlled random process.

Consequently, a door connecting `BASE` and `WHITE_ROOM` may occupy different local coordinates in each of the two maps.

The placement of a door must satisfy the map's validity and spawn constraints.

### 2.2 Door Orientation

Each inter-room door has an orientation determining its relevant neighboring cells.

Two orientation cases are supported:

- **Horizontal:** The neighboring cells to consider are left and right.
- **Vertical:** The neighboring cells to consider are up and down.

The direction used for spawn selection is determined by the destination door's orientation and valid neighboring cells.

### 2.3 Spawn Selection

After the player successfully crosses an inter-room door, the player appears in the destination room at a valid cell adjacent to the corresponding destination door.

The spawn location is selected deterministically.

For a horizontal door:

- If both left and right cells are valid, select the right cell.
- If only the left cell is valid, select the left cell.
- If only the right cell is valid, select the right cell.

For a vertical door:

- If both upper and lower cells are valid, select the upper cell.
- If only the upper cell is valid, select the upper cell.
- If only the lower cell is valid, select the lower cell.

A valid spawn cell must:

- Be inside the destination map.
- Be traversable.
- Not contain a wall.
- Not be a door cell.

The player never spawns outside the map or inside a wall.

### 2.4 Spawn Validation

Every inter-room door must provide at least one valid adjacent spawn cell along its defined orientation.

If no valid spawn cell exists, the map configuration is rejected.

This validity condition applies even when a door is placed at a map boundary or corner.

### 2.5 Crossing Between Rooms

When the player successfully traverses an open inter-room door:

1. The source connection is identified.
2. The destination room is determined from the fixed connectivity graph.
3. The corresponding destination door is located.
4. The destination spawn cell is selected using the orientation-based priority rule.
5. The player's room identifier and local coordinates are updated.

The crossing constitutes one movement action and consumes exactly one simulation step.

The player does not occupy a door cell during the transition.

Door locking and opening requirements remain applicable: a closed door cannot be traversed.

**OPEN:** The exact state representation of the paired doors, including whether their lock/open states are shared or independent, remains to be finalized.

---

## 3. Episode Initialization

Each episode begins from a newly initialized world state generated using a supplied seed.

The initial configuration is reproducible.

The same seed and generation configuration must produce identical initial room layouts, object placements, player location, and entity states.

### 3.1 Player Spawn

The player always begins an episode in `BASE`.

The initial player coordinates are selected randomly using the supplied seed.

The starting cell must:

- Be within `BASE`.
- Be traversable.
- Not contain a wall.
- Not be a door cell.
- Permit access to the three required safes.

The player initially possesses no keys.

### 3.2 Initial Door States

All doors initially satisfy:

- `is_open = False`
- `is_locked = True`

This applies to white, black, and gray doors across all four room maps.

Initial door states do not vary randomly with the seed.

### 3.3 Initial Keys

Exactly three keys exist in the world:

- One black key.
- One white key.
- One gray key.

All three keys begin inside safes located in `BASE`.

No key initially lies on the ground or is carried by the player.

### 3.4 Initial Safes

`BASE` contains exactly three safes.

Each safe initially holds exactly one key.

The three safes collectively contain the black, white, and gray keys.

Each safe has a maximum capacity of one key.

All three safes initially satisfy:

`is_open = False`

The positions of the safes are generated using the supplied seed.

Each safe must have a valid access position.

### 3.5 Initial Access to Keys

The player must open a safe before collecting the key stored inside it.

Opening the safe and collecting the key require separate actions:

1. `open`
2. `pick_up(color)`

The map generator must ensure that all three safes can be accessed from the player's initial position in `BASE` without first obtaining any key.

### 3.6 Initial Time and Events

The simulation begins at time step zero.

No automatic-locking event is initially pending.

**OPEN:** Any future non-door delayed-event types require explicit initialization rules.

---

## 4. Structured Map Generation

The environment uses structured, seed-controlled map generation rather than unrestricted random wall placement.

The generation process follows these conceptual stages:

1. Establish the fixed four-room connectivity graph.
2. Generate door positions and orientations consistent with the required connections.
3. Establish valid traversable routes between required connection points.
4. Position the three safes in `BASE` with valid access cells.
5. Establish reachability from the initial player position to all three safes.
6. Add additional walls and obstacles in a seed-controlled manner.
7. Validate all required connectivity, interaction, and spawn constraints.
8. Accept only valid maps.

The exact algorithm implementing these stages is not yet fixed.

### 4.1 Seed-Controlled Variation

Changing the seed may change:

- Door positions.
- Safe positions in `BASE`.
- Wall positions.
- Internal traversable paths.
- The player's initial coordinates.

Changing the seed must not change:

- The number of rooms.
- The dimensions of each room.
- The room connectivity graph.
- The assigned colors of room connections.
- The number and colors of keys.
- The number and initial contents of safes in `BASE`.
- The initial locked and closed state of every door.
- The fundamental transition rules.

A repeated seed and generation configuration must reproduce the same world initialization.

### 4.2 Reachability in BASE

The map generator must guarantee that the player can reach the interaction positions of all three safes from the initial spawn location.

This must be possible without possessing any keys or unlocking any doors.

Additional walls may create obstacles and longer routes, but may not disconnect all valid routes to a required safe.

A configuration failing this requirement is invalid.

### 4.3 Inter-Door Reachability

Within each room, the traversable regions associated with its inter-room doors must remain mutually reachable.

For example, inside `WHITE_ROOM`, there must be at least one traversable path from the doorway connected to `BASE` to the doorway connected to `GRAY_ROOM`.

Walls may obstruct direct routes and require detours.

However, no valid map may make the required connection completely unreachable.

The connectivity check treats the relevant doors as open when testing structural reachability, independently of their initial locked states.

### 4.4 Room Connectivity versus Geometric Reachability

Logical connectivity and geometric reachability are distinct:

- **Logical connectivity** specifies which rooms are connected by doors.
- **Geometric reachability** specifies whether the player can navigate between required locations within a room.

The generator must preserve both.

A logically connected room graph is insufficient if internal walls make the corresponding doorways unreachable.

### 4.5 Rejection of Invalid Configurations

A generated map must be rejected if it violates any required condition, including:

- An invalid player spawn.
- A door with no valid destination spawn cell.
- An inaccessible safe in `BASE`.
- A disconnected required route between doorways.
- An overlapping or invalid object placement that violates the state invariants.
- A door or object placement incompatible with its interaction rules.

All generation, validation, and regeneration must be deterministic with respect to the supplied seed.

---

## 5. Persistent Multi-Room State

The complete world state includes the current conditions of all four rooms, even though the player occupies only one room at a time.

For example:

- A safe opened in `BASE` remains open after the player enters `BLACK_ROOM`.
- A dropped key remains at its location after the player leaves its room.
- Door states remain persistent across room transitions.
- Delayed events continue progressing while their targets are outside the current room.
- Remote effects may modify doors in rooms other than the player's current room.

The observation function reveals only the player's current local region and inventory.

Objects in other rooms remain hidden unless their effects later become observable through the permitted observation mechanism.

---

## 6. Observation Across Rooms

The observation retains the previously selected structure:

\[
o_t=(\text{LocalView}_{5\times5},\text{Inventory})
\]

The local 5 × 5 view is extracted from the player's current room.

The observation does not directly expose the complete layouts or states of the other three rooms.

The previously established rules remain applicable:

- Out-of-bounds cells are observed as `WALL`.
- Occluded cells are observed as `UNKNOWN`.
- Inventory information is always available.
- Hidden state changes persist.
- The local view retains fixed dimensions.

**OPEN:** Whether the observation explicitly includes a room identifier remains to be decided.

---

## 7. Dataset Split Considerations

The primary compositional generalization test should isolate novelty in entity-feature combinations from novelty in map geometry.

### 7.1 Training Data — `D_train`

Training episodes are generated from an assigned set of seed-controlled layouts and permitted color interactions.

The training data must exclude combinations reserved for compositional evaluation.

### 7.2 In-Distribution Evaluation — `D_id`

In-distribution evaluation uses held-out episodes from the familiar training distribution.

The evaluation episodes must not duplicate training trajectories.

### 7.3 Compositional Evaluation — `D_comp`

The compositional evaluation uses familiar layouts while introducing feature combinations deliberately excluded from training.

For example, the model may have observed gray keys and gray doors separately without observing their successful gray–gray unlock interaction.

The objective is to test generalization to an unseen combination of familiar features while minimizing simultaneous changes to map geometry.

### 7.4 Layout Generalization — `D_layout`

Layout generalization is a separate, optional evaluation.

It uses previously unseen layouts generated from different seeds while retaining familiar rule combinations.

This allows spatial generalization to be evaluated separately from compositional generalization.

### 7.5 Split Integrity

Training and evaluation construction must prevent leakage of held-out feature combinations into training data.

Seed assignments, layout selection, episode generation, and split membership must be reproducible.

The exact split-generation procedure will be specified during the dataset-design phase.

---

## 8. Outstanding Design Questions

The following decisions remain open:

1. Whether paired door representations in different rooms share lock/open state or have independent state.
2. Exact handling of door interaction and movement at boundary positions.
3. Exact deterministic generation algorithm and validity checks.
4. Exact formal definition of simplified occlusion for diagonal and multi-wall cases.
5. Whether the room identifier is explicitly exposed in observations.
6. Any remaining edge cases uncovered when translating the specification into executable transition tests.

These decisions must be settled before the world simulator can be considered fully specified.

---

**End of Addendum 02 — Map Generation and World Initialization.**

R-remote — Color-Based Door Synchronization: Successfully opening or closing a door propagates the same open/close state change to all other unlocked logical doors of the same color, regardless of which room they are located in. Locked doors are excluded. Remote opening cancels pending automatic-lock events for affected doors, while remote closing does not schedule new automatic-lock events.

### Room Identity and Partial Observability

The simulator maintains a persistent, ground-truth room identifier for each of the four rooms. The player's complete state includes the identifier of the room currently occupied.

However, the observation function does not expose the ground-truth room identifier or provide an automatically assigned discovery-based room identifier.

The Transformer receives local observations and action history without explicit room identity labels.

Room recognition, identification of previously visited rooms, and inference of connections between rooms are intended to emerge from the model's learned representations rather than from hand-coded room-identification information.

The simulator retains ground-truth room identifiers for evaluation purposes, including potential hidden-state probing and behavioral-consistency tests.

A return to a previously visited room does not generate an explicit room-recognition signal in the observation.

# Formal Specification — Addendum 03
## Observation, Visibility, and Occlusion

**Project:** PROJECT WESTWORLD — PROJECT 001

**Status:** Approved visibility behavior with a proposed deterministic implementation.

---

## 1. Observation Structure

The player receives a fixed-size, egocentric observation centered on its current position.

The observation consists of:

\[
o_t = (\text{LocalView}_{5 \times 5}, \text{Inventory})
\]

The local view covers offsets from −2 to +2 along both grid axes.

The simulator maintains the complete world state, but the observation exposes only information permitted by the visibility rules.

The observation does not include:

- The ground-truth room identifier.
- The complete room layout.
- Objects outside the local observation window.
- Hidden objects or walls behind occluding walls.
- Pending automatic-lock events or their countdown values.
- The current states of doors in other rooms unless independently observable through the local view.

Room recognition and inference of persistent room identity are intended to be learned from observation and action history.

---

## 2. Cell Visibility States

Every position in the local 5 × 5 observation must be represented by an appropriate observation token.

Relevant tokens include:

- `PLAYER`: The player's current position.
- `EMPTY`: A visible traversable cell containing no observable entity.
- `WALL`: A visible wall or an out-of-bounds position.
- `UNKNOWN`: An in-bounds cell whose contents are hidden by occlusion.
- Entity-specific tokens for visible doors, safes, keys, or other observable objects.

`UNKNOWN` and `EMPTY` must remain distinct.

A cell's underlying contents must not be revealed when that cell is occluded.

In particular, an occluded wall must be represented as `UNKNOWN`, not `WALL`.

---

## 3. Visibility Rules

### 3.1 Local Observation Boundary

Only cells within the player-centered 5 × 5 observation window are candidates for visibility.

Cells outside the current room's map boundaries are represented as `WALL`.

The observation dimensions never change near map edges.

### 3.2 First Visible Wall

A wall is visible when no other wall blocks the line of sight between the player and that wall.

The first wall along a viewing direction is observable.

The contents of cells behind that wall are hidden if their lines of sight are blocked.

### 3.3 Occluded Walls

Walls do not receive special visibility privileges.

If one wall blocks the line of sight to another wall, the second wall is represented as `UNKNOWN`.

The simulator must not leak the existence or position of hidden walls through the observation.

### 3.4 Direct Occlusion

A wall blocks visibility to cells located directly behind it along a horizontal or vertical line of sight.

For example, with the player at `(5,5)` and a wall at `(5,6)`, cell `(5,7)` is `UNKNOWN`, regardless of its contents.

If `(5,6)` is empty and `(5,7)` contains a wall, the wall at `(5,7)` is visible.

### 3.5 Diagonal Occlusion

Walls may also block diagonal lines of sight.

For example, with the player at `(5,5)`, a wall at `(4,6)` blocks visibility to `(3,7)`.

Occlusion must therefore be evaluated geometrically rather than exclusively along horizontal and vertical grid directions.

### 3.6 Diagonally Adjacent Cells

A diagonally adjacent cell remains visible even when the two cardinally adjacent cells forming the corner contain walls.

For example:

- Player: `(5,5)`
- Wall: `(4,5)`
- Wall: `(5,6)`
- Target: `(4,6)`

The target remains visible.

The model does not treat the mere touching of a wall corner as sufficient to block visibility.

### 3.7 Walls Outside the Viewing Path

A wall that does not intersect the interior of a target's viewing path must not block that target.

For example:

- Player: `(5,5)`
- Wall: `(4,6)`
- Target: `(5,7)`

The target remains visible.

---

## 4. Proposed Deterministic Line-of-Sight Algorithm

The following algorithm is proposed to implement the approved visibility behavior.

**Implementation status:** Proposed; subject to validation against the required truth table and edge-case tests.

### 4.1 Geometric Representation

Treat each grid cell as a unit square.

The player's viewing origin is the center of the player's cell.

For each candidate target cell inside the 5 × 5 observation window, construct a straight line segment from the player's cell center to the target cell center.

### 4.2 Blocking Criterion

A target is occluded if and only if the open line segment between the player center and the target center passes through the **interior** of at least one intermediate wall cell.

An intermediate wall cell is one that is neither the player's cell nor the target cell.

The following do not independently cause occlusion:

- Contact with only a wall corner.
- Contact with only a wall boundary.
- A wall outside the line segment's path.

The target cell's own wall status does not block observation of that target.

### 4.3 Visibility Precedence

For each local observation position:

1. If the position is outside the room boundaries, return `WALL`.
2. If the position is the player's own cell, return `PLAYER`.
3. Determine whether an intermediate wall occludes the position.
4. If occluded, return `UNKNOWN`.
5. Otherwise, return the observable contents of the position.

This ordering ensures that visibility is evaluated before revealing in-bounds cell contents.

### 4.4 Determinism

Visibility computation must be fully deterministic.

The same complete world state and player position must always produce the same local observation.

Visibility must not consume random numbers or mutate the world state.

---

## 5. Required Occlusion Truth Table

The following cases are required validation tests.

All coordinates are given as `(row, column)`.

Unless otherwise specified, unspecified cells are traversable and contain no walls.

| Test | Player | Intermediate walls | Target | Expected result |
|---|---|---|---|---|
| O1 | (5,5) | (5,6) | (5,6) | `WALL` |
| O2 | (5,5) | (5,6) | (5,7) | `UNKNOWN` |
| O3 | (5,5) | None | (5,7), containing a wall | `WALL` |
| O4 | (5,5) | (5,6), (5,7) | (5,7) | `UNKNOWN` |
| O5 | (5,5) | (5,6) | (4,7) | Visible |
| O6 | (5,5) | (4,6), (5,6) | (4,7) | `UNKNOWN` |
| O7 | (5,5) | (4,6) | (3,7) | `UNKNOWN` |
| O8 | (5,5) | (4,5), (5,6) | (4,6) | Visible |
| O9 | (5,5) | (4,6) | (5,7) | Visible |

For tests with an expected result of `Visible`, the observation must expose the target's actual observable contents rather than `UNKNOWN`.

### 5.1 Additional Validation Requirements

The visibility implementation should also be tested for:

- All four cardinal directions.
- All four diagonal quadrants.
- Player positions at map edges and corners.
- Multiple intervening walls.
- Walls touching viewing rays only at corners.
- Walls touching viewing rays only along boundaries.
- Symmetry under horizontal and vertical reflection, where applicable.
- Reproducibility across repeated evaluations.
- Non-mutation of the simulator's complete state.

### 5.2 Information Leakage Constraint

An occluded cell must reveal no information about its underlying entity through its local observation token.

For example, replacing an unseen key with an unseen wall must not alter the corresponding `UNKNOWN` token, provided the replacement does not alter visibility of other cells.

The observation function must not consult ground-truth entity types to decide how to represent an already-occluded cell.

---

## 6. Relationship to the Research Objective

Occlusion creates partial observability by preventing the player from directly accessing the complete state of the current room.

The Transformer must rely on observation and action history to infer information that is no longer directly visible.

This supports investigation of:

- Persistence of previously observed objects.
- Inference of hidden spatial structure.
- Tracking of changes outside the current view.
- Recognition of previously visited locations.
- Consistency of inferred world state across actions and room transitions.

The simulator's complete state remains available to the evaluation system, but must not be exposed through the model's ordinary observation stream.

---

## 7. Implementation Acceptance Criteria

The Occlusion component is accepted only when:

1. All required truth-table tests pass.
2. Visibility is deterministic.
3. Hidden cells do not reveal their underlying contents.
4. Out-of-bounds positions are represented consistently.
5. The local observation remains exactly 5 × 5.
6. Visibility computation does not modify the world state.
7. The implementation is consistent with the chosen geometric blocking criterion.

**End of Addendum 03 — Observation, Visibility, and Occlusion.**

# Formal Specification — Addendum 04
## Door Synchronization, Transition Semantics, and State Invariants

**Project:** PROJECT WESTWORLD — PROJECT 001  
**Status:** Approved design decisions  
**Scope:** Multi-room doors, color-based synchronization, multi-target actions, delayed relocking, transition ordering, and state invariants.

---

## 1. Logical Doors and Physical Door Representations

Each inter-room connection is represented by exactly one logical door.

A logical door connecting two rooms has two physical representations: one in each connected room.

Both representations reference the same logical door identifier (`door_id`) and therefore share the same state.

Each logical door contains at least:

- `door_id`
- `color`
- `is_open`
- `is_locked`
- `endpoint_A`: room identifier, local position, and orientation
- `endpoint_B`: room identifier, local position, and orientation

The two physical representations are not independent doors.

Unlocking, opening, closing, or automatically relocking a logical door changes its shared state, and the change is reflected at both endpoints.

Each logical door may have at most one pending automatic-relock event.

Internal doors, if present, have the same locking and color-synchronization rules but do not perform inter-room transitions.

---

## 2. Inter-Room Movement

The player traverses an inter-room door using an ordinary movement action.

No separate `enter_door` action is required.

### 2.1 Crossing Preconditions

An inter-room transition occurs when:

1. The player occupies a valid traversable cell adjacent to one endpoint of an inter-room door.
2. The selected movement action points toward that endpoint's door cell.
3. The logical door is open and unlocked.
4. The destination endpoint has a valid spawn cell.

The door may be approached from either of its two valid sides along its orientation.

### 2.2 Crossing Effects

A successful crossing:

1. Identifies the logical door.
2. Identifies the opposite endpoint.
3. Selects the destination spawn cell.
4. Updates the player's current room and local position.
5. Consumes exactly one simulation step.

The player never occupies the door cell itself.

### 2.3 Destination Spawn Priority

For a horizontally oriented destination door:

1. Prefer the cell immediately to the right.
2. Otherwise, use the cell immediately to the left.

For a vertically oriented destination door:

1. Prefer the cell immediately above.
2. Otherwise, use the cell immediately below.

Only valid traversable cells are eligible.

The destination spawn rule is independent of the direction from which the player entered the source door.

If neither candidate is valid, the generated map is invalid.

### 2.4 Blocked Crossing

If the target door is closed or locked, the crossing fails.

The player remains in the current room and position.

The attempted movement still consumes one simulation step, allowing pending delayed events to advance.

---

## 3. Generalized R-Remote: Color-Based Synchronization

The remote synchronization rule applies to **all three door colors**:

- Black
- White
- Gray

It is not restricted to black doors.

### 3.1 Eligible Remote Targets

A logical door is eligible for remote synchronization when:

1. It has the same color as a directly changed source door.
2. It is unlocked.
3. It is not already included in the set of directly changed target doors.

Remote synchronization may affect doors in any room, including rooms not currently occupied by the player.

### 3.2 Remote Opening

When an `open` action directly changes at least one unlocked logical door from closed to open, all other unlocked logical doors of the same color are set to open.

A remote opening cancels any pending automatic-relock event associated with a door that becomes open.

Remote opening does not unlock locked doors.

### 3.3 Remote Closing

When a `close` action directly changes at least one unlocked logical door from open to closed, all other unlocked logical doors of the same color are set to closed.

A remotely closed door does **not** receive a new automatic-relock event.

Any existing pending event on an already-closed door remains active and continues according to the normal countdown rules.

Remote closing does not lock doors.

### 3.4 Locked Doors Are Exempt

A locked door never changes its open/closed state as a result of remote synchronization.

Remote synchronization does not alter `is_locked`.

### 3.5 No Propagation from a No-Op

Remote synchronization requires a successful direct state transition.

For example, calling `close` on an already-closed door does not trigger synchronization of other same-colored doors.

Likewise, calling `open` on an already-open door does not trigger synchronization.

A no-op action still consumes one simulation step.

### 3.6 Shared Logical Door Semantics

Color-based synchronization operates on unique logical doors, not individual physical representations.

Both endpoints of a single inter-room connection therefore count as one logical target.

---

## 4. Multi-Target Direct Interactions

The actions `open`, `close`, and `unlock` may affect multiple eligible objects within the player's interaction range.

All directly accessible targets are evaluated against the state at the beginning of the action.

Direct effects are then applied simultaneously.

The outcome must not depend on the iteration order of objects.

### 4.1 Multi-Target Open

A single `open` action may directly open multiple eligible closed, unlocked doors.

Each directly opened door is classified as a direct target.

For every color represented among the successful direct door openings, the corresponding color-based remote opening rule is then applied.

Opening a door cancels its pending automatic-relock event, whether the opening was direct or remote.

Eligible safes are also processed according to their existing direct-opening rules.

### 4.2 Multi-Target Close

A single `close` action may directly close multiple eligible open, unlocked doors.

Each directly closed door independently receives a new three-subsequent-action automatic-relock event.

For every color represented among the successful direct door closings, the corresponding color-based remote closing rule is then applied.

Doors closed only through remote synchronization do not receive new relock events.

Eligible safes are also processed according to their existing direct-closing rules.

### 4.3 Multi-Target Unlock

A single `unlock` action independently unlocks every directly accessible locked door for which the player possesses the matching key color.

Unlocking a door does not automatically open it.

Unlocking alone does not trigger color-based open/close synchronization.

Keys are not consumed.

### 4.4 No-Op Direct Targets

An already-open door is not a successful direct target of `open`.

An already-closed door is not a successful direct target of `close`.

Such targets do not create, restart, or cancel automatic-relock events merely because an action was attempted.

They also do not independently trigger remote synchronization.

### 4.5 One Action, One Step

A multi-target action consumes exactly one simulation step regardless of the number of objects affected.

---

## 5. R-Delayed: Automatic Relocking

A directly closed, previously unlocked door is scheduled to relock automatically after three subsequent simulation actions.

The relock event belongs to the logical door, not to an individual endpoint representation.

### 5.1 Event Creation

An automatic-relock event is created only when `close` directly changes an unlocked door from open to closed.

The event begins with a countdown of three subsequent actions.

The countdown is not decremented during the action that creates it.

### 5.2 Countdown Progression

Every subsequent action advances the countdown of existing pending events, including:

- Successful movement.
- Blocked movement.
- Successful interactions.
- Failed or no-op interactions.
- Inter-room transitions.

When an event reaches zero, its target door becomes locked.

The door remains closed.

### 5.3 Event Cancellation

Any successful opening of a door cancels its pending automatic-relock event.

This applies to both direct opening and opening caused by color-based remote synchronization.

### 5.4 Restart After Reopening

If a pending event is canceled by opening a door, and the door is later directly closed again, a new countdown of three is created.

The new countdown is independent of the canceled event's previous remaining time.

### 5.5 No Reset from Closing an Already-Closed Door

Executing `close` on an already-closed door does not reset or replace its pending event.

For example, if the countdown is two before the action, the no-op `close` consumes one step and the countdown becomes one.

### 5.6 No Event from Remote Closing

Remote closing does not create an automatic-relock event.

A remotely closed door without a pending event may remain closed and unlocked indefinitely unless another rule changes its state.

### 5.7 Multiple Pending Events

Different logical doors may have independent pending relock events.

A logical door must never have more than one active pending relock event.

Events with identical expiration steps must be resolved deterministically.

---

## 6. Transition Execution Order

The transition function operates atomically over one simulation action.

The following order is authoritative.

### Step 1 — Snapshot and Target Discovery

Read the current state.

Determine:

- The action's direct target set.
- The eligibility of each direct target.
- The movement or interaction preconditions.
- The pending events that existed before this action.

All direct targets are evaluated against the same pre-action state.

### Step 2 — Direct Effects

Apply all successful direct effects simultaneously.

For a direct `close` action, record the logical doors whose states actually changed from open to closed.

For a direct `open` action, record the logical doors whose states actually changed from closed to open.

### Step 3 — Remote Synchronization

For each color with a successful direct door opening or closing, apply the corresponding color-based remote effect to the other unlocked logical doors of that color.

Remote effects must not override the classification of directly changed targets.

The result must be independent of object iteration order.

### Step 4 — Event Cancellation and Creation

Cancel pending automatic-relock events for every logical door successfully opened, whether directly or remotely.

Create a new three-action relock event for every logical door successfully closed **directly**.

Do not create events for remote-only closures.

Newly created events must be marked as created during the current action.

### Step 5 — Advance Pre-Existing Events

Advance the remaining countdown of every event that:

- Existed before the current action.
- Has not been canceled by the current action.

If an event reaches zero, automatically lock its associated logical door.

Events created during the current action are not decremented.

### Step 6 — Time and Observation

Increase the simulation time by exactly one.

Generate the next observation from the resulting state.

The next observation must reflect all direct, remote, and delayed effects resolved during the action.

---

## 7. State Invariants

The simulator must preserve the following invariants after every transition.

### 7.1 Player Position

The player occupies exactly one valid traversable position within exactly one room.

The player never occupies a wall cell or door cell.

### 7.2 Key Uniqueness

Exactly one key exists for each color.

Each key is in exactly one location category:

- Carried in inventory.
- Located on the ground.
- Stored inside a safe.

A key cannot simultaneously occupy multiple location categories.

### 7.3 Safe Capacity

Each safe contains at most one key.

### 7.4 Shared Door State

All physical representations of the same logical door refer to one shared state.

They cannot disagree about whether the logical door is open or locked.

### 7.5 Door Lock Consistency

A locked door is always closed.

Formally:

`is_locked == True  =>  is_open == False`

An unlocked door may be either open or closed.

### 7.6 Event Uniqueness

Each logical door has at most one pending automatic-relock event.

### 7.7 Event-Door Consistency

A door with a pending automatic-relock event must be closed and unlocked.

Opening the door cancels the event.

An event reaching zero changes the target door from closed and unlocked to closed and locked.

### 7.8 Remote Effect Restrictions

Remote synchronization may change `is_open` only.

It cannot directly change `is_locked`.

Remote closing cannot create a new relock event.

### 7.9 Time Progression

Every issued action increments simulation time exactly once, including failed and no-op actions.

### 7.10 Deterministic Resolution

Given the same complete world state and action, the transition function must produce the same next complete state and observation.

The result must not depend on dictionary ordering, object iteration order, or unrelated global random state.

---

## 8. Required Transition Tests

The following tests should supplement the original Stage 1 test suite.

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

---

## 9. Superseded Rules

This addendum supersedes any earlier statement claiming that:

1. `R-remote` applies only to black doors.
2. The two endpoints of an inter-room connection maintain independent lock/open state.
3. Every `close` attempt creates or resets a relock countdown.
4. Remotely closed doors receive new countdowns.
5. Remote synchronization is triggered by an unsuccessful or no-op direct action.
6. Simultaneously accessible direct doors are processed sequentially in a way that changes their eligibility.

All other previously approved rules remain in effect unless explicitly modified.

---

**End of Addendum 04.**