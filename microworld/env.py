from __future__ import annotations

from dataclasses import dataclass

from microworld.config import ALL_KEY_COLORS, WorldConfig
from microworld.rules import (
    MOVE_DELTAS,
    Action,
    DropAction,
    PickUpAction,
    apply_drop,
    apply_local_move,
    apply_open_close,
    apply_pick_up,
    apply_remote_and_delayed_phases,
    apply_unlock
)
from microworld.state import WorldState
from microworld.validation import validate_invariants


def _validate_action(action: Action) -> None:
    if isinstance(action, PickUpAction):
        if action.color in ALL_KEY_COLORS:
            return
        raise ValueError(f"Invalid key color for PickUpAction: {action.color!r}")

    if isinstance(action, DropAction):
        if action.color in ALL_KEY_COLORS:
            return
        raise ValueError(f"Invalid key color for DropAction: {action.color!r}")

    if isinstance(action, str):
        if action in ("open", "close", "unlock"):
            return
        if action in MOVE_DELTAS:
            return

    raise ValueError(f"Invalid action: {action!r}")


@dataclass
class MicroWorldEnv:
    config: WorldConfig
    state: WorldState

    @classmethod
    def from_config(cls, config: WorldConfig, validate: bool = True) -> "MicroWorldEnv":
        state = WorldState.from_config(config)
        if validate:
            validate_invariants(config, state)
        return cls(config=config, state=state)

    def reset(self, validate: bool = True) -> WorldState:
        fresh_state = WorldState.from_config(self.config)
        if validate:
            validate_invariants(self.config, fresh_state)
        self.state = fresh_state
        return self.state.clone()

    def step(self, action: Action, validate: bool = True) -> WorldState:
        _validate_action(action)
        next_state = self.state.clone()

        # 1. Snapshot pre-existing events before direct effects
        pre_existing_event_ids = set(next_state.pending_events.keys())
        directly_opened_doors: set[str] = set()
        directly_closed_doors: set[str] = set()

        # 2. Direct effects
        if isinstance(action, PickUpAction):
            apply_pick_up(self.config, next_state, action.color)
        elif isinstance(action, DropAction):
            apply_drop(self.config, next_state, action.color)
        elif action == "unlock":
            apply_unlock(self.config, next_state)
        elif action in ("open", "close"):
            effects = apply_open_close(self.config, next_state, action)
            directly_opened_doors = set(effects.opened_doors)
            directly_closed_doors = set(effects.closed_doors)
        elif action in MOVE_DELTAS:
            apply_local_move(self.config, next_state, action)

        # 3-5. Remote effects, event cancellation/creation, and pre-existing event advancement
        apply_remote_and_delayed_phases(
            config=self.config,
            state=next_state,
            pre_existing_event_ids=pre_existing_event_ids,
            directly_opened_doors=directly_opened_doors,
            directly_closed_doors=directly_closed_doors,
        )

        # 6. Time advancement, invariant validation, and isolated clone return
        next_state.time += 1
        if validate:
            validate_invariants(self.config, next_state)
        self.state = next_state
        return self.state.clone()