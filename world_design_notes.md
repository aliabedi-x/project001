# PROJECT WESTWORLD — PROJECT 001
## MicroWorld Design Notes — Decisions Made So Far

**Status:** Preliminary design notes, not a finalized formal specification.

**Purpose:** Record the world-design decisions developed through independent reasoning before writing the formal specification.

---

## 1. World Overview

The environment is a deterministic, partially observable, grid-based world.

- World dimensions: 10 × 10.
- The world contains walls, doors, keys, containers (safes), and a player.
- The player's actions can modify the world state.
- The player cannot directly observe the entire world.
- Some world changes may occur after a delay or outside the player's field of view.

The complete world state must contain enough information to determine the next state from the current state and the selected action.

## 2. State — S

The proposed state includes:

### World configuration
- Grid dimensions.
- Wall positions.
- Door positions.
- Safe positions and the direction of their accessible sides.

### Player
- Player position.
- Whether the player possesses a key.

### Keys
- Key position or location status.
- Key color: black, white, or gray.
- Whether a key is carried by the player, on the ground, or inside a safe.

A key carried by the player has no ground position. The preliminary representation uses `key_position = None` and `has_key = True`.

A key placed inside a safe may share the safe's coordinates, provided the world rules explicitly prevent ambiguity between a key inside the safe and a key lying on the ground at that location.

### Doors
- Door position.
- Door color.
- Whether the door is locked.
- Whether the door is open.

The locked/unlocked state is distinct from the open/closed state.

### Safes
- Safe position.
- Whether the safe is open or closed.
- The side from which the safe can be accessed.

### Time and delayed events
- Current time step.
- A collection of pending events.

Each pending event contains enough information to identify:
- Event type.
- Target entity.
- Remaining countdown.

Multiple delayed events may be active simultaneously.

Events scheduled for the same step execute in a deterministic, predefined order.

## 3. Actions — A

The actions discussed so far include:

- Move up.
- Move down.
- Move left.
- Move right.
- Open.
- Close.
- Unlock.
- Pick up.
- Drop.

Every attempted action advances the simulation by one time step, even if its direct effect is unsuccessful.

The final action vocabulary and targeting conventions have not yet been formally specified.

## 4. Transition Rules — T

### 4.1 Movement and collision — R-local

A player cannot move through walls or closed doors.

An unsuccessful movement does not change the player's position, but the simulation time still advances.

An open door connects two traversable cells. The player moves directly from the cell on one side of the door to the traversable cell on the opposite side, without occupying the door cell.

During map generation, both sides of each door must be valid traversable cells.

### 4.2 Key pickup — R-possession

A key can only be collected when the relevant interaction preconditions are satisfied.

For a key inside a safe:
- The player must stand at the designated interaction position.
- The safe must be open.
- The key must actually be inside the safe.

A successful pickup transfers the key into the player's inventory.

An unsuccessful pickup leaves the key and its ownership unchanged, while simulation time advances.

### 4.3 Key dropping — R-possession

A player can drop a key only if they currently possess it.

If the player stands at the designated interaction position in front of an open safe, dropping the key places it inside the safe.

If the safe is closed, dropping the key places it on the ground at the player's current position.

In other permitted positions, dropping the key also places it on the ground at the player's current position.

Attempting to drop a key without possessing one has no direct effect on the key state, but simulation time still advances.

### 4.4 Color-matching rule — R-compositional

Keys and doors have one of three colors:

- Black.
- White.
- Gray.

Unlocking a locked door succeeds when the player is at a permitted interaction position, possesses an appropriate key, and the key's color matches the door's color.

A color mismatch causes the unlock attempt to fail.

A successful `unlock` action changes the door's locked state but does not open the door.

The key is not consumed.

Once a door has been unlocked, it remains unlocked when closed again.

### 4.5 Door opening and closing

An unlocked door can be opened from either side.

A locked door cannot be opened through the ordinary `open` action.

Closing an unlocked door does not lock it.

The player cannot occupy a door cell.

### 4.6 Delayed effects — R-delayed

Some actions can schedule effects that occur after a specified number of simulation steps.

Pending events must retain sufficient information to determine their effects and execution times.

A failed movement or interaction still advances delayed-event countdowns.

When a countdown reaches zero, the associated effect executes according to the defined update order.

When multiple simultaneous events affect the same target, they are applied in their predefined order. Later events can overwrite the effects of earlier events.

### 4.7 Remote effects — R-remote

An action can change the state of an entity located outside the player's current field of view.

Such changes occur in the complete world state even if the player cannot immediately observe them.

Once the affected entity becomes visible, its current state must be reflected in the player's observation.

## 5. Observation Space — Ω

The player's observation contains:

1. A local 5 × 5 view centered on the player.
2. The player's inventory information.

The local view may distinguish:
- Empty visible cells.
- Walls.
- Visible doors and their observable states.
- Visible safes and their observable states.
- Visible keys.
- Unknown cells.

Cells outside the world boundaries are represented as `WALL` in the observation.

Cells hidden behind walls are represented as `UNKNOWN`, not `EMPTY`.

## 6. Observation Function — O

The observation is derived from the current complete world state.

The player can only observe information within the 5 × 5 local window, subject to visibility restrictions.

Walls block visibility of objects directly behind them.

The current design uses simplified occlusion rather than full geometric line-of-sight calculations. Nearby objects that are not directly behind a blocking wall may remain visible.

Changes to hidden entities do not immediately appear in the observation. They become observable when the player reaches a position from which the entities are visible.

Inventory information is available independently of the local field of view.

## 7. Dataset and Generalization Decisions

The intended color-based compositional test withholds a selected combination, such as a gray key interacting with a gray door, from training.

Training must still expose the model to:
- Gray keys.
- Gray doors.
- Successful unlocking interactions.
- Failed unlocking interactions.

The withheld combination should not appear in the training data.

Training episode generation should preserve temporal continuity rather than removing individual interactions from the middle of an episode.

A potential shortcut remains: the model might learn that gray-colored entities are associated with failed unlocking instead of learning the general equality rule.

This risk must be considered when designing and interpreting the compositional generalization evaluation.

## 8. Unresolved Design Questions

The following decisions still require independent specification:

- Exact state schema and ownership representation for multiple keys.
- Exact number and types of entities in the final world.
- Precise targeting rules for actions involving multiple nearby entities.
- Precise coordinate and orientation conventions.
- Formal definition of simplified occlusion for all geometric cases.
- Complete definition of how and when delayed events are created.
- Update ordering between player actions, time advancement, and event execution.
- Handling of invalid configurations and impossible transitions.
- Concrete world configurations and tests demonstrating all five rule classes.
- Formal train/validation/test split construction and leakage-prevention criteria.

These open issues must be resolved before treating this document as an executable specification.

---

**End of preliminary design notes.**