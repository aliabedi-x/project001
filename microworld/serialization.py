"""Canonical text serialization of observations: grammar `obs-text-v1`.

Specified in `observation-serialization-v1.md`. This module produces and
parses *grammar symbols* only. Mapping symbols to model token IDs, action
symbols and trajectory framing belong to the dataset/tokenization stage.

Design:
- `_encode_cell` / `_encode_inventory` define the symbol for each value.
- The vocabulary is built by applying them to an explicit enumeration of
  every valid value, in a fixed order. Two fixed mappings (value -> symbol,
  symbol -> value) are derived from that, and import fails if they are not
  a bijection.
- Decoding is a table lookup. Symbol names are never interpreted by
  splitting on "_".
- Colors are always ordered by the fixed tuple CANONICAL_COLOR_ORDER, never
  by iterating a set.
"""

from __future__ import annotations

import re
from itertools import combinations
from types import MappingProxyType
from typing import Mapping

from microworld.config import KeyColor
from microworld.observation import VIEW_SIZE, CellObservation, Observation

OBS_GRAMMAR_VERSION = "obs-text-v1"
CANONICAL_COLOR_ORDER: tuple[KeyColor, ...] = ("black", "white", "gray")
SYMBOLS_PER_OBSERVATION = VIEW_SIZE * VIEW_SIZE + 1  # 25 cells + inventory = 26
SEPARATOR = " "


class ObservationParseError(ValueError):
    """Raised when a string is not the serialization of a valid Observation."""


# -----------------------------------------------------------------------------
# Encoders (the definition of each symbol, spec doc §5)
# -----------------------------------------------------------------------------


def _colors_part(colors: frozenset[KeyColor]) -> str:
    """Canonical-order color list, e.g. {gray, black} -> 'BLACK_GRAY'."""
    return "_".join(c.upper() for c in CANONICAL_COLOR_ORDER if c in colors)


def _encode_cell(cell: CellObservation) -> str:
    if cell.kind == "UNKNOWN":
        return "UNK"
    if cell.kind == "WALL":
        return "WALL"
    if cell.kind == "FLOOR":
        symbol = "FLOOR_P" if cell.has_player else "FLOOR"
        if cell.ground_keys:
            symbol += "_" + _colors_part(cell.ground_keys)
        return symbol
    if cell.kind == "DOOR":
        assert cell.door is not None
        return f"DOOR_{cell.door.color.upper()}_{'OPEN' if cell.door.is_open else 'CLOSED'}"
    if cell.kind == "SAFE":
        assert cell.safe is not None
        if not cell.safe.is_open:
            return "SAFE_CLOSED"
        if cell.safe.stored_key is None:
            return "SAFE_OPEN_EMPTY"
        return f"SAFE_OPEN_{cell.safe.stored_key.upper()}"
    raise ValueError(f"Unknown cell kind: {cell.kind!r}")


def _encode_inventory(inventory: frozenset[KeyColor]) -> str:
    return "INV_" + _colors_part(inventory) if inventory else "INV_NONE"


# -----------------------------------------------------------------------------
# Enumeration of every valid value, in a fixed order (spec doc §3)
# -----------------------------------------------------------------------------


def _color_subsets() -> tuple[frozenset[KeyColor], ...]:
    """All 8 subsets, by size then canonical order: {}, {b}, {w}, {g}, {b,w}, ..."""
    return tuple(
        frozenset(combo)
        for size in range(len(CANONICAL_COLOR_ORDER) + 1)
        for combo in combinations(CANONICAL_COLOR_ORDER, size)
    )


def _all_valid_cells() -> tuple[CellObservation, ...]:
    cells: list[CellObservation] = [CellObservation.unknown(), CellObservation.wall()]
    for has_player in (False, True):
        for keys in _color_subsets():
            cells.append(CellObservation.floor(has_player=has_player, ground_keys=keys))
    for color in CANONICAL_COLOR_ORDER:
        for is_open in (True, False):
            cells.append(CellObservation.door_cell(color, is_open))
    cells.append(CellObservation.safe_cell(is_open=False))
    cells.append(CellObservation.safe_cell(is_open=True, stored_key=None))
    for color in CANONICAL_COLOR_ORDER:
        cells.append(CellObservation.safe_cell(is_open=True, stored_key=color))
    return tuple(cells)


def _bijection(values: tuple, encode) -> tuple[Mapping, Mapping, tuple[str, ...]]:  # type: ignore[type-arg]
    forward = {v: encode(v) for v in values}
    symbols = tuple(forward[v] for v in values)
    if len(forward) != len(values) or len(set(symbols)) != len(symbols):
        raise AssertionError("Vocabulary is not a bijection")
    backward = {s: v for v, s in forward.items()}
    return MappingProxyType(forward), MappingProxyType(backward), symbols


_ALL_CELLS = _all_valid_cells()
_ALL_INVENTORIES = _color_subsets()

CELL_TO_SYMBOL: Mapping[CellObservation, str]
SYMBOL_TO_CELL: Mapping[str, CellObservation]
CELL_TO_SYMBOL, SYMBOL_TO_CELL, CELL_SYMBOLS = _bijection(_ALL_CELLS, _encode_cell)

INVENTORY_TO_SYMBOL: Mapping[frozenset[KeyColor], str]
SYMBOL_TO_INVENTORY: Mapping[str, frozenset[KeyColor]]
INVENTORY_TO_SYMBOL, SYMBOL_TO_INVENTORY, INVENTORY_SYMBOLS = _bijection(_ALL_INVENTORIES, _encode_inventory)

VOCABULARY: tuple[str, ...] = CELL_SYMBOLS + INVENTORY_SYMBOLS

if len(CELL_SYMBOLS) != 29 or len(INVENTORY_SYMBOLS) != 8 or len(set(VOCABULARY)) != 37:
    raise AssertionError("obs-text-v1 vocabulary must be 29 + 8 = 37 distinct symbols")


# -----------------------------------------------------------------------------
# Serialize / parse
# -----------------------------------------------------------------------------


def serialize_observation(obs: Observation) -> str:
    """Row-major 25 cell symbols, then the inventory symbol, joined by one space."""
    symbols = [CELL_TO_SYMBOL[cell] for row in obs.local_view for cell in row]
    symbols.append(INVENTORY_TO_SYMBOL[obs.inventory])
    return SEPARATOR.join(symbols)


_SYNTAX = re.compile(r"[A-Z_]+(?: [A-Z_]+)*")


def parse_observation(text: str) -> Observation:
    """Inverse of serialize_observation, defined only on its image.

    Phase 1 (syntax): characters, single-space separation, symbol count, and
    vocabulary membership per position. Phase 2 (semantics): construct the
    Observation and let its invariants decide validity.
    """
    # Phase 1 — syntactic validation.
    if not isinstance(text, str) or _SYNTAX.fullmatch(text) is None:
        raise ObservationParseError(
            "syntax: expected uppercase symbols separated by single spaces, "
            "with no leading/trailing whitespace"
        )
    symbols = text.split(SEPARATOR)
    if len(symbols) != SYMBOLS_PER_OBSERVATION:
        raise ObservationParseError(
            f"syntax: expected {SYMBOLS_PER_OBSERVATION} symbols, got {len(symbols)}"
        )
    for i, symbol in enumerate(symbols[:-1]):
        if symbol not in SYMBOL_TO_CELL:
            raise ObservationParseError(f"syntax: symbol {i} {symbol!r} is not a cell symbol")
    if symbols[-1] not in SYMBOL_TO_INVENTORY:
        raise ObservationParseError(f"syntax: last symbol {symbols[-1]!r} is not an inventory symbol")

    cells = [SYMBOL_TO_CELL[s] for s in symbols[:-1]]
    view = tuple(tuple(cells[r * VIEW_SIZE : (r + 1) * VIEW_SIZE]) for r in range(VIEW_SIZE))
    inventory = SYMBOL_TO_INVENTORY[symbols[-1]]

    # Phase 2 — semantic validation via the data model's own invariants.
    try:
        return Observation(local_view=view, inventory=inventory)
    except ValueError as exc:
        raise ObservationParseError(f"semantics: {exc}") from exc
