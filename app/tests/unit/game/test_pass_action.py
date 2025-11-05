# pylint: disable=missing-function-docstring, wrong-import-position, unused-import

"""
Tests para la funcionalidad de pasar acción principal en el juego.
"""

import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.exceptions import GameError
from app.schemas.schemas import PassActionRequest, PassActionResponse
from app.services.game_service import pass_action_logic


# Mock classes para evitar problemas de SQLAlchemy en tests
class MockPlayer:
    def __init__(self, id, name, game_id):
        self.id = id
        self.name = name
        self.game_id = game_id


class MockGame:
    def __init__(self, id, started, max_players, turn_order=None, current_turn_index=0, turn_phase="main_action"):
        self.id = id
        self.started = started
        self.max_players = max_players
        self.turn_order = turn_order or []
        self.current_turn_index = current_turn_index
        self.players = []
        self.turn_phase = turn_phase


@pytest.mark.asyncio
async def test_pass_action_success():
    """Test exitoso de pasar acción principal"""
    
    # Crear jugadores y partida
    player1 = MockPlayer(id=1, name="Ana", game_id="game1")
    player2 = MockPlayer(id=2, name="Bruno", game_id="game1")
    
    game = MockGame(
        id="game1", 
        started=True, 
        max_players=4,
        turn_order=["Ana", "Bruno"],
        current_turn_index=0,
        turn_phase="main_action"
    )
    game.players = [player1, player2]
    
    request = PassActionRequest(player_id=1, game_id="game1")  # Ana pasa acción
    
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
        response = await pass_action_logic(request, mock_session)
        
        # Verificaciones
        assert response.success is True
        assert response.phase == "discard_and_end_turn"
        assert "Decidiste no ejecutar acción" in response.message
        
        # Verificar que el turn_phase cambió
        assert game.turn_phase == "discard_and_end_turn"
        
        # Verifica que se llama al commit para guardar los cambios
        mock_session.commit.assert_awaited_once()
        
        # Verificar notificación por WebSocket
        mock_broadcast.assert_awaited_once()
        call_args = mock_broadcast.call_args[0]
        assert call_args[0] == "game1"  # game_id
        assert call_args[1]["event"] == "action_passed"
        assert call_args[1]["player"] == "Ana"


@pytest.mark.asyncio
async def test_pass_action_game_not_found():
    """Test cuando la partida no existe"""
    
    request = PassActionRequest(player_id=1, game_id="nonexistent_game")
    
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = None
    mock_session.execute.return_value = mock_result
    
    with pytest.raises(GameError) as exc_info:
        await pass_action_logic(request, mock_session)
    
    assert exc_info.value.code == 404
    assert "Partida no encontrada" in str(exc_info.value)


@pytest.mark.asyncio
async def test_pass_action_game_not_started():
    """Test cuando la partida no ha comenzado"""
    
    player1 = MockPlayer(id=1, name="Ana", game_id="game1")
    game = MockGame(id="game1", started=False, max_players=4)
    game.players = [player1]
    
    request = PassActionRequest(player_id=1, game_id="game1")
    
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    
    with pytest.raises(GameError) as exc_info:
        await pass_action_logic(request, mock_session)
    
    assert exc_info.value.code == 400
    assert "La partida no ha comenzado" in str(exc_info.value)


@pytest.mark.asyncio
async def test_pass_action_player_not_in_game():
    """Test cuando el jugador no está en la partida"""
    
    player1 = MockPlayer(id=1, name="Ana", game_id="game1")
    player2 = MockPlayer(id=2, name="Bruno", game_id="game1")
    game = MockGame(
        id="game1", 
        started=True, 
        max_players=4,
        turn_order=["Ana", "Bruno"],
        turn_phase="main_action"
    )
    game.players = [player1, player2]
    
    # Jugador 3 no está en la partida
    player3 = MockPlayer(id=3, name="Carlos", game_id="game2")
    request = PassActionRequest(player_id=3, game_id="game1")
    
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.get.return_value = player3
    
    with pytest.raises(GameError) as exc_info:
        await pass_action_logic(request, mock_session)
    
    assert exc_info.value.code == 404
    assert "Jugador no está en la partida" in str(exc_info.value)


@pytest.mark.asyncio
async def test_pass_action_not_player_turn():
    """Test cuando no es el turno del jugador"""
    
    player1 = MockPlayer(id=1, name="Ana", game_id="game1")
    player2 = MockPlayer(id=2, name="Bruno", game_id="game1")
    
    game = MockGame(
        id="game1", 
        started=True, 
        max_players=4,
        turn_order=["Ana", "Bruno"],
        current_turn_index=0,  # Es el turno de Ana
        turn_phase="main_action"
    )
    game.players = [player1, player2]
    
    # Bruno intenta pasar acción pero es turno de Ana
    request = PassActionRequest(player_id=2, game_id="game1")
    
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.get.return_value = player2
    
    with pytest.raises(GameError) as exc_info:
        await pass_action_logic(request, mock_session)
    
    assert exc_info.value.code == 403
    assert "No es tu turno" in str(exc_info.value)


@pytest.mark.asyncio
async def test_pass_action_no_turn_order():
    """Test cuando el orden de turnos no está establecido"""
    
    player1 = MockPlayer(id=1, name="Ana", game_id="game1")
    game = MockGame(
        id="game1", 
        started=True, 
        max_players=4,
        turn_order=[],  # Sin orden de turnos
        turn_phase="main_action"
    )
    game.players = [player1]
    
    request = PassActionRequest(player_id=1, game_id="game1")
    
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.get.return_value = player1
    
    with pytest.raises(GameError) as exc_info:
        await pass_action_logic(request, mock_session)
    
    assert exc_info.value.code == 400
    assert "Orden de turnos no establecido" in str(exc_info.value)
