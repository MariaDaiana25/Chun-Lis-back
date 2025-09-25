# pylint: disable=missing-function-docstring, wrong-import-position, unused-import

"""
Tests para la funcionalidad de unirse a partidas en el juego.
"""

import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi import HTTPException

from app.schemas.schemas import DiscardCardRequest, DiscardCardResponse
from app.services.hand_service import descarte_carta
from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand


#Clases

class MockPlayer:
    def __init__(self, id, name, birthdate, avatar, game_id=None):
        self.id = id
        self.name = name
        self.birthdate = birthdate
        self.avatar = avatar
        self.game_id = game_id

class MockGame:
    def __init__(self, id, started, max_players, turn_order, current_turn_index, discard_pile):
        self.id = id
        self.started = started
        self.max_players = max_players
        self.players = []
        self.turn_order = turn_order
        self.current_turn_index = current_turn_index
        self.discard_pile = discard_pile

class MockHand:
    def __init__(self, id, player_id, game_id, cards):
        self.id = id
        self.player_id = player_id
        self.game_id = game_id
        self.cards = cards

@pytest.mark.asyncio
async def test_descarte_carta_exitoso():
    """Test caso exitoso de funcionalidad descarte_carta"""

    player1 = MockPlayer(id=1, name="Pepe", birthdate="2000-01-01", avatar=None, game_id="game123")
    game1 = MockGame(id="game123", started=True, max_players=4, 
                    turn_order=[1,2,3], current_turn_index=0, discard_pile=[])
    hand1 = MockHand(id=1, player_id=1, game_id="game123", 
                    cards=["card1", "card2", "card3"])

    request = DiscardCardRequest(player_id=player1.id, game_id=game1.id, 
                               card_ids=["card1", "card2", "card3"])


    mock_session = AsyncMock()
    
    mock_game_result = MagicMock()
    mock_game_result.scalars.return_value.first.return_value = game1
    
    mock_session.get.return_value = player1
    
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand1
    
    mock_session.execute.side_effect = [mock_game_result, mock_hand_result]
    mock_session.commit = AsyncMock()
    mock_session.rollback = AsyncMock()

    with patch("app.services.hand_service.manager.broadcast", new_callable=AsyncMock) as mock_broadcast:
        response = await descarte_carta(request, mock_session)
        
        assert isinstance(response, DiscardCardResponse)
        assert response.success is True
        assert response.card_ids == ["card1", "card2", "card3"]
        assert response.remaining_cards_in_hand == 0
        assert response.remaining_in_discard_deck == 3
        
        mock_session.commit.assert_awaited_once()
        
        mock_broadcast.assert_awaited_once()
        call_args = mock_broadcast.call_args[0]
        assert call_args[0] == "game123"  # game_id
        assert call_args[1]["event"] == "discard_cards"
        assert call_args[1]["game_id"] == "game123"


@pytest.mark.asyncio
async def test_descarte_carta_jugador_no_encontrado():
    """Test cuando el jugador no existe"""
    
    game1 = MockGame(id="game123", started=True, max_players=4, 
                    turn_order=[1,2,3], current_turn_index=0, discard_pile=[])
    
    request = DiscardCardRequest(player_id=999, game_id="game123", card_ids=["card1"])

    mock_session = AsyncMock()
    mock_game_result = MagicMock()
    mock_game_result.scalars.return_value.first.return_value = game1
    mock_session.execute.return_value = mock_game_result
    mock_session.get.return_value = None  # Jugador no encontrado

    with pytest.raises(HTTPException) as exc_info:
        await descarte_carta(request, mock_session)
    
    assert exc_info.value.status_code == 404
    assert "Jugador no está en la partida" in exc_info.value.detail


@pytest.mark.asyncio
async def test_descarte_carta_jugador_no_en_partida():
    """Test cuando el jugador existe pero no está en la partida"""
    
    game1 = MockGame(id="game123", started=True, max_players=4, 
                    turn_order=[1,2,3], current_turn_index=0, discard_pile=[])
    player1 = MockPlayer(id=1, name="Ana", birthdate="2000-01-01", avatar=None, game_id="other_game")
    
    request = DiscardCardRequest(player_id=1, game_id="game123", card_ids=["card1"])

    mock_session = AsyncMock()
    mock_game_result = MagicMock()
    mock_game_result.scalars.return_value.first.return_value = game1
    mock_session.execute.return_value = mock_game_result
    mock_session.get.return_value = player1  # Jugador en otra partida

    with pytest.raises(HTTPException) as exc_info:
        await descarte_carta(request, mock_session)
    
    assert exc_info.value.status_code == 404
    assert "Jugador no está en la partida" in exc_info.value.detail


@pytest.mark.asyncio
async def test_descarte_carta_mano_no_encontrada():
    """Test cuando no se encuentra la mano del jugador"""
    
    player1 = MockPlayer(id=1, name="Ana", birthdate="2000-01-01", avatar=None, game_id="game123")
    game1 = MockGame(id="game123", started=True, max_players=4, 
                    turn_order=[1,2,3], current_turn_index=0, discard_pile=[])
    
    request = DiscardCardRequest(player_id=1, game_id="game123", card_ids=["card1"])

    mock_session = AsyncMock()
    mock_game_result = MagicMock()
    mock_game_result.scalars.return_value.first.return_value = game1
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = None  # Mano no encontrada
    
    mock_session.execute.side_effect = [mock_game_result, mock_hand_result]
    mock_session.get.return_value = player1

    with pytest.raises(HTTPException) as exc_info:
        await descarte_carta(request, mock_session)
    
    assert exc_info.value.status_code == 404
    assert "Mano no encontrada" in exc_info.value.detail


@pytest.mark.asyncio
async def test_descarte_carta_lista_vacia():
    """Test cuando se intenta descartar lista vacía de cartas"""
    
    player1 = MockPlayer(id=1, name="Ana", birthdate="2000-01-01", avatar=None, game_id="game123")
    game1 = MockGame(id="game123", started=True, max_players=4, 
                    turn_order=[1,2,3], current_turn_index=0, discard_pile=[])
    hand1 = MockHand(id=1, player_id=1, game_id="game123", cards=["card1", "card2"])
    
    request = DiscardCardRequest(player_id=1, game_id="game123", card_ids=[])  # Lista vacía

    mock_session = AsyncMock()
    mock_game_result = MagicMock()
    mock_game_result.scalars.return_value.first.return_value = game1
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand1
    
    mock_session.execute.side_effect = [mock_game_result, mock_hand_result]
    mock_session.get.return_value = player1

    with pytest.raises(HTTPException) as exc_info:
        await descarte_carta(request, mock_session)
    
    assert exc_info.value.status_code == 400
    assert "Debes descartar almenos una carta" in exc_info.value.detail


@pytest.mark.asyncio
async def test_descarte_carta_carta_vacia():
    """Test cuando se incluye una carta vacía en la lista"""
    
    player1 = MockPlayer(id=1, name="Ana", birthdate="2000-01-01", avatar=None, game_id="game123")
    game1 = MockGame(id="game123", started=True, max_players=4, 
                    turn_order=[1,2,3], current_turn_index=0, discard_pile=[])
    hand1 = MockHand(id=1, player_id=1, game_id="game123", cards=["card1", "card2"])
    
    request = DiscardCardRequest(player_id=1, game_id="game123", card_ids=["card1", ""])  # Carta vacía

    mock_session = AsyncMock()
    mock_game_result = MagicMock()
    mock_game_result.scalars.return_value.first.return_value = game1
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand1
    
    mock_session.execute.side_effect = [mock_game_result, mock_hand_result]
    mock_session.get.return_value = player1

    with pytest.raises(HTTPException) as exc_info:
        await descarte_carta(request, mock_session)
    
    assert exc_info.value.status_code == 400
    assert "La carta no existe" in exc_info.value.detail


@pytest.mark.asyncio
async def test_descarte_carta_no_poseida():
    """Test cuando se intenta descartar una carta que no se posee"""
    
    player1 = MockPlayer(id=1, name="Ana", birthdate="2000-01-01", avatar=None, game_id="game123")
    game1 = MockGame(id="game123", started=True, max_players=4, 
                    turn_order=[1,2,3], current_turn_index=0, discard_pile=[])
    hand1 = MockHand(id=1, player_id=1, game_id="game123", cards=["card1", "card2"])
    
    request = DiscardCardRequest(player_id=1, game_id="game123", card_ids=["card3"])  # Carta no poseída

    mock_session = AsyncMock()
    mock_game_result = MagicMock()
    mock_game_result.scalars.return_value.first.return_value = game1
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand1
    
    mock_session.execute.side_effect = [mock_game_result, mock_hand_result]
    mock_session.get.return_value = player1

    with pytest.raises(HTTPException) as exc_info:
        await descarte_carta(request, mock_session)
    
    assert exc_info.value.status_code == 400
    assert "No posees la carta" in exc_info.value.detail


@pytest.mark.asyncio
async def test_descarte_carta_duplicada():
    """Test cuando se intenta descartar la misma carta múltiples veces"""
    
    player1 = MockPlayer(id=1, name="Ana", birthdate="2000-01-01", avatar=None, game_id="game123")
    game1 = MockGame(id="game123", started=True, max_players=4, 
                    turn_order=[1,2,3], current_turn_index=0, discard_pile=[])
    hand1 = MockHand(id=1, player_id=1, game_id="game123", cards=["card1", "card2"])
    
    request = DiscardCardRequest(player_id=1, game_id="game123", card_ids=["card1", "card1"])  # Carta duplicada

    mock_session = AsyncMock()
    mock_game_result = MagicMock()
    mock_game_result.scalars.return_value.first.return_value = game1
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand1
    
    mock_session.execute.side_effect = [mock_game_result, mock_hand_result]
    mock_session.get.return_value = player1

    with pytest.raises(HTTPException) as exc_info:
        await descarte_carta(request, mock_session)
    
    assert exc_info.value.status_code == 400
    assert "No puedes descartar la misma carta varias veces" in exc_info.value.detail


@pytest.mark.asyncio
async def test_descarte_carta_una_sola():
    """Test de descarte exitoso de una sola carta"""
    
    player1 = MockPlayer(id=1, name="Carlos", birthdate="2000-01-01", avatar=None, game_id="game123")
    game1 = MockGame(id="game123", started=True, max_players=4, 
                    turn_order=[1,2,3], current_turn_index=0, discard_pile=["previous_card"])
    hand1 = MockHand(id=1, player_id=1, game_id="game123", cards=["card1", "card2", "card3"])

    request = DiscardCardRequest(player_id=1, game_id="game123", card_ids=["card2"])

    mock_session = AsyncMock()
    mock_game_result = MagicMock()
    mock_game_result.scalars.return_value.first.return_value = game1
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand1
    
    mock_session.execute.side_effect = [mock_game_result, mock_hand_result]
    mock_session.get.return_value = player1
    mock_session.commit = AsyncMock()

    with patch("app.services.hand_service.manager.broadcast", new_callable=AsyncMock) as mock_broadcast:
        response = await descarte_carta(request, mock_session)
        
        assert response.success is True
        assert response.card_ids == ["card2"]
        assert response.remaining_cards_in_hand == 2  # Quedan 2 cartas
        assert response.remaining_in_discard_deck == 2  # 1 previa + 1 descartada
        
        # Verificar WebSocket
        mock_broadcast.assert_awaited_once()
        call_args = mock_broadcast.call_args[0]
        assert call_args[1]["player_name"] == "Carlos"
        assert call_args[1]["cards_discarded_count"] == 1


@pytest.mark.asyncio
async def test_descarte_carta_error_database():
    """Test cuando ocurre un error en la base de datos durante commit"""
    
    player1 = MockPlayer(id=1, name="Elena", birthdate="2000-01-01", avatar=None, game_id="game123")
    game1 = MockGame(id="game123", started=True, max_players=4, 
                    turn_order=[1,2,3], current_turn_index=0, discard_pile=[])
    hand1 = MockHand(id=1, player_id=1, game_id="game123", cards=["card1", "card2"])

    request = DiscardCardRequest(player_id=1, game_id="game123", card_ids=["card1"])

    mock_session = AsyncMock()
    mock_game_result = MagicMock()
    mock_game_result.scalars.return_value.first.return_value = game1
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand1
    
    mock_session.execute.side_effect = [mock_game_result, mock_hand_result]
    mock_session.get.return_value = player1
    mock_session.commit.side_effect = Exception("Database connection error")
    mock_session.rollback = AsyncMock()

    with patch("app.services.hand_service.manager.broadcast", new_callable=AsyncMock):
        with pytest.raises(HTTPException) as exc_info:
            await descarte_carta(request, mock_session)
        
        assert exc_info.value.status_code == 500
        assert "Error al descartar cartas" in exc_info.value.detail
        
        # Verificar que se hizo rollback
        mock_session.rollback.assert_awaited_once()

