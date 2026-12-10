from dataclasses import dataclass

from microworld.config import WorldConfig
from microworld.rules import MoveAction, advance_pending_events, apply_local_move
from microworld.state import WorldState
from microworld.validation import validate_invariants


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

    def step(self, action: MoveAction, validate: bool = True) -> WorldState:
        next_state = self.state.clone()
        advance_pending_events(next_state)
        apply_local_move(self.config, next_state, action)
        next_state.time += 1
        if validate:
            validate_invariants(self.config, next_state)
        self.state = next_state
        return self.state.clone()