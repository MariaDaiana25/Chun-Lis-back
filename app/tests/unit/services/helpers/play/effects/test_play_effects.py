"""
Tests unitarios para los efectos de play (play_effects.py).

Testea las funciones de efectos de jugar sets:
- apply_new_set()
- process_new_set()
- process_existing_set()
- _replenish_hand_async()
"""

import pytest
from unittest.mock import MagicMock

from app.tests.mocks.factories import make_player, make_hand, make_game
from app.services.helpers.play.effects.play_effects import (
    apply_new_set,
    process_new_set,
    process_existing_set,
    _replenish_hand_async as replenish_hand_async
)
from app.schemas.schemas import PlaySetRequest
from app.services.exceptions import GameError


# =====================================================================
# TESTS: apply_new_set
# =====================================================================

def test_apply_new_set_removes_cards_and_appends_set():
    """apply_new_set debe remover cartas de la mano y crear el set en played_sets."""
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


# =====================================================================
# TESTS: process_new_set
# =====================================================================

def test_process_new_set_replenishes_cartas_por_levantar():
    """process_new_set debe configurar cartas_por_levantar después de jugar un set."""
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


# =====================================================================
# TESTS: process_existing_set
# =====================================================================

@pytest.mark.asyncio
async def test_process_existing_set_add_to_own_set():
    """process_existing_set debe permitir añadir cartas al propio set."""
    player = make_player(1, "P1", "g1")
    hand = make_hand(1, "g1", cards=["Mr Satterthwaite", "C2", "C3", "C4", "C5", "C6"]) 
    target_set = {"type": "Mr Satterthwaite", "player_id": player.id, "cards": ["Mr Satterthwaite"]}
    game = make_game("g1", players=[player], deck=[], played_sets=[target_set])

    request = PlaySetRequest(game_id=game.id, player_id=player.id, card_ids=["Mr Satterthwaite"]) 

    result = await process_existing_set(game, hand, player, request, non_jokers=["Mr Satterthwaite"], jokers=[], target_idx=0, session=None)

    assert result["action"] == "add_to_own_set"
    assert "Mr Satterthwaite" in target_set["cards"] or "Mr Satterthwaite" in game.discard_pile
    assert game.turn_phase == "discard_and_end_turn"


@pytest.mark.asyncio
async def test_process_existing_set_add_ariadne_to_other():
    """process_existing_set debe permitir añadir Ariadne al set de otro jugador Y revelar secreto."""
    player = make_player(1, "P1", "g1")
    hand = make_hand(1, "g1", cards=["Ariadne Oliver", "C1", "C2", "C3", "C4", "C5"]) 
    # target set pertenece a otro jugador (id distinto) y es de tipo detective
    target_set = {"type": "Hercule Poirot", "player_id": 2, "cards": ["Hercule Poirot"]}
    game = make_game("g1", players=[player], deck=["X"], played_sets=[target_set])
    
    # Configurar secretos (necesario para Ariadne) - 3 por jugador como en el juego real
    game.secretos_por_jugador = {
        "1": [
            {"type": "Secret1", "value": 5},
            {"type": "Secret2", "value": 3},
            {"type": "Secret3", "value": 2}
        ],
        "2": [
            {"type": "Secret4", "value": 7},
            {"type": "Secret5", "value": 4},
            {"type": "Secret6", "value": 1}
        ]
    }
    game.revealed_secrets = {"1": [], "2": []}

    request = PlaySetRequest(
        game_id=game.id, 
        player_id=player.id, 
        card_ids=["Ariadne Oliver"], 
        target_set_index=0,
        effect_target_player_id=2,  # Dueño del set
        effect_secret_index=0  # Índice del secreto a revelar
    )

    # Crear el mock target_player y session
    target_player = make_player(2, "P2", "g1")
    target_player.revealed_secret_indexes = {"2": []}
    class DummySession:
        async def get(self, model, pk):
            return target_player

    session = DummySession()
    result = await process_existing_set(game, hand, player, request, non_jokers=["Ariadne Oliver"], jokers=[], target_idx=0, session=session)

    assert result["action"] == "add_ariadne_to_other"
    assert result["cards"] == ["Ariadne Oliver"]
    # Ariadne debe añadirse al set objetivo
    assert "Ariadne Oliver" in target_set["cards"]
    # La carta debe haberse quitado de la mano
    assert "Ariadne Oliver" not in hand.cards
    # Debe cambiar la fase
    assert game.turn_phase == "discard_and_end_turn"
    # Debe revelar el secreto del jugador 2
    assert "detective_effect" in result
    assert result["detective_effect"]["effect"] == "ariadne_oliver"
    assert result["detective_effect"]["target_player_id"] == 2
    assert 0 in target_player.revealed_secret_indexes["2"]  # Secreto revelado


@pytest.mark.asyncio
async def test_process_existing_set_ariadne_requires_secret_params():
    """process_existing_set debe fallar si Ariadne no incluye effect_target_player_id y effect_secret_index."""
    player = make_player(1, "P1", "g1")
    hand = make_hand(1, "g1", cards=["Ariadne Oliver", "C1", "C2", "C3", "C4", "C5"]) 
    target_set = {"type": "Hercule Poirot", "player_id": 2, "cards": ["Hercule Poirot"]}
    game = make_game("g1", players=[player], deck=["X"], played_sets=[target_set])
    
    # Configurar secretos - 3 por jugador como en el juego real
    game.secretos_por_jugador = {
        "1": [
            {"type": "Secret1", "value": 5},
            {"type": "Secret2", "value": 3},
            {"type": "Secret3", "value": 2}
        ],
        "2": [
            {"type": "Secret4", "value": 7},
            {"type": "Secret5", "value": 4},
            {"type": "Secret6", "value": 1}
        ]
    }
    game.revealed_secrets = {"1": [], "2": []}

    # Request SIN los parámetros de efecto
    request = PlaySetRequest(
        game_id=game.id, 
        player_id=player.id, 
        card_ids=["Ariadne Oliver"], 
        target_set_index=0
        # ❌ Falta effect_target_player_id y effect_secret_index
    )

    with pytest.raises(GameError) as excinfo:
        await process_existing_set(game, hand, player, request, non_jokers=["Ariadne Oliver"], jokers=[], target_idx=0, session=None)
    
    assert excinfo.value.code == 400
    assert "effect_target_player_id" in str(excinfo.value) or "effect_secret_index" in str(excinfo.value)


@pytest.mark.asyncio
async def test_process_existing_set_raises_when_no_played_sets():
    """process_existing_set debe fallar si no hay sets jugados."""
    player = make_player(1, "P1", "g1")
    hand = make_hand(1, "g1", cards=["C1", "C2", "C3", "C4", "C5", "C6"]) 
    game = make_game("g1", players=[player], deck=[], played_sets=[])
    request = PlaySetRequest(game_id=game.id, player_id=player.id, card_ids=["X"])

    with pytest.raises(GameError) as excinfo:
        await process_existing_set(game, hand, player, request, non_jokers=["X"], jokers=[], target_idx=0, session=None)

    assert excinfo.value.code == 409


@pytest.mark.asyncio
async def test_process_existing_set_invalid_target_idx_raises():
    """process_existing_set debe fallar con índice de set inválido."""
    player = make_player(1, "P1", "g1")
    hand = make_hand(1, "g1", cards=["C1"]) 
    target_set = {"type": "Mr Satterthwaite", "player_id": player.id, "cards": []}
    game = make_game("g1", players=[player], deck=[], played_sets=[target_set])
    request = PlaySetRequest(game_id=game.id, player_id=player.id, card_ids=["X"]) 

    with pytest.raises(GameError) as excinfo:
        await process_existing_set(game, hand, player, request, non_jokers=["X"], jokers=[], target_idx=5, session=None)

    assert excinfo.value.code == 409


@pytest.mark.asyncio
async def test_process_existing_set_rejects_jokers():
    """process_existing_set debe rechazar comodines al añadir a sets existentes."""
    player = make_player(1, "P1", "g1")
    hand = make_hand(1, "g1", cards=["C1"]) 
    target_set = {"type": "Mr Satterthwaite", "player_id": player.id, "cards": []}
    game = make_game("g1", players=[player], deck=[], played_sets=[target_set])
    request = PlaySetRequest(game_id=game.id, player_id=player.id, card_ids=["JOKER"]) 

    with pytest.raises(GameError) as excinfo:
        await process_existing_set(game, hand, player, request, non_jokers=[], jokers=["JOKER"], target_idx=0, session=None)

    assert excinfo.value.code == 400


@pytest.mark.asyncio
async def test_process_existing_set_add_to_own_set_invalid_type_raises():
    """process_existing_set debe rechazar cartas de tipo diferente al set."""
    player = make_player(1, "P1", "g1")
    hand = make_hand(1, "g1", cards=["A", "B", "C", "D", "E", "F"]) 
    target_set = {"type": "Hercule Poirot", "player_id": player.id, "cards": ["Hercule Poirot"]}
    game = make_game("g1", players=[player], deck=[], played_sets=[target_set])
    request = PlaySetRequest(game_id=game.id, player_id=player.id, card_ids=["Miss Marple"]) 

    with pytest.raises(GameError) as excinfo:
        await process_existing_set(game, hand, player, request, non_jokers=["Miss Marple"], jokers=[], target_idx=0, session=None)

    assert excinfo.value.code == 400


@pytest.mark.asyncio
async def test_process_existing_set_tommy_tuppence_compatibility(monkeypatch):
    """process_existing_set debe permitir añadir Tuppence a un set de Tommy (y viceversa)."""
    player = make_player(1, "P1", "g1")
    hand = make_hand(1, "g1", cards=["Tuppence Beresford", "C2", "C3", "C4", "C5", "C6"]) 
    target_set = {"type": "Tommy Beresford", "player_id": player.id, "cards": ["Tommy Beresford"]}
    game = make_game("g1", players=[player], deck=[], played_sets=[target_set])
    request = PlaySetRequest(game_id=game.id, player_id=player.id, card_ids=["Tuppence Beresford"]) 

    # patch add_cards_to_own_set to perform predictable mutation
    def fake_add_cards(game_arg, hand_arg, t_set, card_ids):
        t_set["cards"].extend(card_ids)
        for c in card_ids:
            try:
                hand_arg.cards.remove(c)
            except ValueError:
                pass

    monkeypatch.setattr("app.services.helpers.play.play_utils.add_cards_to_own_set", fake_add_cards)

    result = await process_existing_set(game, hand, player, request, non_jokers=["Tuppence Beresford"], jokers=[], target_idx=0, session=None)

    assert result["action"] == "add_to_own_set"
    assert "Tuppence Beresford" in target_set["cards"]


# =====================================================================
# TESTS: _replenish_hand_async
# =====================================================================

@pytest.mark.asyncio
async def test_replenish_hand_async_with_preference(monkeypatch):
    """_replenish_hand_async debe reponer cartas según preferencia (deck + draft)."""
    async def fake_draw_from_deck(game_id, req, session):
        m = MagicMock()
        m.added_card = "deck_card"
        return m

    async def fake_take_from_draft(req, session):
        m = MagicMock()
        m.taken_card = "draft_card"
        return m

    monkeypatch.setattr("app.services.card_service.draw_from_deck", fake_draw_from_deck)
    monkeypatch.setattr("app.services.game_service.take_card_from_draft_logic", fake_take_from_draft)

    drawn = await replenish_hand_async("g1", 1, session=None, needed=2, preferred_source=["deck", "draft"], draft_indexes=[0])

    assert drawn == ["deck_card", "draft_card"]


@pytest.mark.asyncio
async def test_replenish_hand_async_deck_only(monkeypatch):
    """_replenish_hand_async debe reponer solo del deck si no se especifica fuente."""
    calls = {"n": 0}

    async def fake_draw_from_deck(game_id, req, session):
        calls["n"] += 1
        m = MagicMock()
        m.added_card = f"deck_card_{calls['n']}"
        return m

    monkeypatch.setattr("app.services.card_service.draw_from_deck", fake_draw_from_deck)

    drawn = await replenish_hand_async("g1", 1, session=None, needed=3, preferred_source=None)

    assert drawn == ["deck_card_1", "deck_card_2", "deck_card_3"]


@pytest.mark.asyncio
async def test_replenish_hand_async_draft_only(monkeypatch):
    """_replenish_hand_async debe reponer solo del draft cuando se especifica."""
    calls = {"n": 0}

    async def fake_take_from_draft(req, session):
        calls["n"] += 1
        m = MagicMock()
        m.taken_card = f"draft_card_{calls['n']}"
        return m

    monkeypatch.setattr("app.services.game_service.take_card_from_draft_logic", fake_take_from_draft)

    drawn = await replenish_hand_async("g1", 1, session=None, needed=2, preferred_source='draft', draft_indexes=[0, 1])

    assert drawn == ["draft_card_1", "draft_card_2"]
