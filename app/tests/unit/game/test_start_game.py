# pylint: disable=missing-function-docstring, wrong-import-position, unused-import

"""
Tests para la funcionalidad de iniciar partidas en el juego.
ACTUALIZADO: Tests ajustados para verificar creación de manos al iniciar partida
"""

import sys
import os
from datetime import date, datetime

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.schemas.schemas import StartGameRequest, StartGameResponse
from app.services.game_service import start_game_logic
from app.services.exceptions import GameError


# Mock classes para evitar problemas de SQLAlchemy en tests
class MockPlayer:
    def __init__(self, id, name, birthdate):
        self.id = id
        self.name = name
        self.birthdate = birthdate

class MockGame:
    def __init__(self, id, started, max_players):
        self.id = id
        self.started = started
        self.max_players = max_players
        self.players = []
        self.deck = []
        self.draft_deck = []
        self.discard_pile = []


@pytest.mark.asyncio
async def test_start_game_success():
    player1 = MockPlayer(id=1, name="Ana", birthdate=date(1995, 5, 15))
    player2 = MockPlayer(id=2, name="Bruno", birthdate=date(1985, 12, 20))
    player3 = MockPlayer(id=3, name="Carlos", birthdate=date(2000, 3, 10))
    game = MockGame(id="game1", started=False, max_players=4)
    game.players = [player1, player2, player3]
    request = StartGameRequest(host_id=1)

    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    mock_session.commit = AsyncMock()
    mock_session.rollback = AsyncMock()

    # Mock para la consulta de la partida
    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = game

    # Mock para la consulta de manos (siempre devuelve None)
    mock_result_hand = MagicMock()
    mock_result_hand.scalars.return_value.first.return_value = None

    # El primer execute es para la partida, los siguientes para las manos
    mock_session.execute.side_effect = [mock_result_game, mock_result_hand, mock_result_hand, mock_result_hand]

    # Patch the deck generators to deterministic large decks so the logic
    # has enough cards for the 6-player scenario and the test is stable.
    with patch("app.services.game_service.generar_mazo_inicial", return_value=[f"Card{i}" for i in range(1,200)]), \
         patch("app.services.game_service.generar_mazo_secretos_por_jugadores", return_value=["Secret"]*16 + ["You're the Murderer!!", "You're the Accomplice!"]), \
         patch("app.services.game_service.manager.broadcast", new_callable=AsyncMock):
        response = await start_game_logic("game1", request, mock_session)

    assert response.id == "game1"
    assert response.started is True
    assert response.max_players == 4
    assert len(response.players) == 3
    assert "Ana" in response.players
    assert "Bruno" in response.players
    assert "Carlos" in response.players
    assert len(response.turn_order) == 3
    assert game.started is True
    assert mock_session.add.call_count == 3, "Debería crear 3 manos (una por jugador)"
    mock_session.commit.assert_awaited()
    # Validar draft y descarte
    assert isinstance(game.draft_deck, list)
    assert isinstance(game.discard_pile, list)
    assert len(game.draft_deck) == 3, "El draft debe tener 3 cartas al iniciar la partida"
    assert len(game.discard_pile) == 1, "El descarte debe tener 1 carta al iniciar la partida"


@pytest.mark.asyncio
async def test_start_game_not_found():
    """Test cuando la partida no existe"""
    request = StartGameRequest(host_id=1)
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = None
    mock_session.execute.return_value = mock_result

    with pytest.raises(GameError) as exc_info:
        await start_game_logic("nonexistent_game", request, mock_session)

    assert exc_info.value.code == 404
    assert "La partida no existe" in str(exc_info.value)


@pytest.mark.asyncio
async def test_start_game_already_started():
    """Test cuando la partida ya ha comenzado"""

    game = MockGame(id="game1", started=True, max_players=4)
    game.players = [
        MockPlayer(id=1, name="Ana", birthdate=date(1995, 5, 15)),
        MockPlayer(id=2, name="Bruno", birthdate=date(1985, 12, 20)),
        MockPlayer(id=3, name="Carlos", birthdate=date(2000, 3, 10))
    ]

    request = StartGameRequest(host_id=1)

    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result

    # Ejecutar y verificar que lanza GameError
    with pytest.raises(GameError) as exc_info:
        await start_game_logic("game1", request, mock_session)
    assert exc_info.value.code == 400
    assert "La partida ya ha comenzado" in str(exc_info.value)


@pytest.mark.asyncio
async def test_start_game_insufficient_players():
    """Test cuando no hay suficientes jugadores (menos de 2)"""
    game = MockGame(id="game1", started=False, max_players=4)
    game.players = [
        MockPlayer(id=1, name="Ana", birthdate=date(1995, 5, 15))
    ]
    request = StartGameRequest(host_id=1)
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result

    with pytest.raises(GameError) as exc_info:
        await start_game_logic("game1", request, mock_session)

    assert exc_info.value.code == 400
    assert "Cantidad de jugadores insuficiente para iniciar" in str(exc_info.value)


@pytest.mark.asyncio
async def test_start_game_host_not_in_game():
    """Test cuando el host no está en la partida"""
    game = MockGame(id="game1", started=False, max_players=4)
    game.players = [
        MockPlayer(id=2, name="Bruno", birthdate=date(1985, 12, 20)),
        MockPlayer(id=3, name="Carlos", birthdate=date(2000, 3, 10)),
        MockPlayer(id=4, name="Diana", birthdate=date(1992, 8, 5))
    ]
    request = StartGameRequest(host_id=1)  # El jugador 1 no está en la partida
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result

    with pytest.raises(GameError) as exc_info:
        await start_game_logic("game1", request, mock_session)

    assert exc_info.value.code == 403
    assert "Solo el host puede iniciar la partida" in str(exc_info.value)


@pytest.mark.asyncio
async def test_start_game_turn_order_calculation():
    """Test específico para verificar el cálculo del orden de turnos"""
    
    # Crear jugadores con fechas específicas para probar el algoritmo
    # Agatha Christie nació el 15/09/1890
    ac_date = date(1890, 9, 15)
    
    # Jugador más cercano a AC (diferencia mínima)
    player1 = MockPlayer(id=1, name="Cercano", birthdate=date(1890, 9, 10))  # 5 días de diferencia
    # Jugadores más lejanos
    player2 = MockPlayer(id=2, name="Medio", birthdate=date(1895, 9, 15))    # 5 años de diferencia
    player3 = MockPlayer(id=3, name="Lejano", birthdate=date(1950, 9, 15))   # 60 años de diferencia
    
    game = MockGame(id="game1", started=False, max_players=4)
    game.players = [player2, player3, player1]  # Orden mezclado intencionalmente
    
    request = StartGameRequest(host_id=1)
    
    # Mock de la sesión
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.add = MagicMock()  # Fix: Agregar mock para session.add
    mock_session.commit = AsyncMock()
    
    with patch("app.services.game_service.generar_mazo_inicial", return_value=[f"Card{i}" for i in range(1,200)]), \
         patch("app.services.game_service.generar_mazo_secretos_por_jugadores", return_value=["Secret"]*16 + ["You're the Murderer!!", "You're the Accomplice!"]), \
         patch("app.services.game_service.manager.broadcast", new_callable=AsyncMock):
        response = await start_game_logic("game1", request, mock_session)
        
        # Verificar que el primer jugador en el orden de turnos sea el más cercano a AC
        assert response.turn_order[0] == "Cercano"
        
        # Verificar que todos los jugadores estén en el orden de turnos
        assert len(response.turn_order) == 3
        assert "Cercano" in response.turn_order
        assert "Medio" in response.turn_order
        assert "Lejano" in response.turn_order


@pytest.mark.asyncio
async def test_start_game_with_minimum_players():
    """Test de inicio con exactamente 2 jugadores (mínimo requerido)"""
    
    game = MockGame(id="game1", started=False, max_players=6)
    # CAMBIO: Ahora solo 2 jugadores para probar el mínimo
    game.players = [
        MockPlayer(id=1, name="Ana", birthdate=date(1995, 5, 15)),
        MockPlayer(id=2, name="Bruno", birthdate=date(1985, 12, 20))
    ]
    
    request = StartGameRequest(host_id=1)
    
    mock_session = AsyncMock()
    mock_session.add = MagicMock()  # Para las manos
    mock_session.commit = AsyncMock()

    # Mock para la consulta de la partida
    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = game

    # Mock para la consulta de manos (siempre devuelve None)
    mock_result_hand = MagicMock()
    mock_result_hand.scalars.return_value.first.return_value = None

    # El primer execute es para la partida, los siguientes para las manos
    mock_session.execute.side_effect = [mock_result_game, mock_result_hand, mock_result_hand]

    with patch("app.services.game_service.manager.broadcast", new_callable=AsyncMock):
        response = await start_game_logic("game1", request, mock_session)
        assert response.started is True
        assert len(response.players) == 2
        assert len(response.turn_order) == 2
        assert mock_session.add.call_count == 2


@pytest.mark.asyncio
async def test_start_game_database_error():
    """Test cuando ocurre un error en la base de datos"""
    
    game = MockGame(id="game1", started=False, max_players=4)
    game.players = [
        MockPlayer(id=1, name="Ana", birthdate=date(1995, 5, 15)),
        MockPlayer(id=2, name="Bruno", birthdate=date(1985, 12, 20)),
        MockPlayer(id=3, name="Carlos", birthdate=date(2000, 3, 10))
    ]
    
    request = StartGameRequest(host_id=1)
    
    # Mock de la sesión que falla en commit
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.add = MagicMock()  # Fix: Agregar mock para session.add
    mock_session.commit.side_effect = Exception("Database error")
    mock_session.rollback = AsyncMock()
    
    with pytest.raises(GameError) as exc_info:
        await start_game_logic("game1", request, mock_session)
    
    assert exc_info.value.code == 500
    assert "No se pudo iniciar la partida" in str(exc_info.value)
    
    # Verificar que se hizo rollback
    mock_session.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_start_game_with_maximum_players():
    """Test de inicio con el máximo de jugadores permitidos"""
    
    game = MockGame(id="game1", started=False, max_players=6)
    game.players = [
        MockPlayer(id=1, name="Ana", birthdate=date(1995, 5, 15)),
        MockPlayer(id=2, name="Bruno", birthdate=date(1985, 12, 20)),
        MockPlayer(id=3, name="Carlos", birthdate=date(2000, 3, 10)),
        MockPlayer(id=4, name="Diana", birthdate=date(1992, 8, 5)),
        MockPlayer(id=5, name="Eduardo", birthdate=date(1988, 11, 25)),
        MockPlayer(id=6, name="Fernanda", birthdate=date(1997, 2, 14))
    ]
    request = StartGameRequest(host_id=3)  # Carlos es el host

    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    mock_session.commit = AsyncMock()

    # Mock para la consulta de la partida
    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = game

    # Mock para la consulta de manos (siempre devuelve None)
    mock_result_hand = MagicMock()
    mock_result_hand.scalars.return_value.first.return_value = None

    # El primer execute es para la partida, los siguientes para las manos
    mock_session.execute.side_effect = [
        mock_result_game,
        *[mock_result_hand for _ in range(6)]
    ]

    # Patch the deck generators to deterministic large decks so the logic
    # has enough cards for the 6-player scenario and the test is stable.
    with patch("app.services.game_service.generar_mazo_inicial", return_value=[f"Card{i}" for i in range(1,200)]), \
         patch("app.services.game_service.generar_mazo_secretos_por_jugadores", return_value=["Secret"]*17 + ["You're the Murderer!!", "You're the Accomplice!"]), \
         patch("app.services.game_service.manager.broadcast", new_callable=AsyncMock):
        response = await start_game_logic("game1", request, mock_session)
        assert response.started is True
        assert len(response.players) == 6
        assert len(response.turn_order) == 6
        assert "Carlos" in response.players
        assert mock_session.add.call_count == 6
        # Validar draft y descarte
        assert isinstance(game.draft_deck, list)
        assert isinstance(game.discard_pile, list)
        assert len(game.draft_deck) == 3, "El draft debe tener 3 cartas al iniciar la partida"
        assert len(game.discard_pile) == 1, "El descarte debe tener 1 carta al iniciar la partida"