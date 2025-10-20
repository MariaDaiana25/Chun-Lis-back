# pylint: disable=missing-function-docstring, wrong-import-position, unused-import

"""Test para probar funcionalidad de listar partidas"""

import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.exceptions import GameError
from app.models.game_model import Game
from app.models.player_model import Player

from app.services.secret_logic import reveal_secret_logic
from app.schemas.secret_schema import RevealSecretRequest, RevealSecretResponse

def make_session_for_game_and_player(game: MagicMock, player: MagicMock) -> AsyncMock:
    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = game
    session = AsyncMock()
    session.execute.side_effect = [mock_result_game]
    session.get.return_value = player
    return session

def make_request(game_id: str, player_id: int, secret: str) -> RevealSecretRequest:
    return RevealSecretRequest(game_id=game_id, player_id=player_id, secret=secret)

@pytest.mark.asyncio
async def test_reveal_secret_logic_success():
    session = make_session_for_game_and_player(
        MagicMock(spec=Game),
        MagicMock(spec=Player)
    )
    secretos_init = {"1": ["Secreto", "Secreto", "Secreto"]}

    game = Game(id="game1", secretos_por_jugador = secretos_init ,started=True, current_turn_index=0, turn_order=[1])
    player = Player(id=1, name="Player1", revealed_secrets={"1": []}, is_in_social_disgrace=False, forever_disgraced=False)
    request = make_request("game1", 1, "Secreto")

    session = make_session_for_game_and_player(game, player)
    response = await reveal_secret_logic(request, session)
    assert response.success is True
    assert response.revealed_secret == "Secreto"
    assert len(player.revealed_secrets)==1
    assert "Secreto" in player.revealed_secrets["1"]
    assert len(game.secretos_por_jugador["1"]) == 2
    assert player.is_in_social_disgrace is False
    assert player.forever_disgraced is False
    
@pytest.mark.asyncio
async def test_reveal_secret_logic_all_secrets_revealed():
    session = make_session_for_game_and_player(
        MagicMock(spec=Game),
        MagicMock(spec=Player)
    )
    secretos_init = {"1": ["Secreto"]}

    game = Game(id="game1", secretos_por_jugador = secretos_init ,started=True, current_turn_index=0, turn_order=[1])
    player = Player(id=1, name="Player1", revealed_secrets={"1": []}, is_in_social_disgrace=False, forever_disgraced=False)
    request = make_request("game1", 1, "Secreto")
    session = make_session_for_game_and_player(game, player)
    response = await reveal_secret_logic(request, session)
    assert response.success is True
    assert response.revealed_secret == "Secreto"
    assert len(player.revealed_secrets)==1
    assert "Secreto" in player.revealed_secrets["1"]
    assert len(game.secretos_por_jugador["1"]) == 0
    assert player.is_in_social_disgrace is True
    assert player.forever_disgraced is False

#Quedan testear los caso de asesino y complice, 
# pero dependen de start_game_logic(secreto de complice no agregado) 
# y finish_game_logic (caso en el que el asesino pierde no implementado)