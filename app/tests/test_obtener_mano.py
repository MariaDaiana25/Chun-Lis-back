# pylint: disable=missing-function-docstring, wrong-import-position, unused-import

import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock

from app.models.hand import Hand
from app.services.hand_service import obtener_mano



@pytest.mark.asyncio
async def test_obtener_mano_success():
    # Simular una mano con algunas cartas (depende de cómo la tengas modelada)
    mano = Hand(id=1, game_id="game1", player_id=1, cards="AS,KH,2D")  # ejemplo

    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars_one_or_none.return_value = mano
    mock_session.execute.return_value = mock_result

    resultado = await obtener_mano(mock_session, "game1", 1)
    assert resultado == mano

@pytest.mark.asyncio
async def test_obtener_mano_no_encontrada():
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars_one_or_none.return_value = None
    mock_session.execute.return_value = mock_result

    resultado = await obtener_mano(mock_session, "game1", 999)
    assert resultado is None
