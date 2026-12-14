"""obs-text-v1 serialization: acceptance criteria of observation-serialization-v1.md §8."""

from __future__ import annotations

import random
import re
from itertools import permutations
from pathlib import Path

import pytest

from microworld.config import (
    ALL_KEY_COLORS,
    DoorConfig,
    DoorEndpointConfig,
    KeyColor,
    RoomId,
    SafeConfig,
    WorldConfig,
)
from microworld.env import MicroWorldEnv
from microworld.observation import VIEW_SIZE, CellObservation, Observation, observe
from microworld.rules import DropAction, PickUpAction
from microworld.serialization import (
    CANONICAL_COLOR_ORDER,
    CELL_SYMBOLS,
    CELL_TO_SYMBOL,
    INVENTORY_SYMBOLS,
    INVENTORY_TO_SYMBOL,
    OBS_GRAMMAR_VERSION,
    SYMBOL_TO_CELL,
    SYMBOL_TO_INVENTORY,
    VOCABULARY,
    ObservationParseError,
    parse_observation,
    serialize_observation,
)
from microworld.state import KeyLocation, PendingEvent, WorldState
from microworld.validation import validate_invariants

Coord = tuple[int, int]
DOC = Path(__file__).resolve().parents[1] / "observation-serialization-v1.md"

# Regex transcription of the EBNF in §4.
_COLORS = r"(?:BLACK(?:_WHITE)?(?:_GRAY)?|WHITE(?:_GRAY)?|GRAY)"
_COLOR = r"(?:BLACK|WHITE|GRAY)"
_CELL = rf"(?:UNK|WALL|FLOOR(?:_P)?(?:_{_COLORS})?|DOOR_{_COLOR}_(?:OPEN|CLOSED)|SAFE_CLOSED|SAFE_OPEN_EMPTY|SAFE_OPEN_{_COLOR})"
_INV = rf"(?:INV_NONE|INV_{_COLORS})"
EBNF = re.compile(rf"{_CELL}(?: {_CELL}){{24}} {_INV}")


def _empty_view() -> list[list[CellObservation]]:
    view = [[CellObservation.floor() for _ in range(VIEW_SIZE)] for _ in range(VIEW_SIZE)]
    view[2][2] = CellObservation.floor(has_player=True)
    return view


def _obs(overrides: dict[int, CellObservation] | None = None, inventory: set[KeyColor] | None = None) -> Observation:
    view = _empty_view()
    for i, cell in (overrides or {}).items():
        view[i // VIEW_SIZE][i % VIEW_SIZE] = cell
    return Observation(local_view=view, inventory=frozenset(inventory or set()))


# =============================================================================
# 1. Vocabulary closure  (+ the contract table)
# =============================================================================

CONTRACT = [
    (CellObservation.unknown(), "UNK"),
    (CellObservation.wall(), "WALL"),
    (CellObservation.floor(has_player=True, ground_keys={"black", "gray"}), "FLOOR_P_BLACK_GRAY"),
    (CellObservation.door_cell("white", is_open=False), "DOOR_WHITE_CLOSED"),
    (CellObservation.safe_cell(is_open=False), "SAFE_CLOSED"),
    (CellObservation.safe_cell(is_open=True), "SAFE_OPEN_EMPTY"),
]


@pytest.mark.parametrize("cell, symbol", CONTRACT, ids=[s for _, s in CONTRACT])
def test_contract_cells(cell: CellObservation, symbol: str) -> None:
    assert CELL_TO_SYMBOL[cell] == symbol
    assert SYMBOL_TO_CELL[symbol] == cell


def test_contract_inventory() -> None:
    assert INVENTORY_TO_SYMBOL[frozenset({"gray", "white"})] == "INV_WHITE_GRAY"


def test_vocabulary_is_a_bijection() -> None:
    assert len(CELL_SYMBOLS) == len(set(CELL_SYMBOLS)) == 29
    assert len(INVENTORY_SYMBOLS) == len(set(INVENTORY_SYMBOLS)) == 8
    assert not set(CELL_SYMBOLS) & set(INVENTORY_SYMBOLS)
    assert len(VOCABULARY) == len(set(VOCABULARY)) == 37

    for cell, symbol in CELL_TO_SYMBOL.items():
        assert SYMBOL_TO_CELL[symbol] == cell
    for inv, symbol in INVENTORY_TO_SYMBOL.items():
        assert SYMBOL_TO_INVENTORY[symbol] == inv
    assert len(CELL_TO_SYMBOL) == len(SYMBOL_TO_CELL) == 29
    assert len(INVENTORY_TO_SYMBOL) == len(SYMBOL_TO_INVENTORY) == 8


def test_closed_safe_has_exactly_one_symbol() -> None:
    closed = [s for c, s in CELL_TO_SYMBOL.items() if c.kind == "SAFE" and c.safe and not c.safe.is_open]
    assert closed == ["SAFE_CLOSED"]


def test_no_symbol_contains_digits_or_lock_words() -> None:
    for symbol in VOCABULARY:
        assert not re.search(r"\d", symbol)
        assert "LOCK" not in symbol and "ID" not in symbol.split("_")


# =============================================================================
# 2. Grammar
# =============================================================================


def _assert_grammar(text: str) -> None:
    symbols = text.split(" ")
    assert len(symbols) == 26
    assert symbols[12].startswith("FLOOR_P")
    assert symbols[25].startswith("INV_")
    assert EBNF.fullmatch(text), text


def test_all_vocabulary_symbols_match_ebnf() -> None:
    for s in CELL_SYMBOLS:
        assert re.fullmatch(_CELL, s)
    for s in INVENTORY_SYMBOLS:
        assert re.fullmatch(_INV, s)
    for bad in ["FLOOR_GRAY_BLACK", "FLOOR_P_WHITE_BLACK", "INV_GRAY_WHITE", "SAFE_CLOSED_BLACK", "DOOR_GRAY_LOCKED"]:
        assert not re.fullmatch(_CELL, bad) and not re.fullmatch(_INV, bad)


def test_doc_vocabulary_matches_implementation() -> None:
    text = DOC.read_text()
    listed_cells = text.split("The full list:")[1].split("```")[1].split()
    listed_inv = text.split("### 3.2")[1].split("```")[1].split()
    assert tuple(listed_cells) == CELL_SYMBOLS
    assert tuple(listed_inv) == INVENTORY_SYMBOLS


# =============================================================================
# Random observations: direct valid ones, and ones reached by playing the env
# =============================================================================

_KEYLESS = [c for c in CELL_TO_SYMBOL if not c.has_player and not c.visible_key_colors()]
_WITH_KEYS = [c for c in CELL_TO_SYMBOL if not c.has_player and c.visible_key_colors()]
_PLAYER = [c for c in CELL_TO_SYMBOL if c.has_player]


def _random_observation(rng: random.Random) -> Observation:
    while True:
        cells = [rng.choice(_WITH_KEYS) if rng.random() < 0.08 else rng.choice(_KEYLESS) for _ in range(25)]
        cells[12] = rng.choice(_PLAYER)
        inv = frozenset(c for c in ALL_KEY_COLORS if rng.random() < 0.3)
        try:
            return Observation(
                local_view=tuple(tuple(cells[r * 5 : r * 5 + 5]) for r in range(5)), inventory=inv
            )
        except ValueError:
            continue


def _play_world() -> MicroWorldEnv:
    E = DoorEndpointConfig
    doors = [
        DoorConfig("d_white", "white", E("BASE", (5, 9), "vertical"), E("WHITE_ROOM", (0, 5), "vertical")),
        DoorConfig("d_black", "black", E("BASE", (0, 4), "horizontal"), E("BLACK_ROOM", (9, 5), "horizontal")),
        DoorConfig("d_gray_b", "gray", E("BASE", (9, 4), "horizontal"), E("GRAY_ROOM", (5, 0), "horizontal")),
        DoorConfig("d_gray_w", "gray", E("WHITE_ROOM", (9, 9), "horizontal"), E("GRAY_ROOM", (0, 9), "horizontal")),
    ]
    safes = [
        SafeConfig("s_a", "BASE", (2, 2), "down"),
        SafeConfig("s_b", "BASE", (2, 6), "down"),
        SafeConfig("s_c", "BASE", (6, 8), "left"),
    ]
    walls: dict[RoomId, frozenset[Coord]] = {
        "BASE": frozenset({(4, 3), (4, 4), (7, 6), (7, 2)}),
        "WHITE_ROOM": frozenset({(4, 4), (5, 5)}),
        "BLACK_ROOM": frozenset({(3, 3)}),
        "GRAY_ROOM": frozenset({(5, 5), (2, 7)}),
    }
    config = WorldConfig(
        room_width=10,
        room_height=10,
        walls_by_room=walls,
        doors={d.door_id: d for d in doors},
        safes={s.safe_id: s for s in safes},
        initial_player_room="BASE",
        initial_player_pos=(3, 3),
        initial_key_locations={  # type: ignore[arg-type]
            "black": ("inside_safe", None, None, "s_a"),
            "white": ("inside_safe", None, None, "s_b"),
            "gray": ("inside_safe", None, None, "s_c"),
        },
    )
    return MicroWorldEnv.from_config(config)


_MOVES = ["move_up", "move_down", "move_left", "move_right"]


def _interaction_biased_action(rng: random.Random):  # type: ignore[no-untyped-def]
    """Random policy biased toward interactions, so play reaches open safes,
    carried keys, unlocked/open doors and room crossings (a uniform policy
    almost never does)."""
    r = rng.random()
    if r < 0.55:
        return rng.choice(_MOVES)
    if r < 0.80:
        return rng.choice(["open", "open", "unlock"])
    if r < 0.93:
        return PickUpAction(rng.choice(CANONICAL_COLOR_ORDER))
    if r < 0.97:
        return "close"
    return DropAction(rng.choice(CANONICAL_COLOR_ORDER))


def _played_observations(seed: int, steps: int = 3000) -> list[Observation]:
    rng = random.Random(seed)
    env = _play_world()
    out = [observe(env.config, env.state)]
    for _ in range(steps):
        env.step(_interaction_biased_action(rng))
        out.append(observe(env.config, env.state))
    return out


# =============================================================================
# 3. Round trip
# =============================================================================


def test_round_trip_random_valid_observations_cover_whole_vocabulary() -> None:
    rng = random.Random(0)
    seen: set[str] = set()
    for _ in range(3000):
        obs = _random_observation(rng)
        text = serialize_observation(obs)
        _assert_grammar(text)
        assert parse_observation(text) == obs
        assert serialize_observation(parse_observation(text)) == text
        seen.update(text.split(" "))
    assert seen == set(VOCABULARY)  # every symbol was exercised


def test_round_trip_observations_reached_by_playing() -> None:
    seen: set[str] = set()
    for seed in range(5):
        for obs in _played_observations(seed):
            text = serialize_observation(obs)
            _assert_grammar(text)
            assert parse_observation(text) == obs
            assert serialize_observation(parse_observation(text)) == text
            seen.update(text.split(" "))
    # Guard: play really reached rule-driven states, not just walking around.
    assert "SAFE_OPEN_EMPTY" in seen  # a key was taken out of a safe
    assert any(s.startswith("SAFE_OPEN_") and s != "SAFE_OPEN_EMPTY" for s in seen)
    assert any(s.startswith("DOOR_") and s.endswith("_OPEN") for s in seen)  # a door was unlocked and opened
    assert any(s.startswith("INV_") and s != "INV_NONE" for s in seen)  # a key was carried
    assert any(s.startswith("FLOOR_P_") for s in seen)  # player standing on a dropped key


# =============================================================================
# 4. Order independence
# =============================================================================


def test_serialization_ignores_set_insertion_order() -> None:
    texts = set()
    for order in permutations(["gray", "white", "black"]):
        keys: set[KeyColor] = set()
        for c in order:
            keys.add(c)  # type: ignore[arg-type]
        obs = _obs({12: CellObservation.floor(has_player=True, ground_keys=keys)})
        texts.add(serialize_observation(obs))
        inv_obs = _obs(inventory=set(order))  # type: ignore[arg-type]
        assert serialize_observation(inv_obs).endswith(" INV_BLACK_WHITE_GRAY")
    assert texts == {serialize_observation(_obs({12: CellObservation.floor(has_player=True, ground_keys={"black", "white", "gray"})}))}
    assert "FLOOR_P_BLACK_WHITE_GRAY" in texts.pop()


# =============================================================================
# 5. Non-leakage, end to end (paired states differing only in hidden info)
# =============================================================================


def _paired_world() -> tuple[WorldConfig, WorldState]:
    E = DoorEndpointConfig
    config = WorldConfig(
        room_width=10,
        room_height=10,
        walls_by_room={"BASE": frozenset({(5, 6)}), "WHITE_ROOM": frozenset(), "BLACK_ROOM": frozenset(), "GRAY_ROOM": frozenset()},
        doors={
            "d_w": DoorConfig("d_w", "white", E("BASE", (4, 5), "horizontal"), E("WHITE_ROOM", (2, 2), "horizontal")),
            "d_g": DoorConfig("d_g", "gray", E("BASE", (6, 5), "horizontal"), E("GRAY_ROOM", (2, 2), "horizontal"), initial_is_locked=False),
        },
        safes={
            "s_vis": SafeConfig("s_vis", "BASE", (5, 4), "left"),
            "s_hidden": SafeConfig("s_hidden", "BASE", (5, 7), "right"),
        },
        initial_player_room="BASE",
        initial_player_pos=(5, 5),
        initial_key_locations={  # type: ignore[arg-type]
            "black": ("inside_safe", None, None, "s_vis"),
            "white": ("inside_safe", None, None, "s_hidden"),
            "gray": ("on_ground", "BASE", (4, 7), None),
        },
    )
    state = WorldState.from_config(config)
    state.pending_events["d_g"] = PendingEvent(countdown=3)
    validate_invariants(config, state)
    return config, state


def _hide_changes(s: WorldState) -> None:
    s.door_states["d_w"].is_locked = False  # lock state of a visible closed door
    s.pending_events["d_g"].countdown = 1  # countdown
    s.key_locations["black"] = KeyLocation("inside_safe", safe_id="s_hidden")  # closed safe contents
    s.key_locations["white"] = KeyLocation("inside_safe", safe_id="s_vis")
    s.key_locations["gray"] = KeyLocation("on_ground", room_id="BASE", pos=(6, 7))  # occluded key


def test_hidden_state_changes_do_not_change_the_string() -> None:
    config, state_a = _paired_world()
    state_b = state_a.clone()
    _hide_changes(state_b)
    validate_invariants(config, state_b)

    assert state_a != state_b
    text_a = serialize_observation(observe(config, state_a))
    assert text_a == serialize_observation(observe(config, state_b))
    assert "DOOR_WHITE_CLOSED" in text_a and "SAFE_CLOSED" in text_a and "UNK" in text_a


def test_visible_change_does_change_the_string() -> None:
    config, state_a = _paired_world()
    state_b = state_a.clone()
    state_b.safe_states["s_vis"].is_open = True
    assert serialize_observation(observe(config, state_a)) != serialize_observation(observe(config, state_b))


# =============================================================================
# 6. Frozen vocabulary
# =============================================================================

FROZEN_VOCABULARY = (
    "UNK", "WALL",
    "FLOOR", "FLOOR_BLACK", "FLOOR_WHITE", "FLOOR_GRAY",
    "FLOOR_BLACK_WHITE", "FLOOR_BLACK_GRAY", "FLOOR_WHITE_GRAY", "FLOOR_BLACK_WHITE_GRAY",
    "FLOOR_P", "FLOOR_P_BLACK", "FLOOR_P_WHITE", "FLOOR_P_GRAY",
    "FLOOR_P_BLACK_WHITE", "FLOOR_P_BLACK_GRAY", "FLOOR_P_WHITE_GRAY", "FLOOR_P_BLACK_WHITE_GRAY",
    "DOOR_BLACK_OPEN", "DOOR_BLACK_CLOSED", "DOOR_WHITE_OPEN", "DOOR_WHITE_CLOSED",
    "DOOR_GRAY_OPEN", "DOOR_GRAY_CLOSED",
    "SAFE_CLOSED", "SAFE_OPEN_EMPTY", "SAFE_OPEN_BLACK", "SAFE_OPEN_WHITE", "SAFE_OPEN_GRAY",
    "INV_NONE", "INV_BLACK", "INV_WHITE", "INV_GRAY",
    "INV_BLACK_WHITE", "INV_BLACK_GRAY", "INV_WHITE_GRAY", "INV_BLACK_WHITE_GRAY",
)  # fmt: skip


def test_frozen_vocabulary_and_version() -> None:
    assert VOCABULARY == FROZEN_VOCABULARY
    assert OBS_GRAMMAR_VERSION == "obs-text-v1"
    assert CANONICAL_COLOR_ORDER == ("black", "white", "gray")


# =============================================================================
# 7. Golden example (doc §6.1)
# =============================================================================

GOLDEN_6_1 = (
    "WALL WALL WALL WALL WALL WALL WALL WALL WALL WALL WALL FLOOR FLOOR_P_BLACK_GRAY FLOOR FLOOR "
    "WALL DOOR_GRAY_CLOSED FLOOR WALL UNK WALL FLOOR FLOOR UNK UNK INV_WHITE"
)


def _world_6_1(*, door_locked: bool = True) -> tuple[WorldConfig, WorldState]:
    door = DoorConfig(
        "d", "gray",
        DoorEndpointConfig("BASE", (1, 0), "vertical"),
        DoorEndpointConfig("GRAY_ROOM", (5, 5), "vertical"),
        initial_is_locked=door_locked,
    )  # fmt: skip
    config = WorldConfig(
        room_width=10,
        room_height=10,
        walls_by_room={"BASE": frozenset({(1, 2)}), "WHITE_ROOM": frozenset(), "BLACK_ROOM": frozenset(), "GRAY_ROOM": frozenset()},
        doors={"d": door},
        safes={},
        initial_player_room="BASE",
        initial_player_pos=(0, 1),
        initial_key_locations={  # type: ignore[arg-type]
            "black": ("on_ground", "BASE", (0, 1), None),
            "gray": ("on_ground", "BASE", (0, 1), None),
            "white": ("carried", None, None, None),
        },
    )
    state = WorldState.from_config(config)
    validate_invariants(config, state)
    return config, state


def test_golden_example_matches_implementation_and_doc() -> None:
    config, state = _world_6_1()
    assert serialize_observation(observe(config, state)) == GOLDEN_6_1
    assert GOLDEN_6_1 in DOC.read_text()  # the documented string is this exact one


def test_golden_example_unlocked_door_gives_same_string() -> None:
    config, state = _world_6_1(door_locked=False)
    assert serialize_observation(observe(config, state)) == GOLDEN_6_1


# =============================================================================
# 8. Parser rejection
# =============================================================================

VALID = GOLDEN_6_1
_SYMS = VALID.split(" ")


def _replace(i: int, symbol: str) -> str:
    syms = list(_SYMS)
    syms[i] = symbol
    return " ".join(syms)


SYNTAX_ERRORS = {
    "empty": "",
    "25 symbols": " ".join(_SYMS[:-1]),
    "27 symbols": VALID + " INV_NONE",
    "unknown symbol": _replace(3, "LAVA"),
    "non-canonical colors": _replace(12, "FLOOR_P_GRAY_BLACK"),
    "inventory symbol in a cell slot": _replace(5, "INV_NONE"),
    "cell symbol in inventory slot": _replace(25, "WALL"),
    "lowercase": VALID.lower(),
    "double space": VALID.replace(" ", "  ", 1),
    "trailing space": VALID + " ",
    "leading space": " " + VALID,
    "newline": VALID + "\n",
    "tab separator": VALID.replace(" ", "\t", 1),
    "lock word": _replace(16, "DOOR_GRAY_LOCKED"),
}


@pytest.mark.parametrize("text", SYNTAX_ERRORS.values(), ids=SYNTAX_ERRORS.keys())
def test_parser_rejects_syntax_errors(text: str) -> None:
    with pytest.raises(ObservationParseError, match="^syntax"):
        parse_observation(text)


SEMANTIC_ERRORS = {
    "player at 11, not 12": " ".join(_SYMS[:11] + ["FLOOR_P", "FLOOR_BLACK_GRAY"] + _SYMS[13:]),
    "two players": _replace(11, "FLOOR_P"),
    "black visible twice": _replace(21, "SAFE_OPEN_BLACK"),
    "white carried and on ground": _replace(22, "FLOOR_WHITE"),
}


@pytest.mark.parametrize("text", SEMANTIC_ERRORS.values(), ids=SEMANTIC_ERRORS.keys())
def test_parser_rejects_semantic_errors(text: str) -> None:
    assert EBNF.fullmatch(text)  # well-formed: only the semantics are wrong
    with pytest.raises(ObservationParseError, match="^semantics"):
        parse_observation(text)


def test_parse_error_is_a_value_error() -> None:
    assert issubclass(ObservationParseError, ValueError)
