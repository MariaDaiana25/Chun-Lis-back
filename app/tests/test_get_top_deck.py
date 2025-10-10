# pylint: disable=missing-function-docstring, wrong-import-position, unused-import

"""
Tests para la funcionalidad de obtener las 3 cartas superiores del mazo en el juego.
"""

import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock
from app.services.game_service import get_deck_top_cards_logic
from app.models.game_model import Game
from app.models.player_model import Player




def make_session_for_game_and_player(game: Game, player: Player) -> AsyncMock:
    """Crea un AsyncMock de sesión que emula `await session.execute(...)` devolviendo
    resultados cuyos `scalars().first()` retornan `game` y `player` respectivamente.
    """
    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = game
    mock_result_player = MagicMock()
    mock_result_player.scalars.return_value.first.return_value = player
    session = AsyncMock()
    session.execute.side_effect = [mock_result_game, mock_result_player]
    session.get.return_value = player
    return session


def make_request(game_id: str, player_id: int) -> MagicMock:
    req = MagicMock()
    req.game_id = game_id
    req.player_id = player_id
    return req


@pytest.mark.asyncio
async def test_get_deck_top_cards_logic_4_cards_remaning():
    deck_init = ["Card1", "Card2", "Card3", "Card4"]
    card1 = "Card1"
    card2 = "Card2"
    card3 = "Card3"
    card4 = "Card4"

    game = Game(id="game1", deck=deck_init, started=True, current_turn_index=0, turn_order=[1])
    player = Player(id=1, name="Player1")
    request = make_request("game1", 1)
    session = make_session_for_game_and_player(game, player)
    response = await get_deck_top_cards_logic(request, session)
    assert response.top_cards == ["Card1", "Card2", "Card3"]
    assert len(game.deck) == 4


@pytest.mark.asyncio
async def test_get_deck_top_cards_logic_3_cards_remaning():
    deck_init = ["Card1", "Card2", "Card3"]
    card1 = "Card1"
    card2 = "Card2"
    card3 = "Card3"

    game = Game(id="game1", deck=deck_init, started=True, current_turn_index=0, turn_order=[1])
    player = Player(id=1, name="Player1")
    request = make_request("game1", 1)
    session = make_session_for_game_and_player(game, player)

    response = await get_deck_top_cards_logic(request, session)
    assert response.top_cards == ["Card1", "Card2", "Card3"]
    assert len(game.deck) == 3


@pytest.mark.asyncio
async def test_get_deck_top_cards_logic_2_cards_remaning():
    deck_init = ["Card1", "Card2"]
    card1 = "Card1"
    card2 = "Card2"

    game = Game(id="game1", deck=deck_init, started=True, current_turn_index=0, turn_order=[1])
    player = Player(id=1, name="Player1")
    request = make_request("game1", 1)
    session = make_session_for_game_and_player(game, player)

    response = await get_deck_top_cards_logic(request, session)
    assert response.top_cards == ["Card1", "Card2"]
    assert len(game.deck) == 2

@pytest.mark.asyncio
async def test_get_deck_top_cards_logic_1_cards_remaning():
    deck_init = ["Card1"]
    card1 = "Card1"

    game = Game(id="game1", deck=deck_init, started=True, current_turn_index=0, turn_order=[1])
    player = Player(id=1, name="Player1")
    request = make_request("game1", 1)
    session = make_session_for_game_and_player(game, player)

    response = await get_deck_top_cards_logic(request, session)
    assert response.top_cards == ["Card1"]
    assert len(game.deck) == 1

@pytest.mark.asyncio
async def test_get_deck_top_cards_logic_0_cards_remaning():
    deck_init = []
    game = Game(id="game1", deck=deck_init, started=True, current_turn_index=0, turn_order=[1])
    player = Player(id=1, name="Player1")
    request = make_request("game1", 1)
    session = make_session_for_game_and_player(game, player)

    response = await get_deck_top_cards_logic(request, session)
    assert response.top_cards == []
    assert len(game.deck) == 0
