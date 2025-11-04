"""
Tests unitarios para el servicio de eventos (event_service.py)

Cubre los casos principales de cada carta de evento.
"""
import pytest
from unittest.mock import AsyncMock, MagicMock
from types import SimpleNamespace

from app.services.event_service import play_event_card_logic
from app.services.exceptions import GameError
from app.schemas.event_schema import PlayEventRequest


# =====================================================================
# FIXTURES Y HELPERS
# =====================================================================

def make_player(id, name, game_id):
    """Factory para crear un mock de Player"""
    player = MagicMock()
    player.id = id
    player.name = name
    player.game_id = game_id
    player.is_in_social_disgrace = False
    player.revealed_secrets = {}
    return player


def make_hand(player_id, game_id, cards):
    """Factory para crear un mock de Hand"""
    hand = MagicMock()
    hand.id = 1
    hand.player_id = player_id
    hand.game_id = game_id
    hand.cards = cards
    return hand


def make_game(game_id, started=True, players=None):
    """Factory para crear un mock de Game"""
    game = MagicMock()
    game.id = game_id
    game.started = started
    game.players = players or []
    game.turn_order = [p.name for p in (players or [])]
    game.current_turn_index = 0
    game.turn_phase = "main_action"
    game.deck = ["C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8", "C9", "C10"]
    game.discard_pile = ["D1", "D2", "D3", "D4", "D5", "D6", "D7", "D8"]
    game.played_sets = []
    game.table_cards = []
    game.secretos_por_jugador = {}
    return game


def make_session_for_entities(game, player, hand, target_player=None):
    """Factory para crear un mock de AsyncSession"""
    session = AsyncMock()
    
    # Mock para select(Game)
    mock_game_result = MagicMock()
    mock_game_result.scalars.return_value.first.return_value = game
    
    # Mock para select(Hand)
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand
    
    # Mock para session.get (Player)
    def mock_get(model, id):
        if id == player.id:
            return player
        if target_player and id == target_player.id:
            return target_player
        return None
    
    session.get = AsyncMock(side_effect=mock_get)
    session.execute = AsyncMock(side_effect=[mock_game_result, mock_hand_result])
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    
    return session


# =====================================================================
# TESTS - VALIDACIONES GENERALES
# =====================================================================

@pytest.mark.asyncio
async def test_play_event_game_not_started():
    """No se puede jugar evento si la partida no ha comenzado"""
    player = make_player(1, "Ana", "g1")
    hand = make_hand(1, "g1", ["Cards off the table"])
    game = make_game("g1", started=False, players=[player])
    
    request = PlayEventRequest(
        player_id=1,
        game_id="g1",
        event_card_name="Cards off the table",
        extra_data={"target_player_id": 2}
    )
    
    session = make_session_for_entities(game, player, hand)
    
    with pytest.raises(GameError) as exc:
        await play_event_card_logic(request, session)
    
    assert "no ha comenzado" in str(exc.value).lower()


@pytest.mark.asyncio
async def test_play_event_not_players_turn():
    """No se puede jugar evento si no es el turno del jugador"""
    player1 = make_player(1, "Ana", "g1")
    player2 = make_player(2, "Bruno", "g1")
    hand = make_hand(1, "g1", ["Cards off the table"])
    game = make_game("g1", started=True, players=[player1, player2])
    game.current_turn_index = 1  # Es turno de Bruno, no Ana
    
    request = PlayEventRequest(
        player_id=1,
        game_id="g1",
        event_card_name="Cards off the table",
        extra_data={"target_player_id": 2}
    )
    
    session = make_session_for_entities(game, player1, hand)
    
    with pytest.raises(GameError) as exc:
        await play_event_card_logic(request, session)
    
    assert "no es tu turno" in str(exc.value).lower()


@pytest.mark.asyncio
async def test_play_event_card_not_in_hand():
    """No se puede jugar evento si no se tiene la carta"""
    player = make_player(1, "Ana", "g1")
    hand = make_hand(1, "g1", ["Other Card"])  # No tiene el evento
    game = make_game("g1", started=True, players=[player])
    
    request = PlayEventRequest(
        player_id=1,
        game_id="g1",
        event_card_name="Cards off the table",
        extra_data={"target_player_id": 2}
    )
    
    session = make_session_for_entities(game, player, hand)
    
    with pytest.raises(GameError) as exc:
        await play_event_card_logic(request, session)
    
    assert "no tienes la carta" in str(exc.value).lower()


@pytest.mark.asyncio
async def test_play_event_wrong_phase():
    """No se puede jugar evento fuera de main_action"""
    player = make_player(1, "Ana", "g1")
    hand = make_hand(1, "g1", ["Cards off the table"])
    game = make_game("g1", started=True, players=[player])
    game.turn_phase = "discard_and_end_turn"  # Fase incorrecta
    
    request = PlayEventRequest(
        player_id=1,
        game_id="g1",
        event_card_name="Cards off the table",
        extra_data={"target_player_id": 2}
    )
    
    session = make_session_for_entities(game, player, hand)
    
    with pytest.raises(GameError) as exc:
        await play_event_card_logic(request, session)
    
    assert "fase principal" in str(exc.value).lower()


# =====================================================================
# TESTS - CARDS OFF THE TABLE
# =====================================================================

@pytest.mark.asyncio
async def test_cards_off_the_table_success(monkeypatch):
    """Cards off the table: descarta todos los 'Not so fast' del objetivo"""
    player = make_player(1, "Ana", "g1")
    target = make_player(2, "Bruno", "g1")
    target_hand = make_hand(2, "g1", ["Not so fast", "Not so fast", "Card1", "Not so fast"])
    hand = make_hand(1, "g1", ["Cards off the table", "Card2"])
    game = make_game("g1", started=True, players=[player, target])
    
    request = PlayEventRequest(
        player_id=1,
        game_id="g1",
        event_card_name="Cards off the table",
        extra_data={"target_player_id": 2}
    )
    
    # Mock session más completo
    session = AsyncMock()
    
    # Mock para Game
    mock_game_result = MagicMock()
    mock_game_result.scalars.return_value.first.return_value = game
    
    # Mock para Hand (jugador actual)
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand
    
    # Mock para Hand (target player) - segunda llamada a execute
    mock_target_hand_result = MagicMock()
    mock_target_hand_result.scalars.return_value.first.return_value = target_hand
    
    session.execute = AsyncMock(side_effect=[
        mock_game_result,
        mock_hand_result,
        mock_target_hand_result  # Para la mano del target
    ])
    
    def mock_get(model, id):
        if id == 1:
            return player
        if id == 2:
            return target
        return None
    
    session.get = AsyncMock(side_effect=mock_get)
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    
    # Mock broadcast
    from app.utils import websockets_manager
    mock_broadcast = AsyncMock()
    monkeypatch.setattr(websockets_manager.manager, "broadcast", mock_broadcast)
    
    # Ejecutar
    response = await play_event_card_logic(request, session)
    
    # Validaciones
    assert response.success is True
    assert response.event_card_name == "Cards off the table"
    assert response.effect_applied["cards_discarded"] == 3
    assert "Not so fast" not in target_hand.cards
    assert "Card1" in target_hand.cards  # Las otras cartas permanecen


# =====================================================================
# TESTS - ANOTHER VICTIM
# =====================================================================

@pytest.mark.asyncio
async def test_another_victim_success(monkeypatch):
    """Another Victim: roba un set de otro jugador"""
    player = make_player(1, "Ana", "g1")
    target = make_player(2, "Bruno", "g1")
    hand = make_hand(1, "g1", ["Another Victim", "Card1"])
    game = make_game("g1", started=True, players=[player, target])
    
    # Set existente que pertenece a Bruno
    game.played_sets = [
        {
            "player_id": 2,
            "player_name": "Bruno",
            "type": "Hercule Poirot",
            "cards": ["Hercule Poirot", "Hercule Poirot"]
        }
    ]
    
    request = PlayEventRequest(
        player_id=1,
        game_id="g1",
        event_card_name="Another Victim",
        extra_data={"target_player_id": 2, "set_index": 0}
    )
    
    session = make_session_for_entities(game, player, hand, target)
    
    # Mock broadcast
    from app.utils import websockets_manager
    mock_broadcast = AsyncMock()
    monkeypatch.setattr(websockets_manager.manager, "broadcast", mock_broadcast)
    
    # Ejecutar
    response = await play_event_card_logic(request, session)
    
    # Validaciones
    assert response.success is True
    assert game.played_sets[0]["player_id"] == 1  # Ahora pertenece a Ana
    assert game.played_sets[0]["player_name"] == "Ana"
    assert game.played_sets[0]["stolen"] is True
    assert game.played_sets[0]["stolen_from"] == 2


@pytest.mark.asyncio
async def test_another_victim_cannot_steal_own_set():
    """No puedes robarte tu propio set con Another Victim"""
    player = make_player(1, "Ana", "g1")
    hand = make_hand(1, "g1", ["Another Victim"])
    game = make_game("g1", started=True, players=[player])
    
    game.played_sets = [
        {
            "player_id": 1,
            "player_name": "Ana",
            "type": "Miss Marple",
            "cards": ["Miss Marple", "Miss Marple"]
        }
    ]
    
    request = PlayEventRequest(
        player_id=1,
        game_id="g1",
        event_card_name="Another Victim",
        extra_data={"target_player_id": 1, "set_index": 0}
    )
    
    session = make_session_for_entities(game, player, hand)
    
    with pytest.raises(GameError) as exc:
        await play_event_card_logic(request, session)
    
    assert "no puedes robarte" in str(exc.value).lower()


# =====================================================================
# TESTS - LOOK INTO THE ASHES
# =====================================================================

@pytest.mark.asyncio
async def test_look_into_ashes_phase_selection(monkeypatch):
    """Look into the ashes fase 1: retorna las 5 cartas disponibles"""
    player = make_player(1, "Ana", "g1")
    hand = make_hand(1, "g1", ["Look into the ashes"])
    game = make_game("g1", started=True, players=[player])
    game.discard_pile = ["D1", "D2", "D3", "D4", "D5", "D6", "D7", "D8"]
    
    request = PlayEventRequest(
        player_id=1,
        game_id="g1",
        event_card_name="Look into the ashes",
        extra_data={}  # Sin selección
    )
    
    session = make_session_for_entities(game, player, hand)
    
    # Mock broadcast
    from app.utils import websockets_manager
    mock_broadcast = AsyncMock()
    monkeypatch.setattr(websockets_manager.manager, "broadcast", mock_broadcast)
    
    response = await play_event_card_logic(request, session)
    
    # Validaciones
    assert response.success is True
    assert response.effect_applied["phase"] == "selection"
    assert len(response.effect_applied["available_cards"]) == 5
    assert response.effect_applied["available_cards"] == ["D4", "D5", "D6", "D7", "D8"]


@pytest.mark.asyncio
async def test_look_into_ashes_phase_completed(monkeypatch):
    """Look into the ashes fase 2: toma la carta seleccionada"""
    player = make_player(1, "Ana", "g1")
    hand = make_hand(1, "g1", ["Look into the ashes", "C1", "C2"])
    game = make_game("g1", started=True, players=[player])
    game.discard_pile = ["D1", "D2", "D3", "D4", "D5", "D6", "D7", "D8"]
    
    request = PlayEventRequest(
        player_id=1,
        game_id="g1",
        event_card_name="Look into the ashes",
        extra_data={"card_selection": "D6"}
    )
    
    session = make_session_for_entities(game, player, hand)
    
    # Mock broadcast
    from app.utils import websockets_manager
    mock_broadcast = AsyncMock()
    monkeypatch.setattr(websockets_manager.manager, "broadcast", mock_broadcast)
    
    response = await play_event_card_logic(request, session)
    
    # Validaciones
    assert response.success is True
    assert response.effect_applied["phase"] == "completed"
    assert response.effect_applied["card_taken"] == "D6"
    assert "D6" in hand.cards
    assert "D6" not in game.discard_pile


# =====================================================================
# TESTS - AND THEN THERE WAS ONE MORE
# =====================================================================

@pytest.mark.asyncio
async def test_and_then_there_was_one_more_removes_social_disgrace(monkeypatch):
    """And then there was one more: remueve desgracia social al agregar secreto"""
    player = make_player(1, "Ana", "g1")
    target = make_player(2, "Bruno", "g1")
    target.is_in_social_disgrace = True
    target.revealed_secrets = {"2": ["Secret"]}
    
    hand = make_hand(1, "g1", ["And then there was one more..."])
    game = make_game("g1", started=True, players=[player, target])
    game.secretos_por_jugador = {"2": []}  # Sin secretos ocultos
    
    request = PlayEventRequest(
        player_id=1,
        game_id="g1",
        event_card_name="And then there was one more...",
        extra_data={"secret_card": "Secret", "target_player_id": 2}
    )
    
    session = make_session_for_entities(game, player, hand, target)
    
    # Mock broadcast
    from app.utils import websockets_manager
    mock_broadcast = AsyncMock()
    monkeypatch.setattr(websockets_manager.manager, "broadcast", mock_broadcast)
    
    response = await play_event_card_logic(request, session)
    
    # Validaciones
    assert response.success is True
    assert response.effect_applied["social_disgrace_removed"] is True
    assert target.is_in_social_disgrace is False
    assert "Secret" in game.secretos_por_jugador["2"]
    assert "Secret" not in target.revealed_secrets["2"]


# =====================================================================
# TESTS - DELAY THE MURDERER ESCAPE
# =====================================================================

@pytest.mark.asyncio
async def test_delay_murderer_escape_success(monkeypatch):
    """Delay murderer escape: mueve cartas del descarte al mazo"""
    player = make_player(1, "Ana", "g1")
    hand = make_hand(1, "g1", ["Delay the murderer's escape!"])
    game = make_game("g1", started=True, players=[player])
    game.discard_pile = ["D1", "D2", "D3", "D4", "D5", "D6"]
    game.deck = ["C1", "C2"]
    
    request = PlayEventRequest(
        player_id=1,
        game_id="g1",
        event_card_name="Delay the murderer's escape!",
        extra_data={"card_selection": ["D3", "D5", "D6"]}  # 3 cartas en orden
    )
    
    session = make_session_for_entities(game, player, hand)
    
    # Mock broadcast
    from app.utils import websockets_manager
    mock_broadcast = AsyncMock()
    monkeypatch.setattr(websockets_manager.manager, "broadcast", mock_broadcast)
    
    response = await play_event_card_logic(request, session)
    
    # Validaciones
    assert response.success is True
    assert response.effect_applied["cards_moved"] == 3
    assert response.effect_applied["removed_from_game"] is True
    assert "D3" not in game.discard_pile
    assert "D3" in game.deck[:3]  # Debe estar en los primeros 3 del mazo


# =====================================================================
# TESTS - EARLY TRAIN TO PADDINGTON
# =====================================================================

@pytest.mark.asyncio
async def test_early_train_to_paddington_success(monkeypatch):
    """Early train to Paddington: mueve 6 cartas del mazo al descarte"""
    player = make_player(1, "Ana", "g1")
    hand = make_hand(1, "g1", ["Early train to Paddington"])
    game = make_game("g1", started=True, players=[player])
    game.deck = ["C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8"]
    game.discard_pile = ["D1"]
    
    request = PlayEventRequest(
        player_id=1,
        game_id="g1",
        event_card_name="Early train to Paddington",
        extra_data={}
    )
    
    session = make_session_for_entities(game, player, hand)
    
    # Mock broadcast
    from app.utils import websockets_manager
    mock_broadcast = AsyncMock()
    monkeypatch.setattr(websockets_manager.manager, "broadcast", mock_broadcast)
    
    response = await play_event_card_logic(request, session)
    
    # Validaciones
    assert response.success is True
    assert response.effect_applied["cards_moved"] == 6
    assert response.effect_applied["removed_from_game"] is True
    assert len(game.deck) == 2  # Quedan 2 cartas
    assert len(game.discard_pile) == 7  # D1 + 6 nuevas


@pytest.mark.asyncio
async def test_early_train_empty_deck():
    """Early train to Paddington con mazo vacío debe fallar"""
    player = make_player(1, "Ana", "g1")
    hand = make_hand(1, "g1", ["Early train to Paddington"])
    game = make_game("g1", started=True, players=[player])
    game.deck = []  # Mazo vacío
    
    request = PlayEventRequest(
        player_id=1,
        game_id="g1",
        event_card_name="Early train to Paddington",
        extra_data={}
    )
    
    session = make_session_for_entities(game, player, hand)
    
    with pytest.raises(GameError) as exc:
        await play_event_card_logic(request, session)
    
    assert "vacío" in str(exc.value).lower()
