# pylint: disable=missing-function-docstring, wrong-import-position, unused-import

"""Test para probar funcionalidad de cancelar lobby de partida"""

import sys
import os

from app.models.game_model import Game
from app.models.game_model import Game
from app.models.player_model import Player
from app.routers import player

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.exceptions import GameError

from app.services.game_service import cancel_game_lobby_logic
from app.schemas.schemas import CancelGameLobbyRequest, CancelGameLobbyResponse, QuitGameLobbyRequest
from app.tests.unit.secret.test_reveal_secret_logic import make_session_for_game_and_player

def make_request(player_id: int, game_id: int) -> CancelGameLobbyRequest:
    return CancelGameLobbyRequest(host_id=player_id, game_id=game_id)

@pytest.mark.asyncio
async def test_cancel_game_lobby_logic_success():
    """Test escenario exitoso cancelar lobby de partida"""


    game = Game(id="game1", started=False, host_id=2)
    players = [Player(id=1, name="Player1", game_id="game1"), Player(id=2, name="Player2", game_id="game1")]
    game.players = players

    session = make_session_for_game_and_player(game, players[1])
    request = make_request(2, "game1")

    response = await cancel_game_lobby_logic(request, session)

    assert response.success is True
    assert players[0].game_id is None
    assert players[1].game_id is None

@pytest.mark.asyncio
async def test_cancel_game_lobby_logic_game_not_found():
    """Test escenario juego no encontrado al cancelar lobby de partida"""
    
    mock_session = AsyncMock()
    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = None
    mock_session.execute.side_effect = [mock_result_game]

    request = CancelGameLobbyRequest(host_id=1, game_id="game1")
    
    with pytest.raises(GameError) as exc_info:
        await cancel_game_lobby_logic(request, mock_session)
    assert str(exc_info.value) == "Partida no encontrada"

@pytest.mark.asyncio
async def test_cancel_game_lobby_logic_not_host():
    """Test escenario jugador no es host al cancelar lobby de partida"""
    
    game = Game(id="game1", started=False, host_id=2)
    players = [Player(id=1, name="Player1", game_id="game1"), Player(id=2, name="Player2", game_id="game1")]
    game.players = players

    session = make_session_for_game_and_player(game, players[0])
    request = CancelGameLobbyRequest(host_id=1, game_id="game1")

    with pytest.raises(GameError) as exc_info:
        await cancel_game_lobby_logic(request, session)
    assert str(exc_info.value) == "Solo el host puede cancelar la partida"

@pytest.mark.asyncio
async def test_cancel_game_lobby_logic_game_started():
    """Test escenario juego ya iniciado al cancelar lobby de partida"""
    
    game = Game(id="game1", started=True, host_id=2)
    players = [Player(id=1, name="Player1", game_id="game1"), Player(id=2, name="Player2", game_id="game1")]
    game.players = players

    session = make_session_for_game_and_player(game, players[1])
    request = CancelGameLobbyRequest(host_id=2, game_id="game1")

    with pytest.raises(GameError) as exc_info:
        await cancel_game_lobby_logic(request, session)
    assert str(exc_info.value) == "La partida ya ha comenzado"