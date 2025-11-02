import pytest
from unittest.mock import MagicMock

from app.tests.mocks.play_set_factories import make_player, make_hand, make_game
from app.services.helpers.play.play_set_helpers import (
    apply_new_set,
    process_new_set,
    process_add_to_own_set,
    process_add_ariadne,
    process_existing_set,
    replenish_hand_async,
)
from app.schemas.schemas import PlaySetRequest


def test_apply_new_set_removes_cards_and_appends_set():
    player = make_player(1, "P1", "g1")
    hand = make_hand(1, "g1", cards=["A", "B", "C", "D", "E", "F"]) 
    game = make_game("g1", players=[player], deck=["X", "Y"], played_sets=[])

    set_entry = apply_new_set(game, hand, player, ["A", "B"], first_type="A")

    assert set_entry["type"] == "A"
    assert "A" not in hand.cards
    assert "B" not in hand.cards
    assert len(game.played_sets) == 1
    assert game.played_sets[0] is set_entry
    assert hasattr(game, "table_cards")


def test_process_new_set_replenishes_cartas_por_levantar():
    player = make_player(1, "P1", "g1")
    # Empezamos con 6 cartas, se jugarán 2 -> quedan 4 -> hacen falta 2
    hand = make_hand(1, "g1", cards=["Mr Satterthwaite", "Harley Quin Wildcard", "C1", "C2", "C3", "C4"]) 
    game = make_game("g1", players=[player], deck=["X", "Y"], played_sets=[])

    request = PlaySetRequest(game_id=game.id, player_id=player.id, card_ids=["Mr Satterthwaite", "Harley Quin Wildcard"])

    process_new_set(game, hand, player, request, first_type="Mr Satterthwaite")

    # después de jugar 2 cartas, la mano debe tener 4 cartas y cartas_por_levantar debe ser 2
    assert len(hand.cards) == 4
    assert str(player.id) in game.cartas_por_levantar
    assert game.cartas_por_levantar[str(player.id)] == 2


def test_process_add_to_own_set_updates_set_and_discard():
    player = make_player(1, "P1", "g1")
    hand = make_hand(1, "g1", cards=["Mr Satterthwaite", "C1", "C2", "C3", "C4", "C5"]) 
    target_set = {"type": "Mr Satterthwaite", "player_id": player.id, "cards": ["Mr Satterthwaite"]}
    game = make_game("g1", players=[player], deck=["X"], played_sets=[target_set])

    process_add_to_own_set(game, hand, target_set, ["Mr Satterthwaite"])

    assert "Mr Satterthwaite" not in hand.cards
    assert "Mr Satterthwaite" in game.discard_pile
    assert "Mr Satterthwaite" in target_set["cards"]
    assert game.turn_phase == "discard_and_end_turn"


def test_process_add_ariadne_removes_card_and_adds_table_card():
    player = make_player(1, "P1", "g1")
    hand = make_hand(1, "g1", cards=["Another Victim", "C1", "C2", "C3", "C4", "C5"]) 
    target_set = {"type": "Miss Marple", "player_id": 2, "cards": ["Miss Marple", "Miss Marple"]}
    game = make_game("g1", players=[player], deck=["X"], played_sets=[target_set])

    process_add_ariadne(game, hand, target_set, player)

    assert "Another Victim" not in hand.cards
    assert any(entry.get("card") == "Another Victim" for entry in getattr(game, "table_cards", []))
    assert game.turn_phase == "discard_and_end_turn"


@pytest.mark.asyncio
async def test_process_existing_set_add_to_own_set():
    player = make_player(1, "P1", "g1")
    hand = make_hand(1, "g1", cards=["C1", "C2", "C3", "C4", "C5", "C6"]) 
    target_set = {"type": "Mr Satterthwaite", "player_id": player.id, "cards": []}
    game = make_game("g1", players=[player], deck=[], played_sets=[target_set])

    request = PlaySetRequest(game_id=game.id, player_id=player.id, card_ids=["Mr Satterthwaite"]) 

    # simular las listas non_jokers y jokers tal como las devolvería la función de clasificación
    result = await process_existing_set(game, hand, player, request, non_jokers=["Mr Satterthwaite"], jokers=[], target_idx=0, session=None)

    assert result["action"] == "add_to_own_set"
    assert "Mr Satterthwaite" in target_set["cards"] or "Mr Satterthwaite" in game.discard_pile
    assert game.turn_phase == "discard_and_end_turn"


@pytest.mark.asyncio
async def test_replenish_hand_async_with_preference(monkeypatch):
    # Parchear draw_from_deck y take_card_from_draft_logic que usa replenish_hand_async
    async def fake_draw_from_deck(game_id, req, session):
        m = MagicMock()
        m.added_card = "deck_card"
        return m

    async def fake_take_from_draft(req, session):
        m = MagicMock()
        m.taken_card = "draft_card"
        return m

    monkeypatch.setattr("app.services.helpers.play.play_set_helpers.draw_from_deck", fake_draw_from_deck)
    monkeypatch.setattr("app.services.game_service.take_card_from_draft_logic", fake_take_from_draft)

    drawn = await replenish_hand_async("g1", 1, session=None, needed=2, preferred_source=["deck", "draft"], draft_indexes=[0])

    assert drawn == ["deck_card", "draft_card"]


@pytest.mark.asyncio
async def test_process_existing_set_add_ariadne_to_other():
    # Preparar jugador que juega Ariadne y objetivo propietario del set
    player = make_player(1, "P1", "g1")
    hand = make_hand(1, "g1", cards=["Ariadne Oliver", "C1", "C2", "C3", "C4", "C5"]) 
    # target set pertenece a otro jugador (id distinto) y es de tipo detective
    target_set = {"type": "Hercule Poirot", "player_id": 2, "cards": ["Hercule Poirot"]}
    game = make_game("g1", players=[player], deck=["X"], played_sets=[target_set])

    # request simulado
    request = PlaySetRequest(game_id=game.id, player_id=player.id, card_ids=["Ariadne Oliver"], target_set_index=0)

    # Llamada: no session, no preferencia -> debe setear cartas_por_levantar si hace falta
    result = await process_existing_set(game, hand, player, request, non_jokers=["Ariadne Oliver"], jokers=[], target_idx=0, session=None)

    assert result["action"] == "add_ariadne_to_other"
    assert result["cards"] == ["Ariadne Oliver"]
    # Ariadne debe añadirse al set objetivo
    assert "Ariadne Oliver" in target_set["cards"]
    # La carta debe haberse quitado de la mano
    assert "Ariadne Oliver" not in hand.cards
    # Debe cambiar la fase
    assert game.turn_phase == "discard_and_end_turn"
    # Si la mano quedó con menos de 6 cartas, debe quedar registrada la cantidad a levantar
    needed = 6 - len(hand.cards)
    if needed > 0:
        assert hasattr(game, "cartas_por_levantar")
        assert str(player.id) in game.cartas_por_levantar
