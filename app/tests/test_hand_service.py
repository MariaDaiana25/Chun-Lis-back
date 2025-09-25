# pylint: disable=missing-function-docstring, wrong-import-position, unused-import

import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock
from fastapi import HTTPException

from app.models.hand_model import Hand
from app.models.game_model import Game
from app.models.player_model import Player

from app.services.hand_service import obtener_mano, obtener_mano_sin_validaciones



@pytest.mark.asyncio
async def test_obtener_mano_success():
    # Simular una mano con algunas cartas (depende de cómo la tengas modelada)
    mano = Hand(id=1, game_id="game1", player_id=1, cards="AS,KH,2D")  # ejemplo

    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.one_or_none.return_value = mano
    mock_session.execute.return_value = mock_result

    resultado = await obtener_mano(mock_session, "game1", 1)
    assert resultado == mano

@pytest.mark.asyncio
async def test_obtener_mano_no_encontrada():
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.one_or_none.return_value = None
    mock_session.execute.return_value = mock_result

    resultado = await obtener_mano(mock_session, "game1", 999)
    assert resultado is None

@pytest.mark.asyncio
async def test_obtener_mano_sin_validaciones_success():
    """Test obtener mano sin validaciones exitoso"""
    game = Game(id="game1")
    player = Player(id=1, name="Test", game_id="game1")
    hand = Hand(id=1, game_id="game1", player_id=1, cards=["AS", "KH", "2D"])

    mock_session = AsyncMock()
    mock_session.get.return_value = game

    # Mock player query
    mock_player_result = MagicMock()
    mock_player_result.scalars.return_value.first.return_value = player

    # Mock hand query
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand

    mock_session.execute.side_effect = [mock_player_result, mock_hand_result]

    result = await obtener_mano_sin_validaciones(mock_session, "game1", 1)
    
    assert result == ["AS", "KH", "2D"]


@pytest.mark.asyncio
async def test_obtener_mano_sin_validaciones_game_not_found():
    """Test partida no encontrada sin autenticacion"""
    mock_session = AsyncMock()
    mock_session.get.return_value = None

    with pytest.raises(HTTPException) as exc_info:
        await obtener_mano_sin_validaciones(mock_session, "nonexistent", 1)
    
    assert exc_info.value.status_code == 404
    assert "Partida no encontrada" in str(exc_info.value.detail)


@pytest.mark.asyncio
async def test_obtener_mano_sin_validaciones_player_not_found():

    """Test jugador no encontrado en la partida sin autenticacion"""

    game = Game(id="game1")
    mock_session = AsyncMock()
    mock_session.get.return_value = game

    # Mock player query returning None
    mock_player_result = MagicMock()
    mock_player_result.scalars.return_value.first.return_value = None
    mock_session.execute.return_value = mock_player_result

    with pytest.raises(HTTPException) as exc_info:
        await obtener_mano_sin_validaciones(mock_session, "game1", 999)
    
    assert exc_info.value.status_code == 404
    assert "Jugador no encontrado en la partida" in str(exc_info.value.detail)


@pytest.mark.asyncio
async def test_obtener_mano_sin_validaciones_hand_not_found():

    """Test mano no encontrada sin autenticacion"""
    game = Game(id="game1")
    player = Player(id=1, name="Test", game_id="game1")

    mock_session = AsyncMock()
    mock_session.get.return_value = game

    # Mock player query
    mock_player_result = MagicMock()
    mock_player_result.scalars.return_value.first.return_value = player

    # Mock hand query returning None
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = None

    mock_session.execute.side_effect = [mock_player_result, mock_hand_result]

    with pytest.raises(HTTPException) as exc_info:
        await obtener_mano_sin_validaciones(mock_session, "game1", 1)
    
    assert exc_info.value.status_code == 404
    assert "Mano no encontrada" in str(exc_info.value.detail)
