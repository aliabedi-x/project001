from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal, Mapping

RoomId = Literal["BASE", "WHITE_ROOM", "BLACK_ROOM", "GRAY_ROOM"]
KeyColor = Literal["black", "white", "gray"]
Orientation = Literal["horizontal", "vertical"]
AccessSide = Literal["up", "down", "left", "right"]
VALID_ROOMS: frozenset[RoomId] = frozenset({
    "BASE", "WHITE_ROOM", "BLACK_ROOM", "GRAY_ROOM"
})

ALL_KEY_COLORS: frozenset[KeyColor] = frozenset({
    "black", "white", "gray"
})
Coord = tuple[int, int]


@dataclass(frozen=True)
class DoorEndpointConfig:
    room_id: RoomId
    pos: Coord
    orientation: Orientation


@dataclass(frozen=True)
class DoorConfig:
    door_id: str
    color: KeyColor
    endpoint_a: DoorEndpointConfig
    endpoint_b: DoorEndpointConfig
    initial_is_open: bool = False
    initial_is_locked: bool = True


@dataclass(frozen=True)
class SafeConfig:
    safe_id: str
    room_id: RoomId
    pos: Coord
    access_side: AccessSide
    initial_is_open: bool = False
    initial_stored_key: KeyColor | None = None


@dataclass(frozen=True)
class WorldConfig:
    room_width: int
    room_height: int
    walls_by_room: Mapping[RoomId, frozenset[Coord]]
    doors: Mapping[str, DoorConfig]
    safes: Mapping[str, SafeConfig]
    initial_player_room: RoomId
    initial_player_pos: Coord
    initial_key_locations: Mapping[KeyColor, tuple[Literal["carried", "on_ground", "inside_safe"], RoomId | None, Coord | None, str | None]]

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "walls_by_room",
            MappingProxyType({
                room: frozenset(coords) for room, coords in self.walls_by_room.items()
            }),
        )
        object.__setattr__(self, "doors", MappingProxyType(dict(self.doors)))
        object.__setattr__(self, "safes", MappingProxyType(dict(self.safes)))
        object.__setattr__(
            self,
            "initial_key_locations",
            MappingProxyType(dict(self.initial_key_locations)),
        )