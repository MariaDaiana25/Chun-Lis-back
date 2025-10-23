# pylint: disable=missing-function-docstring, wrong-import-position, unused-import

"""Test para probar funcionalidad de robar secreto"""

import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.exceptions import GameError
from app.models.game_model import Game
from app.models.player_model import Player

from app.services.secret_logic import steal_secret_logic
from app.schemas.secret_schema import RevealSecretRequest, StealSecretRequest, StealSecretResponse

def make_session_for_game_and_players(game: MagicMock, player1: MagicMock, player2: MagicMock) -> AsyncMock:
    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = game
    session = AsyncMock()
    session.execute.side_effect = [mock_result_game]
    session.get.side_effect = [player1, player2]
    return session

def make_request(game_id: str, origin_player_id: int, destination_player_id: int, secret: str) -> StealSecretRequest:
    return StealSecretRequest(game_id=game_id, origin_player=origin_player_id, destination_player=destination_player_id, secret=secret)

@pytest.mark.asyncio
async def test_steal_secret_logic_success_social_disgrace():
    """Caso cuando desgracia social"""
    session = make_session_for_game_and_players(
        MagicMock(spec=Game),
        MagicMock(spec=Player),
        MagicMock(spec=Player)
    )
    game = Game(id="game1", secretos_por_jugador = {"1":["Secret", "Secret"], "2": ["Secret"]} )
    origin_player = Player(id=1, name="Player1")
    destination_player = Player(id=2, name="Player2")
    
    request = make_request("game1", 1, 2, "Secret")
    session = make_session_for_game_and_players(game, origin_player, destination_player)
    response = await steal_secret_logic(request, session)
    
    assert response.success is True
    assert response.stolen_secret == "Secret"
    assert "Secret" not in game.secretos_por_jugador["2"]
    assert len(game.secretos_por_jugador["1"]) == 3
    assert len(game.secretos_por_jugador["2"]) == 0
    assert destination_player.is_in_social_disgrace is True



@pytest.mark.asyncio
async def test_steal_secret_logic_success_not_social_disgrace():
    """Caso cuando no hay desgracia social"""
    session = make_session_for_game_and_players(
        MagicMock(spec=Game),
        MagicMock(spec=Player),
        MagicMock(spec=Player)
    )
    
    game = Game(id="game1", secretos_por_jugador = {"1":["Secret", "Secret"], 
                                                    "2": ["Secret", "Secret"]} )
    
    origin_player = Player(id=1, name="Player1")
    destination_player = Player(id=2, name="Player2", is_in_social_disgrace=False)
    
    request = make_request("game1", 1, 2, "Secret")
    session = make_session_for_game_and_players(game, origin_player, destination_player)
    response = await steal_secret_logic(request, session)
    
    assert response.success is True
    assert response.stolen_secret == "Secret"
    assert len(game.secretos_por_jugador["1"]) == 3
    assert len(game.secretos_por_jugador["2"]) == 1
    assert destination_player.is_in_social_disgrace is False


@pytest.mark.asyncio
async def test_steal_secret_not_found():
    """Intentar robar un secreto que no existe """
    session = make_session_for_game_and_players(
        MagicMock(spec=Game),
        MagicMock(spec=Player),
        MagicMock(spec=Player)
    )

    game = Game(id="game1", secretos_por_jugador = {"1":["Secret"], "2": ["OtherSecret"]} )
    origin_player = Player(id=1, name="Player1")
    destination_player = Player(id=2, name="Player2")

    request = make_request("game1", 1, 2, "Secret")
    session = make_session_for_game_and_players(game, origin_player, destination_player)

    with pytest.raises(GameError) as exc_info:
        await steal_secret_logic(request, session)
    assert "Server Error" in str(exc_info.value)


@pytest.mark.asyncio
async def test_steal_secret_origin_empty_append():
    """Caso exitoso: el origen no tenia secretos y se le agrega el robado"""
    session = make_session_for_game_and_players(
        MagicMock(spec=Game),
        MagicMock(spec=Player),
        MagicMock(spec=Player)
    )

    game = Game(id="game1", secretos_por_jugador = {"1": [], "2": ["Secret"]} )
    origin_player = Player(id=1, name="Player1")
    destination_player = Player(id=2, name="Player2")

    request = make_request("game1", 1, 2, "Secret")
    session = make_session_for_game_and_players(game, origin_player, destination_player)
    response = await steal_secret_logic(request, session)

    assert response.success is True
    assert response.stolen_secret == "Secret"
    assert len(game.secretos_por_jugador["1"]) == 1
    assert len(game.secretos_por_jugador["2"]) == 0





