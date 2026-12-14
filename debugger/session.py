"""Headless debugger session: the state the UI shows, with no pygame.

A session is a seed, its generated world, and a trajectory: the list of
actions applied since reset. The current state is always the real env state
after executing those actions with MicroWorldEnv.step(). Going back one step
(undo, or stepping the witness replay backwards) resets the env and
re-executes the shorter prefix; it never inverts or re-implements a rule.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from microworld.config import RoomId, WorldConfig
from microworld.env import MicroWorldEnv
from microworld.generator import GenerationResult, generate_world_with_report
from microworld.observation import Observation, observe
from microworld.rules import Action
from microworld.serialization import parse_observation, serialize_observation
from microworld.solvability import SolvabilityCertificate, verify_solvability
from microworld.state import WorldState

Mode = Literal["play", "replay"]
LogKind = Literal["success", "state", "move", "blocked"]

_NO_CHANGE = "no change (time advanced)"
_SUCCESS_MARKERS = ("crossed ", " unlocked", " opened", "-> carried")


@dataclass(frozen=True)
class LogEntry:
    """One applied action, as the event log shows it."""

    step: int  # 1-based index in the trajectory since reset
    time: int  # env time after the step
    action: str
    changes: tuple[str, ...]
    kind: LogKind


def classify_changes(changes: list[str]) -> LogKind:
    """Colour class for the log: blocked (nothing happened), success, plain move, other state change."""
    if changes == [_NO_CHANGE]:
        return "blocked"
    if any(marker in c for c in changes for marker in _SUCCESS_MARKERS):
        return "success"
    if all(c.startswith("moved ") for c in changes):
        return "move"
    return "state"


def action_label(action: Action) -> str:
    return action if isinstance(action, str) else f"{type(action).__name__}({action.color})"  # type: ignore[union-attr]


def describe_changes(before: WorldState, after: WorldState) -> list[str]:
    """Human-readable differences between two states (for the step log)."""
    out: list[str] = []
    if (before.player_room, before.player_pos) != (after.player_room, after.player_pos):
        if before.player_room != after.player_room:
            out.append(f"crossed {before.player_room} -> {after.player_room} at {after.player_pos}")
        else:
            out.append(f"moved {before.player_pos} -> {after.player_pos}")
    for door_id in sorted(after.door_states):
        b, a = before.door_states[door_id], after.door_states[door_id]
        if b.is_locked != a.is_locked:
            out.append(f"{door_id} {'locked' if a.is_locked else 'unlocked'}")
        if b.is_open != a.is_open:
            out.append(f"{door_id} {'opened' if a.is_open else 'closed'}")
    for safe_id in sorted(after.safe_states):
        if before.safe_states[safe_id].is_open != after.safe_states[safe_id].is_open:
            out.append(f"safe {safe_id} {'opened' if after.safe_states[safe_id].is_open else 'closed'}")
    for color in sorted(after.key_locations):
        b, a = before.key_locations[color], after.key_locations[color]
        if (b.category, b.room_id, b.pos, b.safe_id) != (a.category, a.room_id, a.pos, a.safe_id):
            where = a.category if a.category == "carried" else f"{a.category} {a.safe_id or a.pos}"
            out.append(f"key {color} -> {where}")
    for door_id in sorted(set(before.pending_events) | set(after.pending_events)):
        b_ev, a_ev = before.pending_events.get(door_id), after.pending_events.get(door_id)
        if b_ev is None and a_ev is not None:
            out.append(f"relock event {door_id} created ({a_ev.countdown})")
        elif b_ev is not None and a_ev is None:
            out.append(f"relock event {door_id} ended")
    if not out:
        out.append(_NO_CHANGE)
    return out


@dataclass
class DebugSession:
    seed: int
    generation: GenerationResult
    env: MicroWorldEnv
    actions: list[Action] = field(default_factory=list)
    mode: Mode = "play"
    last_changes: list[str] = field(default_factory=list)
    visited: set[RoomId] = field(default_factory=set)
    log: list[LogEntry] = field(default_factory=list)
    notice: str = ""  # last session-level command (reset, undo, replay start)
    _certificate: SolvabilityCertificate | None = None

    # --- construction -----------------------------------------------------------

    @classmethod
    def load(cls, seed: int) -> DebugSession:
        generation = generate_world_with_report(seed)
        env = MicroWorldEnv.from_config(generation.config)
        return cls(seed=seed, generation=generation, env=env, visited={env.state.player_room})

    @property
    def config(self) -> WorldConfig:
        return self.generation.config

    @property
    def state(self) -> WorldState:
        return self.env.state

    # --- views --------------------------------------------------------------------

    @property
    def observation(self) -> Observation:
        return observe(self.config, self.state)

    @property
    def obs_text(self) -> str:
        return serialize_observation(self.observation)

    def obs_roundtrip_ok(self) -> bool:
        return parse_observation(self.obs_text) == self.observation

    @property
    def certificate(self) -> SolvabilityCertificate:
        if self._certificate is None:
            self._certificate = verify_solvability(self.config)
        return self._certificate

    @property
    def replay_index(self) -> int:
        return len(self.actions) if self.mode == "replay" else 0

    @property
    def next_replay_action(self) -> Action | None:
        if self.mode != "replay" or len(self.actions) >= len(self.certificate.actions):
            return None
        return self.certificate.actions[len(self.actions)]

    # --- trajectory primitives --------------------------------------------------

    def _apply(self, action: Action) -> None:
        before = self.state.clone()
        self.env.step(action, validate=True)
        self.actions.append(action)
        self.visited.add(self.state.player_room)
        changes = describe_changes(before, self.state)
        self.last_changes = [action_label(action) + ":"] + changes
        self.log.append(LogEntry(len(self.actions), self.state.time, action_label(action), tuple(changes),
                                 classify_changes(changes)))
        self.notice = ""

    def _rebuild(self, actions: list[Action]) -> None:
        """Reset and re-execute `actions` through the real env."""
        self.env.reset()
        self.actions = []
        self.visited = {self.state.player_room}
        self.last_changes = []
        self.log = []
        for a in actions:
            self._apply(a)

    # --- commands -----------------------------------------------------------------

    def act(self, action: Action) -> None:
        """Manual action. Taking control during a replay continues from its state."""
        self.mode = "play"
        self._apply(action)

    def undo(self) -> None:
        if self.actions:
            self._rebuild(self.actions[:-1])
            self.last_changes = ["undo"]
            self.notice = "undo"

    def reset(self) -> None:
        self.mode = "play"
        self._rebuild([])
        self.last_changes = ["reset"]
        self.notice = "reset"

    def start_replay(self) -> None:
        self.certificate  # computed (and verified) once per world
        self.mode = "replay"
        self._rebuild([])
        self.last_changes = [f"witness replay: {len(self.certificate.actions)} actions"]
        self.notice = f"witness replay started ({len(self.certificate.actions)} actions)"

    def replay_forward(self) -> bool:
        action = self.next_replay_action
        if action is None:
            return False
        self._apply(action)
        return True

    def replay_back(self) -> bool:
        if self.mode != "replay" or not self.actions:
            return False
        self._rebuild(self.actions[:-1])
        self.mode = "replay"
        return True

    def replay_to_end(self) -> None:
        while self.replay_forward():
            pass
