"""
Tests para validaciones de steal (steal_validations.py).
Testea validate_steal_request que valida precondiciones para robar sets con Another Victim.
"""
import pytest
from types import SimpleNamespace

from app.tests.mocks.factories import make_player, make_hand, make_game
from app.services.helpers.steal.validation import validate_steal_request
from app.services.exceptions import GameError


def test_validate_steal_request_success():
    player = make_player(1, "P1", "g1")
    player.game_id = "g1"
    player.name = "p1"
    hand = make_hand(1, "g1", cards=["Another Victim", "C1", "C2"]) 
    target_player = make_player(2, "P2", "g1")
    target_player.game_id = "g1"
    target_player.name = "p2"

    # partida en estado válido
    game = make_game("g1", players=[player, target_player], deck=[], played_sets=[{"player_id": target_player.id, "cards": ["A"], "type": "pair"}])
    game.started = True
    game.turn_order = [player.name, target_player.name]
    game.current_turn_index = 0
    game.turn_phase = "main_action"

    request = SimpleNamespace(set_index=0)

    # no debe lanzar excepción
    validate_steal_request(game, player, hand, request, target_player)


def test_validate_steal_request_missing_card_raises():
    player = make_player(1, "P1", "g1")
    player.game_id = "g1"
    player.name = "p1"
    hand = make_hand(1, "g1", cards=["C1", "C2"]) 
    target_player = make_player(2, "P2", "g1")
    target_player.game_id = "g1"
    target_player.name = "p2"

    game = make_game("g1", players=[player, target_player], deck=[], played_sets=[{"player_id": target_player.id, "cards": ["A"], "type": "pair"}])
    game.started = True
    game.turn_order = [player.name, target_player.name]
    game.current_turn_index = 0
    game.turn_phase = "main_action"

    request = SimpleNamespace(set_index=0)

    with pytest.raises(GameError) as exc:
        validate_steal_request(game, player, hand, request, target_player)

    assert "Debes jugar la carta 'Another Victim'" in str(exc.value)


def test_validate_steal_request_self_raises():
    player = make_player(1, "P1", "g1")
    player.game_id = "g1"
    player.name = "p1"
    hand = make_hand(1, "g1", cards=["Another Victim"]) 
    target_player = player  # intentar robarse a sí mismo

    game = make_game("g1", players=[player], deck=[], played_sets=[{"player_id": player.id, "cards": ["A"], "type": "pair"}])
    game.started = True
    game.turn_order = [player.name]
    game.current_turn_index = 0
    game.turn_phase = "main_action"

    request = SimpleNamespace(set_index=0)

    with pytest.raises(GameError) as exc:
        validate_steal_request(game, player, hand, request, target_player)

    assert "No puedes robarte a ti mismo" in str(exc.value)
