# pylint: disable=missing-function-docstring, wrong-import-position, unused-import

"""
Tests para la funcionalidad de tomar cartas del mazo en el juego.
"""

import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi import HTTPException

from app.schemas.card_schema import DrawCardRequest
from app.schemas.schemas import DiscardCardRequest
from app.schemas.deck_schema import DeckResponse
from app.services.game_service import cantidad_mazo_regular_y_descarte
from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand


@pytest.mark.asyncio
async def test_cantidad_mazo_regular_y_descarte_success():
    """
    Prueba exitosa: retorna las cantidades correctas de mazo regular y descarte.
    """

    game_ = Game(id="game1", started=True, max_players=4)
    game_.deck = ["carta_1", "carta_2", "carta_3"]
    game_.discard_pile = ["desc_1", "desc_2"]

    mock_session = AsyncMock()
    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = game_
    mock_session.execute.return_value = mock_result_game

    response = await cantidad_mazo_regular_y_descarte("game1", mock_session)
    assert response.regular_deck_count == 3
    assert response.discard_pile_count == 2


@pytest.mark.asyncio
async def test_cantidad_mazo_regular_y_descarte_game_not_found():
    """
    Prueba de error: partida no encontrada.
    """
    mock_session = AsyncMock()
    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = None
    mock_session.execute.return_value = mock_result_game

    from app.services.exceptions import GameError
    with pytest.raises(GameError) as e:
        await cantidad_mazo_regular_y_descarte("gameX", mock_session)
    assert e.value.code == 404
    assert "partida no encontrada" in str(e.value).lower()