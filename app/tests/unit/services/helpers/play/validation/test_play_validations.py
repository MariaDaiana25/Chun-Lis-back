"""
Tests unitarios para validaciones de play (play_validations.py).

Testea la función validate_play_set_request().
"""
import pytest
from types import SimpleNamespace

from app.tests.mocks.factories import make_player, make_hand, make_game
from app.services.helpers.play.validation.play_validations import validate_play_set_request
from app.services.exceptions import GameError
from app.utils.set_utils import JOKER


# =====================================================================
# TESTS: validate_play_set_request
# =====================================================================

def test_rejects_cards_not_in_hand():
    """validate_play_set_request debe rechazar cartas que no están en la mano."""
    player = make_player(1, "P1", "g1")
    hand = make_hand(1, "g1", cards=["A", "B", "C"])
    game = make_game("g1", players=[player], deck=[], played_sets=[])

    # request contiene carta "X" que no está en la mano
    request = SimpleNamespace(card_ids=["X"], target_set_index=None)

    with pytest.raises(GameError) as exc:
        validate_play_set_request(game, player, hand, request)

    assert "No posees la carta" in str(exc.value)


def test_accepts_new_set_with_joker():
    """validate_play_set_request debe aceptar sets nuevos con comodines."""
    player = make_player(1, "P1", "g1")
    # mano con una carta válida + comodín
    hand = make_hand(1, "g1", cards=["Hercule Poirot", JOKER, "C1", "C2", "C3", "C4"])
    game = make_game("g1", players=[player], deck=[], played_sets=[])

    request = SimpleNamespace(card_ids=["Hercule Poirot", JOKER], target_set_index=None)

    non_jokers, jokers, first_type, target_idx = validate_play_set_request(game, player, hand, request)

    assert non_jokers == ["Hercule Poirot"]
    assert jokers == [JOKER]
    assert first_type == "Hercule Poirot"
    assert target_idx is None


def test_rejects_joker_only():
    """validate_play_set_request debe rechazar sets que solo tienen comodines."""
    player = make_player(1, "P1", "g1")
    hand = make_hand(1, "g1", cards=[JOKER, "C1", "C2", "C3", "C4", "C5"])
    game = make_game("g1", players=[player], deck=[], played_sets=[])

    request = SimpleNamespace(card_ids=[JOKER], target_set_index=None)

    with pytest.raises(GameError) as exc:
        validate_play_set_request(game, player, hand, request)

    assert "No se detectaron cartas válidas" in str(exc.value) or "No es posible jugar solo comodines" in str(exc.value)
