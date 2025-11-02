import pytest
from types import SimpleNamespace

from app.tests.mocks.play_set_factories import make_player, make_hand, make_game
from app.services.helpers.validation.validation_helpers import validate_play_set_request
from app.services.exceptions import GameError
from app.utils.set_utils import JOKER


def test_rejects_cards_not_in_hand():
    player = make_player(1, "P1", "g1")
    hand = make_hand(1, "g1", cards=["A", "B", "C"])
    game = make_game("g1", players=[player], deck=[], played_sets=[])

    # request contiene carta "X" que no está en la mano
    request = SimpleNamespace(card_ids=["X"], target_set_index=None)

    with pytest.raises(GameError) as exc:
        validate_play_set_request(game, player, hand, request)

    assert "No posees la carta" in str(exc.value)


def test_accepts_new_set_with_joker():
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
    player = make_player(1, "P1", "g1")
    hand = make_hand(1, "g1", cards=[JOKER, "C1", "C2", "C3", "C4", "C5"])
    game = make_game("g1", players=[player], deck=[], played_sets=[])

    request = SimpleNamespace(card_ids=[JOKER], target_set_index=None)

    with pytest.raises(GameError) as exc:
        validate_play_set_request(game, player, hand, request)

    assert "No se detectaron cartas válidas" in str(exc.value) or "No es posible jugar solo comodines" in str(exc.value)


def test_validate_steal_request_success():
    from types import SimpleNamespace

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
    from app.services.helpers.validation.validation_helpers import validate_steal_request
    validate_steal_request(game, player, hand, request, target_player)


def test_validate_steal_request_missing_card_raises():
    from types import SimpleNamespace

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

    from app.services.helpers.validation.validation_helpers import validate_steal_request
    with pytest.raises(GameError) as exc:
        validate_steal_request(game, player, hand, request, target_player)

    assert "Debes jugar la carta 'Another Victim'" in str(exc.value)


def test_validate_steal_request_self_raises():
    from types import SimpleNamespace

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

    from app.services.helpers.validation.validation_helpers import validate_steal_request
    with pytest.raises(GameError) as exc:
        validate_steal_request(game, player, hand, request, target_player)

    assert "No puedes robarte a ti mismo" in str(exc.value)
