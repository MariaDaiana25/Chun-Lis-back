"""
Este test valida el endpoint principal para levantar la carta superior del mazo (feature SCRUM-50).
El jugador toma la carta de arriba y se actualiza su mano.
Si buscas el test para tomar cartas específicas, se encuentra en test_draw_card.py.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from app.main import app
from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand
from app.services.card_service import draw_from_deck
from app.schemas.card_schema import DrawFromDeckRequest


@pytest.mark.asyncio
async def test_draw_from_deck_success():
    """Prueba exitosa de sacar carta del mazo"""
    # Datos de prueba
    game = Game(id="test_game", started=True, 
                deck=["carta_1", "carta_2", "carta_3"])
    game.players = [Player(id=1, name="TestPlayer", game_id="test_game")]
    hand = Hand(id=1, player_id=1, game_id="test_game", cards=["carta_inicial"])
    
    # Permitir levantar 1 carta este turno
    game.cartas_por_levantar = {"1": 1}
    
    # Request de prueba
    request = DrawFromDeckRequest(player_id=1)
    
    # Mock de la sesión
    mock_session = AsyncMock()
    
    # Mock del resultado de la consulta del juego
    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = game
    
    # Mock del resultado de la consulta de la mano
    mock_result_hand = MagicMock()
    mock_result_hand.scalars.return_value.first.return_value = hand
    
    # Configurar session.execute para que devuelva resultados diferentes
    mock_session.execute.side_effect = [mock_result_game, mock_result_hand]
    mock_session.get.return_value = game.players[0]
    mock_session.commit = AsyncMock()
    
    with patch('app.services.card_service.manager') as mock_manager:
        mock_manager.broadcast = AsyncMock()
        
        # Ejecutar la función
        response = await draw_from_deck("test_game", request, mock_session)
        
        # Verificaciones
        assert response.player_id == 1
        assert response.added_card == "carta_1"
        assert response.remaining_deck == 2
        assert "carta_1" in response.player_hand
        assert "carta_inicial" in response.player_hand
        
        # Verificar que se llamó al broadcast
        mock_manager.broadcast.assert_called_once()
        mock_session.commit.assert_called_once()


@pytest.mark.asyncio 
async def test_draw_from_deck_game_not_started():
    """Prueba sacar carta cuando la partida no ha comenzado"""
    # Datos de prueba
    game = Game(id="test_game", started=False, 
                deck=["carta_1", "carta_2", "carta_3"])
    game.players = [Player(id=1, name="TestPlayer", game_id="test_game")]
    game.cartas_por_levantar = {"1": 1}
    
    request = DrawFromDeckRequest(player_id=1)
    
    mock_session = AsyncMock()
    
    # Mock del resultado de la consulta del juego
    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = game
    
    mock_session.execute.return_value = mock_result_game
    
    # Debería lanzar HTTPException
    with pytest.raises(Exception) as exc_info:
        await draw_from_deck("test_game", request, mock_session)
    
    assert "La partida no ha comenzado" in str(exc_info.value)


@pytest.mark.asyncio
async def test_draw_from_deck_empty_deck():
    """Prueba sacar carta cuando el mazo está vacío"""
    # Datos de prueba
    game = Game(id="test_game", started=True, deck=[])
    game.players = [Player(id=1, name="TestPlayer", game_id="test_game")]
    hand = Hand(id=1, player_id=1, game_id="test_game", cards=["carta_inicial"])
    game.cartas_por_levantar = {"1": 1}
    
    request = DrawFromDeckRequest(player_id=1)
    
    mock_session = AsyncMock()
    
    # Mock del resultado de la consulta del juego
    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = game
    
    # Mock del resultado de la consulta de la mano
    mock_result_hand = MagicMock()
    mock_result_hand.scalars.return_value.first.return_value = hand
    
    mock_session.execute.side_effect = [mock_result_game, mock_result_hand]
    mock_session.get.return_value = game.players[0]
    
    # Debería lanzar HTTPException
    with pytest.raises(Exception) as exc_info:
        await draw_from_deck("test_game", request, mock_session)
    
    assert "No hay cartas en el mazo" in str(exc_info.value)


@pytest.mark.asyncio
async def test_draw_from_deck_no_draws_left():
    """Prueba sacar carta cuando el jugador no puede levantar más cartas este turno"""
    game = Game(id="test_game", started=True, deck=["carta_1"])
    game.players = [Player(id=1, name="TestPlayer", game_id="test_game")]
    hand = Hand(id=1, player_id=1, game_id="test_game", cards=["carta_inicial"])
    game.cartas_por_levantar = {"1": 0}  # No puede levantar más cartas

    request = DrawFromDeckRequest(player_id=1)

    mock_session = AsyncMock()
    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = game
    mock_result_hand = MagicMock()
    mock_result_hand.scalars.return_value.first.return_value = hand
    mock_session.execute.side_effect = [mock_result_game, mock_result_hand]
    mock_session.get.return_value = game.players[0]

    with patch('app.services.card_service.manager') as mock_manager:
        mock_manager.broadcast = AsyncMock()
        with pytest.raises(Exception) as exc_info:
            await draw_from_deck("test_game", request, mock_session)
        assert "No puedes levantar más cartas este turno" in str(exc_info.value)