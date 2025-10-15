# pylint: disable=missing-function-docstring, wrong-import-position, unused-import

"""
Tests para la funcionalidad de obtener las 3 cartas superiores del mazo en el juego.
"""

import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock
from app.services.game_service import get_deck_top_cards_logic, GameError
from app.models.game_model import Game
from app.models.player_model import Player





def make_session_for_game(game: Game) -> AsyncMock:
    """Crea un AsyncMock de sesión que emula `await session.execute(...)` devolviendo
    resultados cuyos `scalars().first()` retornan `game`.
    """
    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = game
    session = AsyncMock()
    session.execute.return_value = mock_result_game
    return session



def make_request(game_id: str) -> MagicMock:
    req = MagicMock()
    req.game_id = game_id
    return req


@pytest.mark.asyncio
async def test_get_deck_top_cards_logic_3_cards_remaning():
    deck_init = ["Card1", "Card2", "Card3"]
    game = Game(id="game1", deck=deck_init, started=True, current_turn_index=0, turn_order=[1])
    request = make_request("game1")
    session = make_session_for_game(game)

    response = await get_deck_top_cards_logic(request, session)
    assert response.top_cards == ["Card1", "Card2", "Card3"]



@pytest.mark.asyncio
async def test_get_deck_top_cards_logic_2_cards_remaning():
    deck_init = ["Card1", "Card2"]
    game = Game(id="game1", deck=deck_init, started=True, current_turn_index=0, turn_order=[1])
    request = make_request("game1")
    session = make_session_for_game(game)

    response = await get_deck_top_cards_logic(request, session)
    assert response.top_cards == ["Card1", "Card2"]


@pytest.mark.asyncio
async def test_get_deck_top_cards_logic_1_cards_remaning():
    deck_init = ["Card1"]
    game = Game(id="game1", deck=deck_init, started=True, current_turn_index=0, turn_order=[1])
    request = make_request("game1")
    session = make_session_for_game(game)

    response = await get_deck_top_cards_logic(request, session)
    assert response.top_cards == ["Card1"]


@pytest.mark.asyncio
async def test_get_deck_top_cards_logic_0_cards_remaning():
    deck_init = []
    game = Game(id="game1", deck=deck_init, started=True, current_turn_index=0, turn_order=[1])
    request = make_request("game1")
    session = make_session_for_game(game)

    with pytest.raises(GameError) as exc_info:
        await get_deck_top_cards_logic(request, session)
    assert "mazo principal está vacío" in str(exc_info.value)
