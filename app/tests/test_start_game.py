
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


@pytest.mark.asyncio
async def test_start_game_success():
    """Test de inicio exitoso de partida con 3 jugadores (más del mínimo requerido)"""
    
    # Crear jugadores con fechas de nacimiento usando mocks
    player1 = MockPlayer(id=1, name="Ana", birthdate=date(1995, 5, 15))
    player2 = MockPlayer(id=2, name="Bruno", birthdate=date(1985, 12, 20))
    player3 = MockPlayer(id=3, name="Carlos", birthdate=date(2000, 3, 10))
    
    # Crear partida
    game = MockGame(id="game1", started=False, max_players=4)
    game.players = [player1, player2, player3]
    
    # Request de inicio
    request = StartGameRequest(host_id=1)  # Ana es el host
    
    # Mock de la sesión
    mock_session = AsyncMock()
    mock_session.add = MagicMock()  # CAMBIO: Agregar mock para session.add (creación de manos)
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.commit = AsyncMock()
    mock_session.rollback = AsyncMock()
    
    # Mock del WebSocket
    with patch("app.services.game_service.manager.broadcast", new_callable=AsyncMock) as mock_broadcast:
        
        # Ejecutar la función
        response = await start_game_logic("game1", request, mock_session)
        
        # Verificaciones
        assert response.id == "game1"
        assert response.started is True
        assert response.max_players == 4
        assert len(response.players) == 3
        assert "Ana" in response.players
        assert "Bruno" in response.players
        assert "Carlos" in response.players
        
        # Verificar que el orden de turnos tenga 3 jugadores
        assert len(response.turn_order) == 3
        
        # Verificar que la partida se haya marcado como iniciada
        assert game.started is True
        
        # CAMBIO: Verificar que se crearon manos para todos los jugadores (3 jugadores)
        assert mock_session.add.call_count == 3, "Debería crear 3 manos (una por jugador)"
        
        # Verificar commit
        mock_session.commit.assert_awaited_once()
        
        # Verificar notificación por WebSocket
        mock_broadcast.assert_awaited_once()
        call_args = mock_broadcast.call_args[0]
        assert call_args[0] == "game1"  # game_id
        assert call_args[1]["event"] == "game_started"


@pytest.mark.asyncio
async def test_start_game_not_found():
    """Test cuando la partida no existe"""
    
    request = StartGameRequest(host_id=1)
    
    # Mock de sesión que no encuentra la partida
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = None
    mock_session.execute.return_value = mock_result
    
    # Ejecutar y verificar excepción
    with pytest.raises(HTTPException) as exc_info:
        await start_game_logic("nonexistent_game", request, mock_session)
    
    assert exc_info.value.status_code == 404
    assert "La partida no existe" in exc_info.value.detail


@pytest.mark.asyncio
async def test_start_game_already_started():
    """Test cuando la partida ya ha comenzado"""
    
    # Crear partida ya iniciada
    game = MockGame(id="game1", started=True, max_players=4)
    game.players = [
        MockPlayer(id=1, name="Ana", birthdate=date(1995, 5, 15)),
        MockPlayer(id=2, name="Bruno", birthdate=date(1985, 12, 20)),
        MockPlayer(id=3, name="Carlos", birthdate=date(2000, 3, 10))
    ]
    
    request = StartGameRequest(host_id=1)
    
    # Mock de la sesión
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    
    # Ejecutar y verificar excepción
    with pytest.raises(HTTPException) as exc_info:
        await start_game_logic("game1", request, mock_session)
    
    assert exc_info.value.status_code == 400
    assert "La partida ya ha comenzado" in exc_info.value.detail


@pytest.mark.asyncio
async def test_start_game_insufficient_players():
    """Test cuando no hay suficientes jugadores (menos de 2)"""
    
    # CAMBIO: Crear partida con solo 1 jugador (ahora insuficiente)
    game = MockGame(id="game1", started=False, max_players=4)
    game.players = [
        MockPlayer(id=1, name="Ana", birthdate=date(1995, 5, 15))
    ]
    
    request = StartGameRequest(host_id=1)
    
    # Mock de la sesión
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    
    # Ejecutar y verificar excepción
    with pytest.raises(HTTPException) as exc_info:
        await start_game_logic("game1", request, mock_session)
    
    assert exc_info.value.status_code == 400
    assert "Cantidad de jugadores insuficiente para iniciar" in exc_info.value.detail


@pytest.mark.asyncio
async def test_start_game_host_not_in_game():
    """Test cuando el host no está en la partida"""
    
    # Crear partida sin el jugador que intenta iniciarla
    game = MockGame(id="game1", started=False, max_players=4)
    game.players = [
        MockPlayer(id=2, name="Bruno", birthdate=date(1985, 12, 20)),
        MockPlayer(id=3, name="Carlos", birthdate=date(2000, 3, 10)),
        MockPlayer(id=4, name="Diana", birthdate=date(1992, 8, 5))
    ]
    
    request = StartGameRequest(host_id=1)  # El jugador 1 no está en la partida
    
    # Mock de la sesión
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    
    # Ejecutar y verificar excepción
    with pytest.raises(HTTPException) as exc_info:
        await start_game_logic("game1", request, mock_session)
    
    assert exc_info.value.status_code == 403
    assert "Solo el host puede iniciar la partida" in exc_info.value.detail


@pytest.mark.asyncio
async def test_start_game_turn_order_calculation():
    """Test específico para verificar el cálculo del orden de turnos"""
    
    # Crear jugadores con fechas específicas para probar el algoritmo
    # Agatha Christie nació el 15/09/1890
    ac_date = date(1890, 9, 15)
    
    # Jugador más cercano a AC (diferencia mínima)
    player1 = MockPlayer(id=1, name="Cercano", birthdate=date(1890, 9, 10))  # 5 días de diferencia
    # Jugadores más lejanos
    player2 = MockPlayer(id=2, name="Medio", birthdate=date(1895, 9, 15))    # 5 años de diferencia
    player3 = MockPlayer(id=3, name="Lejano", birthdate=date(1950, 9, 15))   # 60 años de diferencia
    
    game = MockGame(id="game1", started=False, max_players=4)
    game.players = [player2, player3, player1]  # Orden mezclado intencionalmente
    
    request = StartGameRequest(host_id=1)
    
    # Mock de la sesión
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.add = MagicMock()  # Fix: Agregar mock para session.add
    mock_session.commit = AsyncMock()
    
    with patch("app.services.game_service.manager.broadcast", new_callable=AsyncMock):
        response = await start_game_logic("game1", request, mock_session)
        
        # Verificar que el primer jugador en el orden de turnos sea el más cercano a AC
        assert response.turn_order[0] == "Cercano"
        
        # Verificar que todos los jugadores estén en el orden de turnos
        assert len(response.turn_order) == 3
        assert "Cercano" in response.turn_order
        assert "Medio" in response.turn_order
        assert "Lejano" in response.turn_order


@pytest.mark.asyncio
async def test_start_game_with_minimum_players():
    """Test de inicio con exactamente 2 jugadores (mínimo requerido)"""
    
    game = MockGame(id="game1", started=False, max_players=6)
    # CAMBIO: Ahora solo 2 jugadores para probar el mínimo
    game.players = [
        MockPlayer(id=1, name="Ana", birthdate=date(1995, 5, 15)),
        MockPlayer(id=2, name="Bruno", birthdate=date(1985, 12, 20))
    ]
    
    request = StartGameRequest(host_id=1)
    
    mock_session = AsyncMock()
    mock_session.add = MagicMock()  # Para las manos
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.commit = AsyncMock()
    
    with patch("app.services.game_service.manager.broadcast", new_callable=AsyncMock):
        response = await start_game_logic("game1", request, mock_session)
        
        assert response.started is True
        assert len(response.players) == 2  # CAMBIO: 2 jugadores
        assert len(response.turn_order) == 2  # CAMBIO: 2 en orden de turnos
        
        # Verificar que se crearon 2 manos
        assert mock_session.add.call_count == 2


@pytest.mark.asyncio
async def test_start_game_database_error():
    """Test cuando ocurre un error en la base de datos"""
    
    game = MockGame(id="game1", started=False, max_players=4)
    game.players = [
        MockPlayer(id=1, name="Ana", birthdate=date(1995, 5, 15)),
        MockPlayer(id=2, name="Bruno", birthdate=date(1985, 12, 20)),
        MockPlayer(id=3, name="Carlos", birthdate=date(2000, 3, 10))
    ]
    
    request = StartGameRequest(host_id=1)
    
    # Mock de la sesión que falla en commit
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.add = MagicMock()  # Fix: Agregar mock para session.add
    mock_session.commit.side_effect = Exception("Database error")
    mock_session.rollback = AsyncMock()
    
    # Ejecutar y verificar excepción
    with pytest.raises(HTTPException) as exc_info:
        await start_game_logic("game1", request, mock_session)
    
    assert exc_info.value.status_code == 500
    assert "No se pudo iniciar la partida" in exc_info.value.detail
    
    # Verificar que se hizo rollback
    mock_session.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_start_game_with_maximum_players():
    """Test de inicio con el máximo de jugadores permitidos"""
    
    game = MockGame(id="game1", started=False, max_players=6)
    game.players = [
        MockPlayer(id=1, name="Ana", birthdate=date(1995, 5, 15)),
        MockPlayer(id=2, name="Bruno", birthdate=date(1985, 12, 20)),
        MockPlayer(id=3, name="Carlos", birthdate=date(2000, 3, 10)),
        MockPlayer(id=4, name="Diana", birthdate=date(1992, 8, 5)),
        MockPlayer(id=5, name="Eduardo", birthdate=date(1988, 11, 25)),
        MockPlayer(id=6, name="Fernanda", birthdate=date(1997, 2, 14))
    ]
    
    request = StartGameRequest(host_id=3)  # Carlos es el host
    
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.add = MagicMock()  # Fix: Agregar mock para session.add
    mock_session.commit = AsyncMock()
    
    with patch("app.services.game_service.manager.broadcast", new_callable=AsyncMock):
        response = await start_game_logic("game1", request, mock_session)
        
        assert response.started is True
        assert len(response.players) == 6
        assert len(response.turn_order) == 6
        assert "Carlos" in response.players