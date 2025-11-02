# pylint: disable=missing-function-docstring, wrong-import-position, unused-import

import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.exceptions import GameError
from app.models.game_model import Game
from app.models.player_model import Player

from app.services.secret_logic import hide_secret_logic
from app.schemas.secret_schema import HideSecretRequest, HideSecretResponse

def make_session_for_game_and_player(game: MagicMock, player: MagicMock) -> AsyncMock:
    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = game
    session = AsyncMock()
    session.execute.side_effect = [mock_result_game]
    session.get.return_value = player
    return session

def make_request(game_id: str, player_id: int, secret: str)->HideSecretRequest:
    return HideSecretRequest(game_id=game_id, player_id=player_id, secret=secret)

@pytest.mark.asyncio
async def test_hide_secret_logic_success():
    """Caso exitoso cuando el jugador no esta en desgracia social"""
    session = make_session_for_game_and_player(
        MagicMock(spec=Game),
        MagicMock(spec=Player)
    )
    secret_init = {"1": ["Secret"]}
    game = Game(id="game1", secretos_por_jugador = secret_init ,started=True)
    player = Player(id=1, name="Player1", revealed_secrets={"1": ["Secret"]}, is_in_social_disgrace=False, forever_disgraced=False)
    request = make_request("game1", 1, "Secret")
    
    session = make_session_for_game_and_player(game, player)
    response = await hide_secret_logic(request, session)

    assert response.success is True
    assert response.hidden_secret == "Secret"
    assert len(player.revealed_secrets["1"]) == 0
    assert "Secret" in game.secretos_por_jugador["1"]
    assert player.is_in_social_disgrace is False
    assert player.forever_disgraced is False


@pytest.mark.asyncio
async def test_hide_secret_social_disgrace():
    """Caso exitoso cuando el jugador esta en desgracia social y sale de ella al ocultar un secreto"""
    session = make_session_for_game_and_player(
        MagicMock(spec=Game),
        MagicMock(spec=Player)
    )
    secret_init = {"1": []}
    game = Game(id="game1", secretos_por_jugador = secret_init ,started=True)
    player = Player(id=1, name="Player1", revealed_secrets={"1": ["Secret"]}, is_in_social_disgrace=True, forever_disgraced=False)
    request = make_request("game1", 1, "Secret")
    
    session = make_session_for_game_and_player(game, player)
    response = await hide_secret_logic(request, session)

    assert response.success is True
    assert response.hidden_secret == "Secret"
    assert len(player.revealed_secrets["1"]) == 0
    assert "Secret" in game.secretos_por_jugador["1"]
    assert len(game.secretos_por_jugador["1"]) == 1
    assert player.is_in_social_disgrace is False
    assert player.forever_disgraced is False

@pytest.mark.asyncio
async def test_hide_secret_not_revealed_error():
    """Caso de error cuando el secreto no ha sido revelado por el jugador"""
    session = make_session_for_game_and_player(
        MagicMock(spec=Game),
        MagicMock(spec=Player)
    )
    secret_init = {"1": []}
    game = Game(id="game1", secretos_por_jugador = secret_init ,started=True)
    player = Player(id=1, name="Player1", revealed_secrets={"1": []}, is_in_social_disgrace=False, forever_disgraced=False)
    request = make_request("game1", 1, "Secret")
    
    session = make_session_for_game_and_player(game, player)
    
    with pytest.raises(GameError) as exc_info:
        await hide_secret_logic(request, session)

    assert str(exc_info.value) == "Secret Secret not revealed by player 1"

@pytest.mark.asyncio
async def test_hide_secret_game_and_player_not_found():
    """Caso de error cuando el juego o el jugador no existen"""
    session = make_session_for_game_and_player(
        MagicMock(spec=Game),
        MagicMock(spec=Player)
    )
    game = None
    player = None
    request = make_request("game1", 1, "Secret")
    
    session = make_session_for_game_and_player(game, player)
    
    with pytest.raises(GameError) as exc_info:
        await hide_secret_logic(request, session)

    assert str(exc_info.value) == "Game game1 not found"

@pytest.mark.asyncio
async def test_hide_secret_when_secret_not_found():
    """Caso de error cuando el secreto no existe en el juego"""
    session = make_session_for_game_and_player(
        MagicMock(spec=Game),
        MagicMock(spec=Player)
    )
    secret_init = {"1": ["OtherSecret"]}
    game = Game(id="game1", secretos_por_jugador = secret_init ,started=True)
    player = Player(id=1, name="Player1", revealed_secrets={"1": ["Secret"]}, is_in_social_disgrace=False, forever_disgraced=False)
    request = make_request("game1", 1, "Secret")
    
    session = make_session_for_game_and_player(game, player)
    
    with pytest.raises(GameError) as exc_info:
        await hide_secret_logic(request, session)
    assert str(exc_info.value) == "Secret Secret not revealed by player 1"

@pytest.mark.asyncio
async def test_hide_secret_cannot_hide_accomplice_or_murderer():
    """Caso de error cuando se intenta ocultar un secreto que no puede ser ocultado"""
    session = make_session_for_game_and_player(
        MagicMock(spec=Game),
        MagicMock(spec=Player)
    )
    secret_init = {"1": []}
    game = Game(id="game1", secretos_por_jugador = secret_init ,started=True)
    player = Player(id=1, name="Player1", revealed_secrets={"1": ["You're the Accomplice!"]}, is_in_social_disgrace=False, forever_disgraced=True)
    request = make_request("game1", 1, "You're the Accomplice!")

    session = make_session_for_game_and_player(game, player)
    with pytest.raises(GameError) as exc_info:
        await hide_secret_logic(request, session)
    assert str(exc_info.value) == "Secret You're the Accomplice! cannot be hidden once revealed" or str(exc_info.value) == "Secret not found"