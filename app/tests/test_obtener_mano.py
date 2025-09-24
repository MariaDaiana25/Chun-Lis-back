import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock
from app.services.hand_service import obtener_mano
from app.models.hand import Hand



@pytest.mark.asyncio
async def test_obtener_mano_success():
    # Simular una mano con algunas cartas (usando un mock)
    mano_mock = MagicMock()
    mano_mock.id = 1
    mano_mock.game_id = "game1"
    mano_mock.player_id = 1
    mano_mock.cards = ["AS", "KH", "2D"]

    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars_one_or_none.return_value = mano_mock
    mock_session.execute.return_value = mock_result

    resultado = await obtener_mano(mock_session, "game1", 1)
    assert resultado == mano_mock

@pytest.mark.asyncio
async def test_obtener_mano_no_encontrada():
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars_one_or_none.return_value = None
    mock_session.execute.return_value = mock_result

    resultado = await obtener_mano(mock_session, "game1", 999)
    assert resultado is None
