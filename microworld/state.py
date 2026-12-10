from dataclasses import dataclass, field
from typing import Literal

from microworld.config import Coord, KeyColor, RoomId, WorldConfig

KeyLocationCategory = Literal["carried", "on_ground", "inside_safe"]


@dataclass
class KeyLocation:
    category: KeyLocationCategory
    room_id: RoomId | None = None
    pos: Coord | None = None
    safe_id: str | None = None


@dataclass
class DoorState:
    is_open: bool
    is_locked: bool


@dataclass
class SafeState:
    is_open: bool


@dataclass
class PendingEvent:
    countdown: int


@dataclass
class WorldState:
    time: int
    player_room: RoomId
    player_pos: Coord
    key_locations: dict[KeyColor, KeyLocation] = field(default_factory=dict)
    door_states: dict[str, DoorState] = field(default_factory=dict)
    safe_states: dict[str, SafeState] = field(default_factory=dict)
    pending_events: dict[str, PendingEvent] = field(default_factory=dict)

    @property
    def inventory(self) -> set[KeyColor]:
        return {
            color
            for color, loc in self.key_locations.items()
            if loc.category == "carried"
        }

    def stored_key_in_safe(self, safe_id: str) -> KeyColor | None:
        for color, loc in self.key_locations.items():
            if loc.category == "inside_safe" and loc.safe_id == safe_id:
                return color
        return None

    @classmethod
    def from_config(cls, config: WorldConfig) -> "WorldState":
        key_locations: dict[KeyColor, KeyLocation] = {}
        for color, (cat, room_id, pos, safe_id) in config.initial_key_locations.items():
            key_locations[color] = KeyLocation(
                category=cat,
                room_id=room_id,
                pos=pos,
                safe_id=safe_id,
            )

        door_states = {
            door_id: DoorState(
                is_open=door_cfg.initial_is_open,
                is_locked=door_cfg.initial_is_locked,
            )
            for door_id, door_cfg in config.doors.items()
        }

        safe_states = {
            safe_id: SafeState(is_open=safe_cfg.initial_is_open)
            for safe_id, safe_cfg in config.safes.items()
        }

        return cls(
            time=0,
            player_room=config.initial_player_room,
            player_pos=config.initial_player_pos,
            key_locations=key_locations,
            door_states=door_states,
            safe_states=safe_states,
            pending_events={},
        )
    
    def clone(self) -> "WorldState":
        return WorldState(
            time=self.time,
            player_room=self.player_room,
            player_pos=self.player_pos,
            key_locations={
                color: KeyLocation(
                    category=loc.category,
                    room_id=loc.room_id,
                    pos=loc.pos,
                    safe_id=loc.safe_id,
                )
                for color, loc in self.key_locations.items()
            },
            door_states={
                door_id: DoorState(
                    is_open=d.is_open,
                    is_locked=d.is_locked,
                )
                for door_id, d in self.door_states.items()
            },
            safe_states={
                safe_id: SafeState(
                    is_open=s.is_open,
                )
                for safe_id, s in self.safe_states.items()
            },
            pending_events={
                door_id: PendingEvent(countdown=ev.countdown)
                for door_id, ev in self.pending_events.items()
            },
        )


