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

from app.services.hand_service import obtener_mano, obtener_mano_con_validaciones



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

@pytest.mark.asyncio
async def test_obtener_mano_con_validaciones():
    game = Game(id="game1")
    player = Player(id=1, name="Test", game_id="game1")
    mano = Hand(id=1, game_id="game1", player_id=1, cards="AS,KH,2D")  # ejemplo

    mock_session = AsyncMock()

    mock_session.get.return_value = game

    mock_result_player = MagicMock()
    mock_result_player.scalars.return_value.first.return_value = player

    def execute_side_effect(*args, **kwargs):
        if "Player" in str(args[0]):
            return mock_result_player
        else:
            mock_result_hand = MagicMock()
            mock_result_hand.scalars.return_value.first.return_value = mano
            return mock_result_hand

    mock_session.execute.side_effect = execute_side_effect

    cards = await obtener_mano_con_validaciones(
        mock_session,
        "game1",
        1,
        current_user_id=1,
        is_admin=False
    )
    assert cards == mano.cards


@pytest.mark.asyncio
async def test_obtener_mano_con_validaciones_game_not_found():
    mock_session = AsyncMock()
    mock_session.get.return_value = None  # Juego no encontrado

    with pytest.raises(HTTPException) as excinfo:
        await obtener_mano_con_validaciones(
            mock_session,
            "gameX",
            1,
            current_user_id=1,
            is_admin=False
        )
    assert excinfo.value.status_code == 404
    assert excinfo.value.detail == "Partida no encontrada"


@pytest.mark.asyncio
async def test_obtener_mano_con_validaciones_player_not_found():
    game = Game(id="game1")
    mock_session = AsyncMock()
    mock_session.get.return_value = game

    # Simular que no encuentra el jugador
    mock_result_player = MagicMock()
    mock_result_player.scalars.return_value.first.return_value = None
    mock_session.execute.return_value = mock_result_player

    with pytest.raises(HTTPException) as excinfo:
        await obtener_mano_con_validaciones(
            mock_session,
            "game1",
            999,
            current_user_id=1,
            is_admin=False
        )
    assert excinfo.value.status_code == 404
    assert excinfo.value.detail == "Jugador no encontrado en la partida"


@pytest.mark.asyncio
async def test_obtener_mano_con_validaciones_access_denied():
    game = Game(id="game1")
    player = Player(id=2, game_id="game1")  # jugador diferente del current_user_id
    mock_session = AsyncMock()
    mock_session.get.return_value = game

    mock_result_player = MagicMock()
    mock_result_player.scalars.return_value.first.return_value = player
    mock_session.execute.return_value = mock_result_player

    with pytest.raises(HTTPException) as excinfo:
        await obtener_mano_con_validaciones(
            mock_session,
            "game1",
            2,
            current_user_id=1,  # diferente jugador
            is_admin=False
        )
    assert excinfo.value.status_code == 403
    assert excinfo.value.detail == "No tienes permiso para ver esta mano"


@pytest.mark.asyncio
async def test_obtener_mano_con_validaciones_hand_not_found():
    game = Game(id="game1")
    player = Player(id=1, game_id="game1")
    mock_session = AsyncMock()
    mock_session.get.return_value = game

    mock_result_player = MagicMock()
    mock_result_player.scalars.return_value.first.return_value = player

    mock_result_hand = MagicMock()
    mock_result_hand.scalars.return_value.first.return_value = None

    # Contador para devolver mocks en orden

    # Controla que devuelve el mock_session.execute() en cada llamada,
    # ya que en la función real hace dos llamdas.
    calls = 0
    def execute_side_effect(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            return mock_result_player  # Primera llamada -> jugador encontrado
        elif calls == 2:
            return mock_result_hand    # Segunda llamada -> mano no encontrada
        return MagicMock()

    mock_session.execute.side_effect = execute_side_effect

    with pytest.raises(HTTPException) as excinfo:
        await obtener_mano_con_validaciones(
            mock_session,
            "game1",
            1,
            current_user_id=1,
            is_admin=False
        )
    assert excinfo.value.status_code == 404
    assert excinfo.value.detail == "Mano no encontrada"
