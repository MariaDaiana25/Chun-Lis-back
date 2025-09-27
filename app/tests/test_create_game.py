# pylint: disable=missing-function-docstring, wrong-import-position, unused-import

"""
Tests para la funcionalidad de crear partidas en el juego.
ACTUALIZADO: Tests ajustados para usar GameCreateRequest con player_id
"""

import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi import HTTPException

from app.schemas.schemas import GameCreateRequest, GameCreateResponse
from app.services.game_service import create_game_logic
from app.models.game_model import Game
from app.models.player_model import Player


@pytest.mark.asyncio
async def test_create_game_success():
    # CAMBIO: Ahora create_game necesita un jugador existente como anfitrión
    
    # Mock de jugador existente (anfitrión)
    mock_player = Player(id=1, name="Ana", birthdate="1995-05-15", game_id=None)
    
    # Mock de session
    mock_session = AsyncMock()
    mock_session.get.return_value = mock_player  # Simula encontrar el jugador
    mock_session.add = MagicMock() 
    mock_session.commit = AsyncMock()
    mock_session.rollback = AsyncMock()

    # CAMBIO: Ahora usa GameCreateRequest en lugar de parámetros individuales
    request = GameCreateRequest(player_id=1, max_players=4, private=False)
    
    # Se ejecuta el servicio
    response = await create_game_logic(request, mock_session)

    # CAMBIO: Verificar que devuelve GameCreateResponse
    assert isinstance(response, GameCreateResponse)
    assert hasattr(response, 'id')
    assert isinstance(response.id, str)

    # Se comprueba que buscó el jugador
    mock_session.get.assert_called_once_with(Player, 1)
    
    # Se comprueba que la base de datos haya guardado Game
    mock_session.add.assert_called_once()
    # CAMBIO: Ahora se llama commit() dos veces (crear partida + unir jugador)
    assert mock_session.commit.await_count == 2
    mock_session.rollback.assert_not_awaited()

    # Se verifica Game con 4 jugadores
    added_game = mock_session.add.call_args[0][0]
    assert isinstance(added_game, Game)
    assert added_game.max_players == 4
    assert added_game.started is False
    assert added_game.host_id == 1  # NUEVO: Verificar host_id


@pytest.mark.asyncio
async def test_create_game_too_few_players():
    # Se intenta crear una partida con menos de 2 jugadores

    mock_player = Player(id=1, name="Ana", birthdate="1995-05-15", game_id=None)
    mock_session = AsyncMock()
    mock_session.get.return_value = mock_player

    # CAMBIO: Usar GameCreateRequest
    request = GameCreateRequest(player_id=1, max_players=1, private=False)

    # Se espera que lance una excepción HTTP 400
    with pytest.raises(HTTPException) as excinfo:
        await create_game_logic(request, mock_session)

    assert excinfo.value.status_code == 400
    assert excinfo.value.detail == "Cantidad de jugadores insuficiente"

    if hasattr(mock_session, 'commit'):
        mock_session.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_game_too_many_players():
    # Se intenta crear una partida con más de 6 jugadores

    mock_player = Player(id=1, name="Ana", birthdate="1995-05-15", game_id=None)
    mock_session = AsyncMock()
    mock_session.get.return_value = mock_player

    # CAMBIO: Usar GameCreateRequest
    request = GameCreateRequest(player_id=1, max_players=10, private=False)

    # Se espera que lance una excepción HTTP 400
    with pytest.raises(HTTPException) as excinfo:
        await create_game_logic(request, mock_session)

    assert excinfo.value.status_code == 400
    assert excinfo.value.detail == "Cantidad de jugadores excesiva"

    if hasattr(mock_session, 'commit'):
        mock_session.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_game_player_not_found():
    # NUEVO: Test para jugador no encontrado

    mock_session = AsyncMock()
    mock_session.get.return_value = None  # Jugador no existe

    request = GameCreateRequest(player_id=999, max_players=4, private=False)

    # Se espera que lance una excepción HTTP 404
    with pytest.raises(HTTPException) as excinfo:
        await create_game_logic(request, mock_session)

    assert excinfo.value.status_code == 404
    assert "Jugador con ID 999 no encontrado" in excinfo.value.detail


@pytest.mark.asyncio
async def test_create_game_player_already_in_game():
    # NUEVO: Test para jugador que ya está en otra partida

    mock_player = Player(id=1, name="Ana", birthdate="1995-05-15", game_id="otra-partida")
    mock_session = AsyncMock()
    mock_session.get.return_value = mock_player

    request = GameCreateRequest(player_id=1, max_players=4, private=False)

    # Se espera que lance una excepción HTTP 400
    with pytest.raises(HTTPException) as excinfo:
        await create_game_logic(request, mock_session)

    assert excinfo.value.status_code == 400
    assert "El jugador Ana ya está en la partida otra-partida" in excinfo.value.detail

    # Se comprueba que se haya hecho rollback
    mock_session.rollback.assert_awaited_once()