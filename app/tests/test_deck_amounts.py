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

from app.schemas.schemas import DrawCardRequest, DiscardCardRequest
from app.schemas.hand_schema import DeckResponse
from app.services.hand_service import (tomar_carta,descarte_carta,cantidad_mazo_regular_y_descarte)
from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand


@pytest.mark.asyncio
async def test_cantidad_mazo_regular_y_descarte_success():
    # Partida con mazo y descarte definidos
    game_ = Game(id="game1", started=True, max_players=4)
    game_.regular_deck = ["carta_1", "carta_2", "carta_3"]
    game_.discard_pile = ["desc_1", "desc_2"]

    mock_session = AsyncMock()

    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = game_

    # Simulamos la ejecución de la consulta
    mock_session.execute.return_value = mock_result_game

    response = await cantidad_mazo_regular_y_descarte("game1", mock_session)

    assert response.game_id == "game1"
    assert response.regular_deck == 3
    assert response.discard_pile == 2


@pytest.mark.asyncio
async def test_cantidad_mazo_regular_y_descarte_game_not_found():
    # Partida inexistente
    mock_session = AsyncMock()

    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = None

    mock_session.execute.return_value = mock_result_game

    with pytest.raises(HTTPException) as e:
        await cantidad_mazo_regular_y_descarte("gameX", mock_session)

    assert e.value.status_code == 404
    assert "partida no encontrada" in e.value.detail.lower()