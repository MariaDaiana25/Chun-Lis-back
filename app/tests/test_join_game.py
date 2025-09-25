# pylint: disable=missing-function-docstring, wrong-import-position, unused-import

"""
Tests para la funcionalidad de unirse a partidas en el juego.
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

    # Simulación de un jugador que pueda unirse a una partida existente

    # Acá se crea una partida que puede tener hasta 4 jugadores y todavía no empezó
    game = Game(id="game1", started = False, max_players=4)
    game.players = []

    # Mock del request
    # Se prepara la solicitud para que el jugador "Ana" se una a la partida "game1"

    request = JoinGameRequest(game_id="game1", player_name="Ana")

    # Mock de session.execute() para que devuelva la partida
    # Se usa mock para simular la sesión de la base de datos y
    # que devuelve la partida cuando la buscamos

    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result

    # fake_refresh para simular que después de agregar a "Ana" a la partida,
    # la lista de jugadores se actualiza para incluir a "Ana"
    # esto simula el comportamiento de session.refresh que en SQLAlchemy actualiza el
    # objeto "game" con los datos más recientes de la base de datos.
    # Esto se usa ya que en el test no hay una base de datos real.


    async def fake_refresh(game):
        game.players.append(Player(name="Ana", game_id="game1"))
    mock_session.refresh.side_effect = fake_refresh

    # commit y add son síncronos, por eso usar MagicMock
    mock_session.commit = AsyncMock()
    mock_session.add = MagicMock()

    # Para evitar usar el WebSocket real, PATCH del manager.broadcast
    # Se simula el envío de mensajes por WebSocket para que no se use las conexiones
    # reales en el test.
    with patch("app.services.game_service.manager.broadcast", new_callable=AsyncMock) as mock_broadcast:
        
        # Se ejecuta la función que va a unir a "Ana" a la partida

        response = await join_game_logic(request, mock_session)


        # Verificaciones:        
        # Se verifica que la respuesta tenga de forma correcta la información de dicha
        # partida y que "Ana" se encuentre en la lista de jugadores.

        assert response.id== "game1"
        assert response.started is False
        assert response.max_players == 4

        # Se verifica que "Ana" esté en la lista de jugadores y que solo haya
        # un jugador y que no hayan duplicados.

        #assert any(player.name == "Ana" for player in response.players)
        assert "Ana" in response.players
        assert len(response.players) == 1

        # Se comprueba que la base de datos haya guardado el cambio en la base de datos.
        mock_session.commit.assert_awaited_once()

        # Se asegura que se haya enviado la notificación por WebSockets.

        mock_broadcast.assert_awaited_once_with("game1", {
            "event": "player_joined",
            "player": "Ana",
            "players": ["Ana"]
        })

@pytest.mark.asyncio
async def test_join_game_not_found():
    # Simulación de que la partida no existe

    # Mock del request
    request = JoinGameRequest(game_id="nonexistent_game", player_name="Ana")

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
    request = JoinGameRequest(game_id="game2", player_name="Ana")

    # Mock de session.execute() para que devuelva la partida
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result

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
    request = JoinGameRequest(game_id="game3", player_name="Ana")
    # Mock de session.execute() para que devuelva la partida
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result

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
    # Simulación de un jugador que ya está en la partida

    # Se crea una partida con un jugador "Ana"
    game = Game(id="game4", started=False, max_players=4)
    game.players = [Player(name="Ana", game_id="game4")]

    # Mock del request
    request = JoinGameRequest(game_id="game4", player_name="Ana")

    # Mock de session.execute() para que devuelva la partida
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result

    # Se ejecuta la función y se espera que lance una excepción
    with pytest.raises(HTTPException) as excinfo:
        await join_game_logic(request, mock_session)

    # Verifica que el código de error sea 400
    # y que el mensaje sea el esperado
    assert excinfo.value.status_code == 400
    assert excinfo.value.detail == "El jugador ya está en la partida"

    # Verifica que no se haya intentado agregar o
    # confirmar cambios en la base de datos
    # Esto asegura que si el jugador ya está en la partida,
    # no se agreguen más jugadores, ni que se hagan cambios
    mock_session.commit.assert_not_awaited()
