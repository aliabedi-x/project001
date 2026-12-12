from __future__ import annotations

import dataclasses

import pytest

from microworld.observation import (
    VIEW_SIZE,
    CellObservation,
    DoorView,
    Observation,
    SafeView,
)


def _view(**overrides: CellObservation) -> list[list[CellObservation]]:
    """5x5 of empty floor with the player at the center; overrides keyed 'r_c'."""
    view = [[CellObservation.floor() for _ in range(VIEW_SIZE)] for _ in range(VIEW_SIZE)]
    view[2][2] = CellObservation.floor(has_player=True)
    for key, cell in overrides.items():
        r, c = map(int, key.split("_"))
        view[r][c] = cell
    return view


# --- Acceptance criterion ----------------------------------------------------


def test_acceptance_player_two_keys_door_and_open_safe() -> None:
    player_cell = CellObservation.floor(has_player=True, ground_keys={"white", "gray"})
    door = CellObservation.door_cell("black", is_open=False)
    safe = CellObservation.safe_cell(is_open=True, stored_key="black")

    obs = Observation(
        local_view=_view(**{"2_2": player_cell, "2_1": door, "1_2": safe}),
        inventory=frozenset(),
    )

    assert obs.cell(0, 0).has_player
    assert obs.cell(0, 0).ground_keys == {"white", "gray"}
    assert obs.cell(0, -1).door == DoorView(color="black", is_open=False)
    assert obs.cell(-1, 0).safe == SafeView(is_open=True, stored_key="black")


def test_no_hidden_state_fields_exist() -> None:
    forbidden = {"is_locked", "door_id", "safe_id", "room_id", "pos", "countdown"}
    for cls in (CellObservation, DoorView, SafeView, Observation):
        names = {f.name for f in dataclasses.fields(cls)}
        assert not names & forbidden, (cls.__name__, names & forbidden)


def test_closed_safes_with_different_contents_are_indistinguishable() -> None:
    # The model cannot even express a closed safe's content.
    assert CellObservation.safe_cell(is_open=False) == CellObservation.safe_cell(is_open=False)
    with pytest.raises(ValueError):
        SafeView(is_open=False, stored_key="gray")


def test_open_empty_safe_differs_from_closed_safe() -> None:
    assert CellObservation.safe_cell(is_open=True) != CellObservation.safe_cell(is_open=False)


def test_ground_key_order_does_not_matter() -> None:
    a = CellObservation.floor(ground_keys={"white", "gray", "black"})
    b = CellObservation.floor(ground_keys={"black", "gray", "white"})
    assert a == b and hash(a) == hash(b)


def test_cells_and_observation_are_immutable() -> None:
    cell = CellObservation.wall()
    with pytest.raises(dataclasses.FrozenInstanceError):
        cell.kind = "FLOOR"  # type: ignore[misc]

    obs = Observation(local_view=_view(), inventory={"white"})
    assert isinstance(obs.local_view, tuple) and isinstance(obs.local_view[0], tuple)
    assert isinstance(obs.inventory, frozenset)


def test_empty_category() -> None:
    assert CellObservation.floor().is_empty
    assert not CellObservation.floor(has_player=True).is_empty
    assert not CellObservation.floor(ground_keys={"gray"}).is_empty
    assert not CellObservation.unknown().is_empty


# --- Invalid combinations are rejected ----------------------------------------


@pytest.mark.parametrize(
    "kwargs",
    [
        {"kind": "WALL", "has_player": True},
        {"kind": "UNKNOWN", "ground_keys": frozenset({"gray"})},
        {"kind": "DOOR"},  # door missing
        {"kind": "FLOOR", "door": DoorView("white", True)},
        {"kind": "SAFE", "safe": SafeView(True), "ground_keys": frozenset({"gray"})},
        {"kind": "FLOOR", "ground_keys": frozenset({"purple"})},
        {"kind": "EMPTY"},
    ],
)
def test_invalid_cell_combinations(kwargs: dict) -> None:
    with pytest.raises(ValueError):
        CellObservation(**kwargs)


def test_view_must_be_5x5() -> None:
    with pytest.raises(ValueError):
        Observation(local_view=_view()[:4], inventory=frozenset())


def test_player_must_be_at_center_only() -> None:
    off_center = _view(**{"2_2": CellObservation.floor(), "0_0": CellObservation.floor(has_player=True)})
    with pytest.raises(ValueError):
        Observation(local_view=off_center, inventory=frozenset())

    two_players = _view(**{"0_0": CellObservation.floor(has_player=True)})
    with pytest.raises(ValueError):
        Observation(local_view=two_players, inventory=frozenset())


def test_key_cannot_be_both_carried_and_visible() -> None:
    view = _view(**{"0_0": CellObservation.floor(ground_keys={"gray"})})
    with pytest.raises(ValueError):
        Observation(local_view=view, inventory={"gray"})


def test_key_cannot_be_visible_twice() -> None:
    view = _view(
        **{
            "0_0": CellObservation.floor(ground_keys={"gray"}),
            "0_1": CellObservation.safe_cell(is_open=True, stored_key="gray"),
        }
    )
    with pytest.raises(ValueError):
        Observation(local_view=view, inventory=frozenset())
