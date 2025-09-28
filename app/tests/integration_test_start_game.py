# pylint: disable=missing-function-docstring, wrong-import-position, unused-import

"""
Tests para la funcionalidad de iniciar partidas en el juego.
ACTUALIZADO: Tests ajustados para verificar creación de manos al iniciar partida
"""

import sys
import os
from datetime import date, datetime

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi import HTTPException

from app.schemas.schemas import StartGameRequest, StartGameResponse
from app.services.game_service import start_game_logic


# Mock classes para evitar problemas de SQLAlchemy en tests
class MockPlayer:
    def __init__(self, id, name, birthdate):
        self.id = id
        self.name = name
        self.birthdate = birthdate

class MockGame:
    def __init__(self, id, started, max_players):
        self.id = id
        self.started = started
        self.max_players = max_players
        self.players = []
        self.turn_order = []


@pytest.mark.asyncio
async def test_start_game_integration_with_secrets_and_cards():
    """
    Test de integración que verifica que start_game_logic llama automáticamente
    a repartir_secretos y repartir_cartas_iniciales
    """
    
    # Arrange
    game_id = "integration_game_123"
    host_id = 1
    request = StartGameRequest(host_id=host_id)
    
    # Mock session
    mock_session = AsyncMock()
    
    # Mock game con jugadores
    mock_game = MockGame(game_id, started=False, max_players=4)
    
    # Crear jugadores mock con fechas de nacimiento diferentes
    player1 = MockPlayer(1, "Alice", date(1990, 5, 15))  # Host
    player2 = MockPlayer(2, "Bob", date(1985, 8, 20))
    player3 = MockPlayer(3, "Charlie", date(1992, 12, 10))
    
    mock_game.players = [player1, player2, player3]
    
    # Mock de resultado de query
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = mock_game
    mock_session.execute.return_value = mock_result
    
    # Mock para las funciones de reparto
    with patch('app.services.game_service.repartir_secretos') as mock_repartir_secretos:
        with patch('app.services.game_service.repartir_cartas_iniciales') as mock_repartir_cartas:
            with patch('app.services.game_service.manager') as mock_manager:
                with patch('app.services.game_service.Hand') as mock_hand_class:
                    
                    # Hacer que las funciones sean awaitables
                    async def mock_secrets_func(*args, **kwargs):
                        return MagicMock()
                    async def mock_cards_func(*args, **kwargs):
                        return MagicMock()
                    async def mock_broadcast_func(*args, **kwargs):
                        return None
                    
                    mock_repartir_secretos.side_effect = mock_secrets_func
                    mock_repartir_cartas.side_effect = mock_cards_func
                    mock_manager.broadcast.side_effect = mock_broadcast_func
                    
                    # Act
                    response = await start_game_logic(game_id, request, mock_session)
    
    # Assert
    # Verificar que el juego se marcó como iniciado
    assert mock_game.started == True
    
    # Verificar que se llamó a commit
    mock_session.commit.assert_called()
    
    # Verificar que se crearon las manos para todos los jugadores (3 llamadas a Hand())
    assert mock_hand_class.call_count == 3
    
    # Verificar que se llamó a repartir_secretos con los parámetros correctos
    mock_repartir_secretos.assert_called_once()
    secrets_call_args = mock_repartir_secretos.call_args
    secrets_request = secrets_call_args[0][0]  # Primer argumento (request)
    assert secrets_request.game_id == game_id
    assert set(secrets_request.player_ids) == {1, 2, 3}
    assert secrets_call_args[0][1] == mock_session  # Segundo argumento (session)
    
    # Verificar que se llamó a repartir_cartas_iniciales con los parámetros correctos
    mock_repartir_cartas.assert_called_once()
    cards_call_args = mock_repartir_cartas.call_args
    cards_request = cards_call_args[0][0]  # Primer argumento (request)
    assert cards_request.game_id == game_id
    assert set(cards_request.player_ids) == {1, 2, 3}
    assert cards_call_args[0][1] == mock_session  # Segundo argumento (session)
    
    # Verificar que se llamó al broadcast con la información correcta
    mock_manager.broadcast.assert_called_once()
    broadcast_args = mock_manager.broadcast.call_args[0]
    broadcast_data = broadcast_args[1]
    
    assert broadcast_data["event"] == "game_started"
    assert broadcast_data["game_id"] == game_id
    assert broadcast_data["secrets_distributed"] == True
    assert broadcast_data["cards_distributed"] == True
    assert len(broadcast_data["turn_order"]) == 3
    assert len(broadcast_data["players"]) == 3
    
    # Verificar que la respuesta contiene la información correcta
    assert isinstance(response, StartGameResponse)
    assert response.id == game_id
    assert response.started == True
    assert response.max_players == 4
    assert len(response.players) == 3
    assert len(response.turn_order) == 3
    assert response.current_turn_index == 0


@pytest.mark.asyncio
async def test_start_game_integration_failure_in_secrets():
    """
    Test que verifica el rollback cuando falla el reparto de secretos
    """
    
    # Arrange
    game_id = "integration_game_fail"
    host_id = 1
    request = StartGameRequest(host_id=host_id)
    
    mock_session = AsyncMock()
    
    # Mock game con suficientes jugadores (mínimo 2)
    mock_game = MockGame(game_id, started=False, max_players=4)
    player1 = MockPlayer(1, "Alice", date(1990, 5, 15))
    player2 = MockPlayer(2, "Bob", date(1985, 8, 20))
    mock_game.players = [player1, player2]
    
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = mock_game
    mock_session.execute.return_value = mock_result
    
    # Mock que simula fallo en repartir_secretos
    with patch('app.services.game_service.repartir_secretos') as mock_repartir_secretos:
        with patch('app.services.game_service.repartir_cartas_iniciales') as mock_repartir_cartas:
            with patch('app.services.game_service.manager') as mock_manager:
                with patch('app.services.game_service.Hand'):
                    
                    # Hacer que repartir_secretos falle de forma async
                    async def failing_secrets_func(*args, **kwargs):
                        raise HTTPException(status_code=500, detail="Error en secretos")
                    async def mock_cards_func(*args, **kwargs):
                        return MagicMock()
                    async def mock_broadcast_func(*args, **kwargs):
                        return None
                    
                    mock_repartir_secretos.side_effect = failing_secrets_func
                    mock_repartir_cartas.side_effect = mock_cards_func
                    mock_manager.broadcast.side_effect = mock_broadcast_func
                    
                    # Act & Assert
                    with pytest.raises(HTTPException) as exc_info:
                        await start_game_logic(game_id, request, mock_session)
    
    # Verificar que se hizo rollback debido al error
    mock_session.rollback.assert_called()
    
    # Verificar que repartir_cartas_iniciales NO se llamó debido al error anterior
    mock_repartir_cartas.assert_not_called()
    
    # Verificar el código de error
    assert exc_info.value.status_code == 500
