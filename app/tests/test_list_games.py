# pylint: disable=missing-function-docstring, wrong-import-position, unused-import

"""Test para probar funcionalidad de listar partidas"""

import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi import HTTPException

from app.services.game_service import list_games_logic
from app.schemas.schemas import GameStateResponse


class MockPlayer:
    def __init__(self, name):
        self.name = name


class MockGame:
    def __init__(self, id, started, max_players, player_names=None):
        self.id = id
        self.started = started
        self.max_players = max_players
        self.players = [MockPlayer(name) for name in (player_names or [])]


@pytest.mark.asyncio
async def test_list_games_success():
    """Test escenario exitoso listar partidas"""
    
    partida1 = MockGame(id="game1", started=False, max_players=4, player_names=["Ana", "Bruno"])
    partida2 = MockGame(id="game2", started=True, max_players=5, player_names=["Carlos"])
    partida3 = MockGame(id="game3", started=False, max_players=6, player_names=[])
    
    partidas = [partida1, partida2, partida3]

    # Mock SQLAlchemy para evitar problemas de configuración
    with patch('app.services.game_service.select') as mock_select, \
         patch('app.services.game_service.selectinload') as mock_selectinload:

        mock_session = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = partidas
        mock_session.execute.return_value = mock_result

        response = await list_games_logic(mock_session)

        # Verificaciones individuales ¿agregar mas?
        assert len(response) == 3
        
        # partida1
        assert response[0].id == "game1"
        assert response[0].started is False
        assert response[0].max_players == 4
        assert response[0].players == ["Ana", "Bruno"]
        
        # partida2
        assert response[1].id == "game2"
        assert response[1].started is True
        assert response[1].max_players == 5
        assert response[1].players == ["Carlos"]
        
        # partida3
        assert response[2].id == "game3"
        assert response[2].started is False
        assert response[2].max_players == 6
        assert response[2].players == []

        mock_session.execute.assert_awaited_once()


@pytest.mark.asyncio 
async def test_list_games_db_error():
    """Test cuando ocurre error en la base de datos"""
    
    # Mock SQLAlchemy para evitar problemas de configuración
    with patch('app.services.game_service.select') as mock_select, \
         patch('app.services.game_service.selectinload') as mock_selectinload:
    
        mock_session = AsyncMock()
        mock_session.execute.side_effect = Exception("DB Error")
        mock_session.rollback = AsyncMock()

        with pytest.raises(HTTPException) as exc_info:
            await list_games_logic(mock_session)
        
        assert exc_info.value.status_code == 500
        assert "Error al listar partidas" in exc_info.value.detail

        mock_session.execute.assert_awaited_once()
        mock_session.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_list_games_session_none():
    """Test cuando la sesión es None"""
    
    with pytest.raises(HTTPException) as exc_info:
        await list_games_logic(None)
    
    assert exc_info.value.status_code == 500
    assert "Error al conectar con el servidor" in exc_info.value.detail