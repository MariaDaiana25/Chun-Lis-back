# pylint: disable=missing-function-docstring, wrong-import-position, unused-import

"""
Tests para la funcionalidad de crear partidas en el juego.
"""

import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi import HTTPException

from app.schemas.schemas import JoinGameRequest
from app.services.game_service import create_game_logic
from app.models.game import Game, Player


@pytest.mark.asyncio
async def test_create_game_success():
    # Simulación de creación exitosa de una partida

    # Mock de session.execute() para que devuelva la partida
    # Se usa mock para simular la sesión de la base de datos y
    # que devuelve la partida cuando la buscamos
    mock_session = AsyncMock()
    mock_session.add = MagicMock() 
    mock_session.commit = AsyncMock()
    mock_session.rollback = AsyncMock()

    # Se ejecuta con 4 jugadores máximo
    response = await create_game_logic(4, mock_session)

    assert "id" in response
    assert isinstance(response["id"], str)

    # Se comprueba que la base de datos haya guardado Game
    mock_session.add.assert_called_once()
    mock_session.commit.assert_awaited_once()
    mock_session.rollback.assert_not_awaited()

    # Se verifica Game con 4 jugadores
    added_game = mock_session.add.call_args[0][0]
    assert isinstance(added_game, Game)
    assert added_game.max_players == 4
    assert added_game.started is False


@pytest.mark.asyncio
async def test_create_game_too_few_players():
    # Se intenta crear una partida con menos de 2 jugadores

    mock_session = AsyncMock()

    # Se espera que lance una excepción HTTP 400
    with pytest.raises(HTTPException) as excinfo:
        await create_game_logic(1, mock_session)

    assert excinfo.value.status_code == 400
    assert excinfo.value.detail == "Cantidad de jugadores insuficiente"

    if hasattr(mock_session, 'commit'):
        mock_session.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_game_too_many_players():
    # Se intenta crear una partida con más de 6 jugadores

    mock_session = AsyncMock()

    # Se espera que lance una excepción HTTP 400
    with pytest.raises(HTTPException) as excinfo:
        await create_game_logic(10, mock_session)

    assert excinfo.value.status_code == 400
    assert excinfo.value.detail == "Cantidad de jugadores excesiva"

    if hasattr(mock_session, 'commit'):
        mock_session.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_game_db_error():
    # Error en la base de datos durante el commit

    # Mock de la sesión para simular la base de datos
    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    mock_session.commit = AsyncMock(side_effect=Exception("DB error"))
    mock_session.rollback = AsyncMock()

    # Se espera que lance una excepción HTTP 500
    with pytest.raises(HTTPException) as excinfo:
        await create_game_logic(4, mock_session)

    assert excinfo.value.status_code == 500
    assert excinfo.value.detail == "No se pudo crear la partida"

    # Se comprueba que se haya hecho rollback
    mock_session.rollback.assert_awaited_once()