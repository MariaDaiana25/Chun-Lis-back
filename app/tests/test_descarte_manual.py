# pylint: disable=missing-function-docstring, wrong-import-position, unused-import

"""
Tests para la funcionalidad de descarte de cartas en el juego.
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


#Clases Mock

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
                    turn_order=["Pepe", "Juan", "Maria"], current_turn_index=0, discard_pile=[])
    hand1 = MockHand(id=1, player_id=1, game_id="game123", 
                    cards=["card1", "card2", "card3"])

    request = DiscardCardRequest(player_id=player1.id, game_id=game1.id, 
                               card_ids=["card1", "card2", "card3"])

    mock_session = AsyncMock()
    
    mock_game_result = MagicMock()
    mock_game_result.scalars.return_value.first.return_value = game1
    
    mock_session.get.return_value = player1
    mock_session.execute.return_value = mock_game_result
    
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand1
    mock_session.execute.side_effect = [mock_game_result, mock_hand_result]
    
    mock_session.commit = AsyncMock()
    mock_session.rollback = AsyncMock()

    with patch("app.services.hand_service.manager.broadcast", new_callable=AsyncMock) as mock_broadcast:
        result = await descarte_carta(request, mock_session)

    assert isinstance(result, DiscardCardResponse)
    assert result.card_ids == ["card1", "card2", "card3"]
    assert result.success == True


@pytest.mark.asyncio
async def test_descarte_carta_jugador_no_encontrado():
    """Test que verifica el manejo cuando el jugador no es encontrado en la base de datos"""

    game1 = MockGame(id="game123", started=True, max_players=4, 
                    turn_order=["Pepe", "Juan", "Maria"], current_turn_index=0, discard_pile=[])

    request = DiscardCardRequest(player_id=999, game_id=game1.id, 
                               card_ids=["card1", "card2", "card3"])

    mock_session = AsyncMock()
    
    # Mock the game query
    mock_game_result = MagicMock()
    mock_game_result.scalars.return_value.first.return_value = game1
    
    mock_session.get.return_value = None  # Player not found
    mock_session.execute = AsyncMock(return_value=mock_game_result)

    with pytest.raises(HTTPException) as exc:
        await descarte_carta(request, mock_session)
    assert exc.value.status_code == 404
    assert exc.value.detail == "Jugador no está en la partida"


@pytest.mark.asyncio
async def test_descarte_carta_jugador_no_en_partida():
    """Test que verifica el manejo cuando el jugador no está en la partida especificada"""

    player1 = MockPlayer(id=1, name="Pepe", birthdate="2000-01-01", avatar=None, game_id="other_game")
    game1 = MockGame(id="game123", started=True, max_players=4, 
                    turn_order=["Pepe", "Juan", "Maria"], current_turn_index=0, discard_pile=[])

    request = DiscardCardRequest(player_id=player1.id, game_id=game1.id, 
                               card_ids=["card1", "card2", "card3"])

    mock_session = AsyncMock()
    
    # Mock the game query
    mock_game_result = MagicMock()
    mock_game_result.scalars.return_value.first.return_value = game1
    
    mock_session.get.return_value = player1
    mock_session.execute = AsyncMock(return_value=mock_game_result)

    with pytest.raises(HTTPException) as exc:
        await descarte_carta(request, mock_session)
    assert exc.value.status_code == 404
    assert exc.value.detail == "Jugador no está en la partida"


@pytest.mark.asyncio
async def test_descarte_carta_mano_no_encontrada():
    """Test que verifica el manejo cuando la mano no es encontrada"""

    player1 = MockPlayer(id=1, name="Pepe", birthdate="2000-01-01", avatar=None, game_id="game123")
    game1 = MockGame(id="game123", started=True, max_players=4, 
                    turn_order=["Pepe", "Juan", "Maria"], current_turn_index=0, discard_pile=[])

    request = DiscardCardRequest(player_id=player1.id, game_id=game1.id, 
                               card_ids=["card1", "card2", "card3"])

    mock_session = AsyncMock()
    
    mock_game_result = MagicMock()
    mock_game_result.scalars.return_value.first.return_value = game1
    
    mock_session.get.return_value = player1
    
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = None  # Hand not found
    mock_session.execute.side_effect = [mock_game_result, mock_hand_result]

    with pytest.raises(HTTPException) as exc:
        await descarte_carta(request, mock_session)
    assert exc.value.status_code == 404
    assert exc.value.detail == "Mano no encontrada"


@pytest.mark.asyncio
async def test_descarte_carta_lista_vacia():
    """Test que verifica el manejo cuando la lista de cartas está vacía"""

    player1 = MockPlayer(id=1, name="Pepe", birthdate="2000-01-01", avatar=None, game_id="game123")
    game1 = MockGame(id="game123", started=True, max_players=4, 
                    turn_order=["Pepe", "Juan", "Maria"], current_turn_index=0, discard_pile=[])
    hand1 = MockHand(id=1, player_id=1, game_id="game123", 
                    cards=["card1", "card2", "card3"])

    request = DiscardCardRequest(player_id=player1.id, game_id=game1.id, 
                               card_ids=[])

    mock_session = AsyncMock()
    
    mock_game_result = MagicMock()
    mock_game_result.scalars.return_value.first.return_value = game1
    
    mock_session.get.return_value = player1
    
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand1
    mock_session.execute.side_effect = [mock_game_result, mock_hand_result]

    with pytest.raises(HTTPException) as exc:
        await descarte_carta(request, mock_session)
    assert exc.value.status_code == 400
    assert exc.value.detail == "Debes descartar al menos una carta"


@pytest.mark.asyncio
async def test_descarte_carta_carta_vacia():
    """Test que verifica el manejo cuando hay cartas vacías en la lista"""

    player1 = MockPlayer(id=1, name="Pepe", birthdate="2000-01-01", avatar=None, game_id="game123")
    game1 = MockGame(id="game123", started=True, max_players=4, 
                    turn_order=["Pepe", "Juan", "Maria"], current_turn_index=0, discard_pile=[])
    hand1 = MockHand(id=1, player_id=1, game_id="game123", 
                    cards=["card1", "card2", "card3"])

    request = DiscardCardRequest(player_id=player1.id, game_id=game1.id, 
                               card_ids=["card1", "", "card3"])

    mock_session = AsyncMock()
    
    mock_game_result = MagicMock()
    mock_game_result.scalars.return_value.first.return_value = game1
    
    mock_session.get.return_value = player1
    
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand1
    mock_session.execute.side_effect = [mock_game_result, mock_hand_result]

    with pytest.raises(HTTPException) as exc:
        await descarte_carta(request, mock_session)
    assert exc.value.status_code == 400
    assert exc.value.detail == "La carta no existe"


@pytest.mark.asyncio
async def test_descarte_carta_no_poseida():
    """Test que verifica el manejo cuando se intenta descartar una carta que no está en la mano"""

    player1 = MockPlayer(id=1, name="Pepe", birthdate="2000-01-01", avatar=None, game_id="game123")
    game1 = MockGame(id="game123", started=True, max_players=4, 
                    turn_order=["Pepe", "Juan", "Maria"], current_turn_index=0, discard_pile=[])
    hand1 = MockHand(id=1, player_id=1, game_id="game123", 
                    cards=["card1", "card2", "card3"])

    request = DiscardCardRequest(player_id=player1.id, game_id=game1.id, 
                               card_ids=["card1", "card4"])  # card4 no está en la mano

    mock_session = AsyncMock()
    
    mock_game_result = MagicMock()
    mock_game_result.scalars.return_value.first.return_value = game1
    
    mock_session.get.return_value = player1
    
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand1
    mock_session.execute.side_effect = [mock_game_result, mock_hand_result]

    with pytest.raises(HTTPException) as exc:
        await descarte_carta(request, mock_session)
    assert exc.value.status_code == 400
    assert exc.value.detail == "No posees la carta"


@pytest.mark.asyncio
async def test_descarte_carta_duplicada():
    """Test que verifica el manejo cuando hay cartas duplicadas en la lista de descarte"""

    player1 = MockPlayer(id=1, name="Pepe", birthdate="2000-01-01", avatar=None, game_id="game123")
    game1 = MockGame(id="game123", started=True, max_players=4, 
                    turn_order=["Pepe", "Juan", "Maria"], current_turn_index=0, discard_pile=[])
    hand1 = MockHand(id=1, player_id=1, game_id="game123", 
                    cards=["card1", "card2", "card3"])

    request = DiscardCardRequest(player_id=player1.id, game_id=game1.id, 
                               card_ids=["card1", "card1"])  # card1 duplicada

    mock_session = AsyncMock()
    
    mock_game_result = MagicMock()
    mock_game_result.scalars.return_value.first.return_value = game1
    
    mock_session.get.return_value = player1
    
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand1
    mock_session.execute.side_effect = [mock_game_result, mock_hand_result]

    with pytest.raises(HTTPException) as exc:
        await descarte_carta(request, mock_session)
    assert exc.value.status_code == 400
    assert exc.value.detail == "No puedes descartar la misma carta varias veces"


@pytest.mark.asyncio
async def test_descarte_carta_una_sola():
    """Test caso exitoso descartando una sola carta"""

    player1 = MockPlayer(id=1, name="Pepe", birthdate="2000-01-01", avatar=None, game_id="game123")
    game1 = MockGame(id="game123", started=True, max_players=4, 
                    turn_order=["Pepe", "Juan", "Maria"], current_turn_index=0, discard_pile=["previous_card"])
    hand1 = MockHand(id=1, player_id=1, game_id="game123", 
                    cards=["card1", "card2", "card3"])

    request = DiscardCardRequest(player_id=player1.id, game_id=game1.id, 
                               card_ids=["card1"])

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
        result = await descarte_carta(request, mock_session)

    assert isinstance(result, DiscardCardResponse)
    assert result.card_ids == ["card1"]
    assert result.success == True


@pytest.mark.asyncio
async def test_descarte_carta_error_database():
    """Test que verifica el manejo de errores de base de datos"""

    player1 = MockPlayer(id=1, name="Pepe", birthdate="2000-01-01", avatar=None, game_id="game123")
    game1 = MockGame(id="game123", started=True, max_players=4, 
                    turn_order=["Pepe", "Juan", "Maria"], current_turn_index=0, discard_pile=[])
    hand1 = MockHand(id=1, player_id=1, game_id="game123", 
                    cards=["card1", "card2", "card3"])

    request = DiscardCardRequest(player_id=player1.id, game_id=game1.id, 
                               card_ids=["card1"])

    mock_session = AsyncMock()
    
    mock_game_result = MagicMock()
    mock_game_result.scalars.return_value.first.return_value = game1
    
    mock_session.get.return_value = player1
    
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand1
    mock_session.execute.side_effect = [mock_game_result, mock_hand_result]
    
    # Simulate database error on commit
    mock_session.commit = AsyncMock(side_effect=Exception("Database error"))
    mock_session.rollback = AsyncMock()

    with patch("app.services.hand_service.manager.broadcast", new_callable=AsyncMock) as mock_broadcast:
        with pytest.raises(HTTPException) as exc:
            await descarte_carta(request, mock_session)
        assert exc.value.status_code == 500
        assert "Error al descartar cartas" in exc.value.detail