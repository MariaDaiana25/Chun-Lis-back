# pylint: disable=missing-function-docstring, wrong-import-position, unused-import
"""
Tests para la funcionalidad de obtener información de turno en el juego.
"""
import sys
import os
from datetime import date

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock
from fastapi import HTTPException

from app.services.game_service import get_turn_info_logic
from app.schemas.schemas import TurnInfoResponse

# Mock classes esto es para evitar problemas de SQLAlchemy en tests
class MockPlayer:
    def __init__(self, id, name, birthdate, game_id):
        self.id = id
        self.name = name
        self.birthdate = birthdate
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
async def test_get_turn_info_success():

    '''Test exitoso para obtener la información del turno.'''

    # Se crea el juego y los jugadores para simular el turno

    game_id = "game1"
    player1 = MockPlayer(1, "Ana", date(2000, 1, 1), game_id)
    player2 = MockPlayer(2, "Carlos", date(2001, 2, 2), game_id)
    turn_order = ["Ana", "Carlos"]
    mock_game = MockGame(game_id, True, 2, turn_order, 0)
    mock_game.players = [player1, player2]

    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = mock_game
    mock_session = AsyncMock()
    mock_session.execute.return_value = mock_result

    response = await get_turn_info_logic(game_id, mock_session)
    assert isinstance(response, TurnInfoResponse)
    assert response.game_id == game_id
    assert response.current_player_id == 1
    assert response.current_player_name == "Ana"
    assert response.turn_order == turn_order
    assert response.current_turn_index == 0
    assert response.total_players == 2

@pytest.mark.asyncio
async def test_get_turn_info_game_not_found():

    '''Test en caso de que la partida no exista.'''

    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = None
    mock_session = AsyncMock()
    mock_session.execute.return_value = mock_result

    with pytest.raises(HTTPException) as exc_info:
        await get_turn_info_logic("gameX", mock_session)
    assert exc_info.value.status_code == 404
    assert "Partida no encontrada" in str(exc_info.value.detail)

@pytest.mark.asyncio
async def test_get_turn_info_game_not_started():

    '''Test en caso de que la partida no haya comenzado.'''

    game_id = "game2"
    player1 = MockPlayer(1, "Ana", date(2000, 1, 1), game_id)
    turn_order = ["Ana"]
    mock_game = MockGame(game_id, False, 2, turn_order, 0)
    mock_game.players = [player1]

    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = mock_game
    mock_session = AsyncMock()
    mock_session.execute.return_value = mock_result

    with pytest.raises(HTTPException) as exc_info:
        await get_turn_info_logic(game_id, mock_session)
    assert exc_info.value.status_code == 400
    assert "La partida no ha comenzado" in str(exc_info.value.detail)

@pytest.mark.asyncio
async def test_get_turn_info_no_turn_order():

    '''Test en caso de que no se haya establecido el orden de turnos.'''

    game_id = "game3"
    player1 = MockPlayer(1, "Ana", date(2000, 1, 1), game_id)
    mock_game = MockGame(game_id, True, 2, [], 0)
    mock_game.players = [player1]

    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = mock_game
    mock_session = AsyncMock()
    mock_session.execute.return_value = mock_result

    with pytest.raises(HTTPException) as exc_info:
        await get_turn_info_logic(game_id, mock_session)
    assert exc_info.value.status_code == 400
    assert "Orden de turnos no establecido" in str(exc_info.value.detail)

@pytest.mark.asyncio
async def test_get_turn_info_current_player_not_found():

    '''Test en caso de que el jugador en turno no se encuentre entre los jugadores.'''
    game_id = "game4"
    turn_order = ["Ghost"]
    mock_game = MockGame(game_id, True, 2, turn_order, 0)
    mock_game.players = []

    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = mock_game
    mock_session = AsyncMock()
    mock_session.execute.return_value = mock_result

    with pytest.raises(HTTPException) as exc_info:
        await get_turn_info_logic(game_id, mock_session)
    assert exc_info.value.status_code == 500
    assert "jugador en turno no encontrado" in str(exc_info.value.detail)
