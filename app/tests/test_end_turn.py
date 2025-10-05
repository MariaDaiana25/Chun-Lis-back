# pylint: disable=missing-function-docstring, wrong-import-position, unused-import

"""
Tests para la funcionalidad de terminar turno en el juego.
"""

import sys
import os
from datetime import date

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi import HTTPException

from app.schemas.schemas import EndTurnRequest, EndTurnResponse
from app.services.game_service import end_turn_logic


# Mock classes para evitar problemas de SQLAlchemy en tests
class MockPlayer:
    def __init__(self, id, name, game_id):
        self.id = id
        self.name = name
        self.game_id = game_id


class MockGame:
    def __init__(self, id, started, max_players, turn_order=None, current_turn_index=0):
        self.id = id
        self.started = started
        self.max_players = max_players
        self.turn_order = turn_order or []
        self.current_turn_index = current_turn_index
        self.players = []


@pytest.mark.asyncio
async def test_end_turn_success():

    """Test exitoso de terminar turno"""
    
    # Crear jugadores y partida
    player1 = MockPlayer(id=1, name="Ana", game_id="game1")
    player2 = MockPlayer(id=2, name="Bruno", game_id="game1")
    player3 = MockPlayer(id=3, name="Carlos", game_id="game1")
    
    game = MockGame(
        id="game1", 
        started=True, 
        max_players=4,
        turn_order=["Ana", "Bruno", "Carlos"],
        current_turn_index=0  # Es el turno de Ana
    )
    game.players = [player1, player2, player3]
    game.turn_phase = "discard_and_end_turn"  # Necesario para pasar la validación
    game.discard_pile = ["desc_1"]            # Necesario para pasar la validación
    
    request = EndTurnRequest(player_id=1, game_id="game1")  # Ana termina su turno
    
    # Mock de la sesión
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.get.return_value = player1
    mock_session.commit = AsyncMock()
    
    # Mock del WebSocket
    with patch("app.services.game_service.manager.broadcast", new_callable=AsyncMock) as mock_broadcast:
        
        # Ejecutar la función
        response = await end_turn_logic(request, mock_session)
        
        # Verificaciones
        assert response.success is True
        assert response.next_player_name == "Bruno"  # Es el siguiente jugador
        assert response.current_turn_index == 1
        assert response.next_player_id == 2
        
        # Verificar que el turno avanzó en la partida
        assert game.current_turn_index == 1
        
        # Verifica que se llama al commit para guardar los cambios
        mock_session.commit.assert_awaited_once()
        
        # Verificar notificación por WebSocket
        mock_broadcast.assert_awaited_once()
        call_args = mock_broadcast.call_args[0]
        assert call_args[0] == "game1"  # Esto es el game_id
        assert call_args[1]["event"] == "turn_ended"
        assert call_args[1]["previous_player"] == "Ana"
        assert call_args[1]["current_player"] == "Bruno"


@pytest.mark.asyncio
async def test_end_turn_game_not_found():

    """Test cuando la partida no existe"""

    request = EndTurnRequest(player_id=1, game_id="noexistente")
    
    # Mock de la sesión en partida no encontrada
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = None  # Acá no se encontró la partida
    mock_session.execute.return_value = mock_result
    
    # Verificar que se levantó excepción
    with pytest.raises(HTTPException) as exc_info:
        await end_turn_logic(request, mock_session)
    
    assert exc_info.value.status_code == 404
    assert "Partida no encontrada" in str(exc_info.value.detail)


@pytest.mark.asyncio
async def test_end_turn_game_not_started():

    """Test cuando la partida no ha empezado"""

    player1 = MockPlayer(id=1, name="Ana", game_id="game1")
    
    game = MockGame(
        id="game1", 
        started=False,  # Partida todavía no empezó
        max_players=4,
        turn_order=["Ana"],
        current_turn_index=0
    )
    game.turn_phase = "discard_and_end_turn"
    game.discard_pile = ["desc_1"]
    
    request = EndTurnRequest(player_id=1, game_id="game1")
    
    # Mock de la sesión
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.get.return_value = player1
    
    # Verificar que se levantó excepción
    with pytest.raises(HTTPException) as exc_info:
        await end_turn_logic(request, mock_session)
    
    assert exc_info.value.status_code == 400
    assert "La partida no ha comenzado" in str(exc_info.value.detail)


@pytest.mark.asyncio
async def test_end_turn_not_player_turn():

    """Test cuando no es el turno del jugador"""

    player1 = MockPlayer(id=1, name="Ana", game_id="game1")
    player2 = MockPlayer(id=2, name="Bruno", game_id="game1")
    
    game = MockGame(
        id="game1", 
        started=True, 
        max_players=4,
        turn_order=["Ana", "Bruno"],
        current_turn_index=1  # Es el turno de Bruno (con el índice 1)
    )
    game.turn_phase = "discard_and_end_turn"
    game.discard_pile = ["desc_1"]
    game.players = [player1, player2]
    
    request = EndTurnRequest(player_id=1, game_id="game1")  # Ana trata de terminar su turno
    
    # Mock de la sesión
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.get.return_value = player1
    
    # Verificar que se levantó excepción
    with pytest.raises(HTTPException) as exc_info:
        await end_turn_logic(request, mock_session)
    
    assert exc_info.value.status_code == 403
    assert "No es tu turno" in str(exc_info.value.detail)


@pytest.mark.asyncio
async def test_end_turn_player_not_in_game():

    """Test cuando el jugador no está en la partida"""

    player1 = MockPlayer(id=1, name="Ana", game_id="game1")
    player2 = MockPlayer(id=2, name="Bruno", game_id="game1")
    
    game = MockGame(
        id="game1", 
        started=True, 
        max_players=4,
        turn_order=["Ana", "Bruno"],  # Solo Ana y Bruno se encuentran en la partida
        current_turn_index=0
    )
    game.turn_phase = "discard_and_end_turn"
    game.discard_pile = ["desc_1"]
    game.players = [player1, player2]
    
    # Carlos (id=3) no está en la partida pero trata de terminar turno
    request = EndTurnRequest(player_id=3, game_id="game1")
    
    # Mock de la sesión
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.get.return_value = None  # Jugador no fue encontrado o no está en la partida

    # Verificar que se levantó excepción
    with pytest.raises(HTTPException) as exc_info:
        await end_turn_logic(request, mock_session)
    
    assert exc_info.value.status_code == 404
    assert "Jugador no está en la partida" in str(exc_info.value.detail)


@pytest.mark.asyncio
async def test_end_turn_cycle_back_to_first_player():

    """Test cuando el último jugador termina turno y vuelve al primero"""

    player1 = MockPlayer(id=1, name="Ana", game_id="game1")
    player2 = MockPlayer(id=2, name="Bruno", game_id="game1")
    
    game = MockGame(
        id="game1", 
        started=True, 
        max_players=4,
        turn_order=["Ana", "Bruno"],
        current_turn_index=1  # Es el turno de Bruno (quien último jugador)
    )
    game.turn_phase = "discard_and_end_turn"
    game.discard_pile = ["desc_1"]
    game.players = [player1, player2]
    
    request = EndTurnRequest(player_id=2, game_id="game1")  # Bruno termina su turno
    
    # Mock de la sesión
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.get.return_value = player2
    mock_session.commit = AsyncMock()
    
    # Mock del WebSocket
    with patch("app.services.game_service.manager.broadcast", new_callable=AsyncMock) as mock_broadcast:
        
        # Ejecutar la función
        response = await end_turn_logic(request, mock_session)
        
        # Verificaciones - debe volver al primer jugador
        assert response.success is True
        assert response.next_player_name == "Ana"  # Vuelve a Ana
        assert response.current_turn_index == 0  # Índice 0 (primer jugador)
        assert response.next_player_id == 1
        
        # Verificar que el turno se reinició en el juego
        assert game.current_turn_index == 0


@pytest.mark.asyncio
async def test_end_turn_no_turn_order():

    """Test cuando no hay orden de turnos establecido"""

    player1 = MockPlayer(id=1, name="Ana", game_id="game1")
    
    game = MockGame(
        id="game1", 
        started=True, 
        max_players=4,
        turn_order=[],  # Sin orden de turnos
        current_turn_index=0
    )
    game.turn_phase = "discard_and_end_turn"
    game.discard_pile = ["desc_1"]
    game.players = [player1]
    
    request = EndTurnRequest(player_id=1, game_id="game1")
    
    # Mock de la sesión
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.get.return_value = player1

    # Verificar que se levantó excepción
    with pytest.raises(HTTPException) as exc_info:
        await end_turn_logic(request, mock_session)
    
    assert exc_info.value.status_code == 400
    assert "Orden de turnos no establecido" in str(exc_info.value.detail)