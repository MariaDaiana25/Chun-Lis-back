# pylint: disable=missing-function-docstring, wrong-import-position, unused-import

"""
Tests para la funcionalidad de unirse a partidas en el juego.
ACTUALIZADO: Tests ajustados para usar player_id en lugar de player_name
"""

import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi import HTTPException

from app.schemas.schemas import JoinGameRequest
from app.services.game_service import join_game_logic
from app.models.game_model import Game
from app.models.player_model import Player


@pytest.mark.asyncio
async def test_join_game_success():

    # CAMBIO: Ahora join_game usa un jugador EXISTENTE en lugar de crear uno nuevo

    # Acá se crea una partida que puede tener hasta 4 jugadores y todavía no empezó
    game = Game(id="game1", started=False, max_players=4, host_id=1)
    game.players = []

    # CAMBIO: Mock de jugador existente que se quiere unir
    existing_player = Player(id=2, name="Ana", birthdate="1995-05-15", game_id=None)

    # CAMBIO: Mock del request - ahora usa player_id
    request = JoinGameRequest(game_id="game1", player_id=2)

    # Mock de session
    mock_session = AsyncMock()
    
    # Mock session.execute() para que devuelva la partida
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    
    # CAMBIO: Mock session.get() para devolver el jugador existente
    mock_session.get.return_value = existing_player
    
    mock_session.commit = AsyncMock()

    # fake_refresh para simular que después de agregar a "Ana" a la partida,
    # la lista de jugadores se actualiza para incluir a "Ana"
    async def fake_refresh(game_obj):
        game_obj.players.append(existing_player)
    mock_session.refresh.side_effect = fake_refresh

    # Para evitar usar el WebSocket real, PATCH del manager.broadcast
    with patch("app.services.game_service.manager.broadcast", new_callable=AsyncMock) as mock_broadcast:
        
        # Se ejecuta la función que va a unir a "Ana" a la partida
        response = await join_game_logic(request, mock_session)

        # Verificaciones:        
        assert response.id == "game1"
        assert response.started is False
        assert response.max_players == 4

        # Se verifica que "Ana" esté en la lista de jugadores
        assert "Ana" in response.players
        assert len(response.players) == 1

        # CAMBIO: Verificar que buscó el jugador por ID
        mock_session.get.assert_called_once_with(Player, 2)
        
        # Se comprueba que la base de datos haya guardado el cambio
        mock_session.commit.assert_awaited_once()

        # Se asegura que se haya enviado la notificación por WebSockets
        mock_broadcast.assert_awaited_once_with("game1", {
            "event": "player_joined",
            "player": "Ana",  # CAMBIO: Ahora usa existing_player.name
            "players": ["Ana"]
        })

@pytest.mark.asyncio
async def test_join_game_player_not_found():
    # NUEVO: Test para jugador que no existe

    game = Game(id="game1", started=False, max_players=4, host_id=1)
    game.players = []

    request = JoinGameRequest(game_id="game1", player_id=999)

    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.get.return_value = None  # Jugador no existe

    # Se espera que lance una excepción HTTP 404
    with pytest.raises(HTTPException) as excinfo:
        await join_game_logic(request, mock_session)

    assert excinfo.value.status_code == 404
    assert "Jugador con ID 999 no encontrado" in excinfo.value.detail


@pytest.mark.asyncio
async def test_join_game_player_already_in_another_game():
    # NUEVO: Test para jugador que ya está en otra partida

    game = Game(id="game1", started=False, max_players=4, host_id=1)
    game.players = []

    # Jugador que ya está en otra partida
    existing_player = Player(id=2, name="Ana", birthdate="1995-05-15", game_id="otra-partida")

    request = JoinGameRequest(game_id="game1", player_id=2)

    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.get.return_value = existing_player

    # Se espera que lance una excepción HTTP 400
    with pytest.raises(HTTPException) as excinfo:
        await join_game_logic(request, mock_session)

    assert excinfo.value.status_code == 400
    assert "El jugador Ana ya está en una partida" in excinfo.value.detail


@pytest.mark.asyncio
async def test_join_game_not_found():
    # Simulación de que la partida no existe

    request = JoinGameRequest(game_id="game-inexistente", player_id=1)

    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = None  # Partida no existe
    mock_session.execute.return_value = mock_result

    # Se espera que lance una excepción HTTP 404
    with pytest.raises(HTTPException) as excinfo:
        await join_game_logic(request, mock_session)

    assert excinfo.value.status_code == 404
    assert excinfo.value.detail == "Partida no encontrada"
    request = JoinGameRequest(game_id="nonexistent_game", player_id=1)

    # Mock de session.execute() para que devuelva None
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = None
    mock_session.execute.return_value = mock_result

    # Se ejecuta la función y se espera que lance una excepción
    with pytest.raises(HTTPException) as excinfo:
        await join_game_logic(request, mock_session)

    # Verifica que el código de error sea 404
    # y que el mensaje sea el esperado

    assert excinfo.value.status_code == 404
    assert excinfo.value.detail == "Partida no encontrada"

    # Verifica que no se haya intentado agregar o
    # confirmar cambios en la base de datos
    mock_session.commit.assert_not_awaited()

@pytest.mark.asyncio
async def test_join_game_already_started():
    # Simulación de una partida que ya empezó

    # Se crea una partida que ya empezó
    game = Game(id="game2", started=True, max_players=4)
    game.players = [Player(name="Juan", game_id="game2")]

    # Mock del request
    request = JoinGameRequest(game_id="game2", player_id=2)
    
    # Mock de session
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    
    # Mock jugador existente
    existing_player = Player(id=2, name="Ana", birthdate="1995-05-15", game_id=None)
    mock_session.get.return_value = existing_player

    # Se ejecuta la función y se espera que lance una excepción
    with pytest.raises(HTTPException) as excinfo:
        await join_game_logic(request, mock_session)

    # Verifica que el código de error sea 400
    # y que el mensaje sea el esperado

    assert excinfo.value.status_code == 400
    assert excinfo.value.detail == "La partida ya ha comenzado"

    # Verifica que no se haya intentado agregar o
    # confirmar cambios en la base de datos
    # Esto asegura que si la partida empez,
    # no se agreguen más jugadores, ni que se hagan cambios
    # en la base de datos
    mock_session.commit.assert_not_awaited()

@pytest.mark.asyncio
async def test_join_game_full():
    # Simulación de una partida llena

    # Se crea una partida que ya tiene el máximo de jugadores
    game = Game(id="game3", started=False, max_players=2)
    game.players = [Player(name="Juan", game_id="game3"), Player(name="Pedro", game_id="game3")]

    # Mock del request
    request = JoinGameRequest(game_id="game3", player_id=3)
    
    # Mock de session
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    
    # Mock jugador existente que quiere unirse
    existing_player = Player(id=3, name="Carlos", birthdate="1990-01-01", game_id=None)
    mock_session.get.return_value = existing_player

    # Se ejecuta la función y se espera que lance una excepción
    with pytest.raises(HTTPException) as excinfo:
        await join_game_logic(request, mock_session)

    # Verifica que el código de error sea 400
    # y que el mensaje sea el esperado
    assert excinfo.value.status_code == 400
    assert excinfo.value.detail == "La partida está llena"

    # Verifica que no se haya intentado agregar o
    # confirmar cambios en la base de datos
    # Esto asegura que si la partida está llena,
    # no se agreguen más jugadores, ni que se hagan cambios
    mock_session.commit.assert_not_awaited()

@pytest.mark.asyncio
async def test_join_game_duplicate_player():
    # CAMBIO: Este test ya no es relevante porque ahora verificamos por player_id
    # y la lógica cambió. En su lugar, probamos que un jugador ya en la partida no pueda unirse
    
    # Se crea una partida con un jugador con ID=1
    existing_player_in_game = Player(id=1, name="Ana", birthdate="1995-05-15", game_id="game4")
    game = Game(id="game4", started=False, max_players=4, host_id=1)
    game.players = [existing_player_in_game]

    # Mock del request - el mismo jugador intenta unirse de nuevo
    request = JoinGameRequest(game_id="game4", player_id=1)

    # Mock de session
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    
    # Mock del jugador que ya está en la partida
    mock_session.get.return_value = existing_player_in_game

    # Se ejecuta la función y se espera que lance una excepción
    with pytest.raises(HTTPException) as excinfo:
        await join_game_logic(request, mock_session)

    # Verifica que el código de error sea 400
    assert excinfo.value.status_code == 400
    assert "El jugador Ana ya está en una partida" in excinfo.value.detail
    # no se agreguen más jugadores, ni que se hagan cambios
    mock_session.commit.assert_not_awaited()
