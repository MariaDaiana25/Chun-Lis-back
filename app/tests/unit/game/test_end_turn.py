# pylint: disable=missing-function-docstring, wrong-import-position, unused-import

"""
Tests para la funcionalidad de terminar turno en el juego.
"""

import sys
import os
from datetime import date

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.exceptions import GameError

from app.schemas.schemas import EndTurnRequest, EndTurnResponse
from app.services.game_service import end_turn_logic


# Mock classes para evitar problemas de SQLAlchemy en tests
class MockPlayer:
    def __init__(self, id, name, game_id):
        self.id = id
        self.name = name
        self.game_id = game_id


class MockHand:
    def __init__(self, player_id, game_id, cards=None):
        self.player_id = player_id
        self.game_id = game_id
        self.cards = cards if cards is not None else ["C1", "C2", "C3", "C4", "C5", "C6"]


class MockGame:
    def __init__(self, id, started, max_players, turn_order=None, current_turn_index=0, turn_phase="discard_and_end_turn", discard_pile=None):
        self.id = id
        self.started = started
        self.max_players = max_players
        self.turn_order = turn_order or []
        self.current_turn_index = current_turn_index
        self.players = []
        self.turn_phase = turn_phase
        self.discard_pile = discard_pile if discard_pile is not None else ["descartada"]


@pytest.mark.asyncio
async def test_end_turn_success():

    """Test exitoso de terminar turno"""
    
    # Crear jugadores y partida
    player1 = MockPlayer(id=1, name="Ana", game_id="game1")
    player2 = MockPlayer(id=2, name="Bruno", game_id="game1")
    player3 = MockPlayer(id=3, name="Carlos", game_id="game1")
    
    game = MockGame(
        id="game1", 
        started=True, 
        max_players=4,
        turn_order=["Ana", "Bruno", "Carlos"],
        current_turn_index=0,
        turn_phase="discard_and_end_turn",
        discard_pile=["descartada"]
    )
    game.players = [player1, player2, player3]
    
    request = EndTurnRequest(player_id=1, game_id="game1")  # Ana termina su turno
    
    # Mock de la mano
    hand1 = MockHand(player_id=1, game_id="game1", cards=["C1", "C2", "C3", "C4", "C5", "C6"])
    
    # Mock de la sesión
    mock_session = AsyncMock()
    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = game
    mock_result_hand = MagicMock()
    mock_result_hand.scalars.return_value.first.return_value = hand1
    
    # Configurar execute para retornar diferentes resultados según la query
    mock_session.execute.side_effect = [mock_result_game, mock_result_hand]
    mock_session.get.return_value = player1
    mock_session.commit = AsyncMock()
    
    # Mock del WebSocket
    with patch("app.services.game_service.manager.broadcast", new_callable=AsyncMock) as mock_broadcast:
        
        # Ejecutar la función
        response = await end_turn_logic(request, mock_session)
        
        # Verificaciones
        assert response.success is True
        assert response.next_player_name == "Bruno"  # Es el siguiente jugador
        assert response.current_turn_index == 1
        assert response.next_player_id == 2
        
        # Verificar que el turno avanzó en la partida
        assert game.current_turn_index == 1
        
        # Verifica que se llama al commit para guardar los cambios
        mock_session.commit.assert_awaited_once()
        
        # Verificar notificación por WebSocket
        mock_broadcast.assert_awaited_once()
        call_args = mock_broadcast.call_args[0]
        assert call_args[0] == "game1"  # Esto es el game_id
        assert call_args[1]["event"] == "turn_ended"
        assert call_args[1]["previous_player"] == "Ana"
        assert call_args[1]["current_player"] == "Bruno"


@pytest.mark.asyncio
async def test_end_turn_game_not_found():

    """Test cuando la partida no existe"""

    request = EndTurnRequest(player_id=1, game_id="noexistente")
    
    # Mock de la sesión en partida no encontrada
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = None  # Acá no se encontró la partida
    mock_session.execute.return_value = mock_result
    
    # Verificar que se levantó excepción
    with pytest.raises(GameError) as exc_info:
        await end_turn_logic(request, mock_session)
    assert exc_info.value.code == 404
    assert "Partida no encontrada" in str(exc_info.value)


@pytest.mark.asyncio
async def test_end_turn_game_not_started():

    """Test cuando la partida no ha empezado"""

    player1 = MockPlayer(id=1, name="Ana", game_id="game1")
    
    game = MockGame(
        id="game1", 
        started=False,  # Partida todavía no empezó
        max_players=4,
        turn_order=["Ana"],
        current_turn_index=0,
        turn_phase="discard_and_end_turn",
        discard_pile=["descartada"]
    )
    
    request = EndTurnRequest(player_id=1, game_id="game1")
    
    # Mock de la sesión
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.get.return_value = player1
    
    # Verificar que se levantó excepción
    with pytest.raises(GameError) as exc_info:
        await end_turn_logic(request, mock_session)
    assert exc_info.value.code == 400
    assert "La partida no ha comenzado" in str(exc_info.value)


@pytest.mark.asyncio
async def test_end_turn_not_player_turn():

    """Test cuando no es el turno del jugador"""

    player1 = MockPlayer(id=1, name="Ana", game_id="game1")
    player2 = MockPlayer(id=2, name="Bruno", game_id="game1")
    
    game = MockGame(
        id="game1", 
        started=True, 
        max_players=4,
        turn_order=["Ana", "Bruno"],
        current_turn_index=1,
        turn_phase="discard_and_end_turn",
        discard_pile=["descartada"]
    )
    game.players = [player1, player2]
    
    request = EndTurnRequest(player_id=1, game_id="game1")  # Ana trata de terminar su turno
    
    # Mock de la sesión
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.get.return_value = player1
    
    # Verificar que se levantó excepción
    with pytest.raises(GameError) as exc_info:
        await end_turn_logic(request, mock_session)
    assert exc_info.value.code == 403
    assert "No es tu turno" in str(exc_info.value)


@pytest.mark.asyncio
async def test_end_turn_player_not_in_game():

    """Test cuando el jugador no está en la partida"""

    player1 = MockPlayer(id=1, name="Ana", game_id="game1")
    player2 = MockPlayer(id=2, name="Bruno", game_id="game1")
    
    game = MockGame(
        id="game1", 
        started=True, 
        max_players=4,
        turn_order=["Ana", "Bruno"],
        current_turn_index=0,
        turn_phase="discard_and_end_turn",
        discard_pile=["descartada"]
    )
    game.players = [player1, player2]
    
    # Carlos (id=3) no está en la partida pero trata de terminar turno
    request = EndTurnRequest(player_id=3, game_id="game1")
    
    # Mock de la sesión
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.get.return_value = None  # Jugador no fue encontrado o no está en la partida

    # Verificar que se levantó excepción
    with pytest.raises(GameError) as exc_info:
        await end_turn_logic(request, mock_session)
    assert exc_info.value.code == 404
    assert "Jugador no está en la partida" in str(exc_info.value)


@pytest.mark.asyncio
async def test_end_turn_cycle_back_to_first_player():

    """Test cuando el último jugador termina turno y vuelve al primero"""

    player1 = MockPlayer(id=1, name="Ana", game_id="game1")
    player2 = MockPlayer(id=2, name="Bruno", game_id="game1")
    
    game = MockGame(
        id="game1", 
        started=True, 
        max_players=4,
        turn_order=["Ana", "Bruno"],
        current_turn_index=1,
        turn_phase="discard_and_end_turn",
        discard_pile=["descartada"]
    )
    game.players = [player1, player2]
    
    request = EndTurnRequest(player_id=2, game_id="game1")  # Bruno termina su turno
    
    # Mock de la mano
    hand2 = MockHand(player_id=2, game_id="game1", cards=["C1", "C2", "C3", "C4", "C5", "C6"])
    
    # Mock de la sesión
    mock_session = AsyncMock()
    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = game
    mock_result_hand = MagicMock()
    mock_result_hand.scalars.return_value.first.return_value = hand2
    
    # Configurar execute para retornar diferentes resultados según la query
    mock_session.execute.side_effect = [mock_result_game, mock_result_hand]
    mock_session.get.return_value = player2
    mock_session.commit = AsyncMock()
    
    # Mock del WebSocket
    with patch("app.services.game_service.manager.broadcast", new_callable=AsyncMock) as mock_broadcast:
        
        # Ejecutar la función
        response = await end_turn_logic(request, mock_session)
        
        # Verificaciones - debe volver al primer jugador
        assert response.success is True
        assert response.next_player_name == "Ana"  # Vuelve a Ana
        assert response.current_turn_index == 0  # Índice 0 (primer jugador)
        assert response.next_player_id == 1
        
        # Verificar que el turno se reinició en el juego
        assert game.current_turn_index == 0


    @pytest.mark.asyncio
    async def test_end_turn_moves_table_cards_to_discard():
        """Si el jugador dejó cartas visibles en mesa (table_cards) y el descarte está vacío,
        al hacer end_turn esas entradas deben moverse al discard_pile y el turno avanzar.
        """

        # Preparar jugadores y partida
        player1 = MockPlayer(id=1, name="Ana", game_id="game1")
        player2 = MockPlayer(id=2, name="Bruno", game_id="game1")

        game = MockGame(
            id="game1",
            started=True,
            max_players=4,
            turn_order=["Ana", "Bruno"],
            current_turn_index=0,
            turn_phase="discard_and_end_turn",
            discard_pile=[]  # descarte vacío
        )
        game.players = [player1, player2]
        # Simular que Ana jugó 'Another Victim' y quedó registrada en table_cards
        game.table_cards = [{"card": "Another Victim", "player_id": 1, "played_at": "ts"}]

        request = EndTurnRequest(player_id=1, game_id="game1")

        # Mock de la sesión
        mock_session = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalars.return_value.first.return_value = game
        mock_session.execute.return_value = mock_result
        mock_session.get.return_value = player1
        mock_session.commit = AsyncMock()

        # Ejecutar con mock del broadcast
        with patch("app.services.game_service.manager.broadcast", new_callable=AsyncMock) as mock_broadcast:
            response = await end_turn_logic(request, mock_session)

            assert response.success is True
            # La entrada en table_cards del jugador debe haber sido movida al discard_pile
            assert any(c == "Another Victim" for c in game.discard_pile)
            # Ahora ya no debe existir en table_cards
            assert not any(tc.get('player_id') == 1 for tc in getattr(game, 'table_cards', []))
            # Turno avanzó
            assert game.current_turn_index == 1
            mock_session.commit.assert_awaited_once()
            mock_broadcast.assert_awaited_once()


@pytest.mark.asyncio
async def test_end_turn_no_turn_order():

    """Test cuando no hay orden de turnos establecido"""

    player1 = MockPlayer(id=1, name="Ana", game_id="game1")
    
    game = MockGame(
        id="game1", 
        started=True, 
        max_players=4,
        turn_order=[],
        current_turn_index=0,
        turn_phase="discard_and_end_turn",
        discard_pile=["descartada"]
    )
    game.players = [player1]
    
    request = EndTurnRequest(player_id=1, game_id="game1")
    
    # Mock de la sesión
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.get.return_value = player1

    # Verificar que se levantó excepción
    with pytest.raises(GameError) as exc_info:
        await end_turn_logic(request, mock_session)
    assert exc_info.value.code == 400
    assert "Orden de turnos no establecido" in str(exc_info.value)