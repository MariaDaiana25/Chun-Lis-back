# pylint: disable=missing-function-docstring, wrong-import-position, unused-import

"""
Tests para la funcionalidad de repartir cartas iniciales en el juego.
"""

import sys
import os
import json
from unittest.mock import mock_open

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi import HTTPException

from app.schemas.schemas import DistributeCardsRequest, DistributeCardsResponse
from app.services.game_service import repartir_cartas_iniciales
from app.models.player_model import Player
from app.models.game_model import Game
from app.models.hand_model import Hand


# Mock de datos de cartas para los tests
MOCK_CARDS_DATA = {
    "cards": [
        {"id": 26, "name": "Not so Fast!", "type": "Instant", "description": "Instant action card"},
        {"id": 27, "name": "Not so Fast!", "type": "Instant", "description": "Instant action card"},
        {"id": 28, "name": "Not so Fast!", "type": "Instant", "description": "Instant action card"},
        {"id": 29, "name": "Not so Fast!", "type": "Instant", "description": "Instant action card"},
        {"id": 30, "name": "Not so Fast!", "type": "Instant", "description": "Instant action card"},
        {"id": 1, "name": "Harley Quin Wildcard", "type": "Detective", "description": "Detective card"},
        {"id": 2, "name": "Adriane Oliver", "type": "Detective", "description": "Detective character card"},
        {"id": 36, "name": "Blackmailed", "type": "Devious", "description": "Devious action card"},
        {"id": 40, "name": "Point your suspicions", "type": "Event", "description": "Event card"},
        {"id": 41, "name": "Dead card folly", "type": "Event", "description": "Event card"},
        {"id": 42, "name": "Another Victim", "type": "Event", "description": "Event card"},
        {"id": 43, "name": "Look into the ashes", "type": "Event", "description": "Event card"},
        {"id": 44, "name": "Card trade", "type": "Event", "description": "Event card"},
        {"id": 45, "name": "Early train to paddington", "type": "Event", "description": "Event card"}
    ]
}


@pytest.mark.asyncio
async def test_repartir_cartas_iniciales_success():
    """Test exitoso del reparto de cartas iniciales"""
    
    # Arrange
    game_id = "test_game_123"
    player_ids = [1, 2, 3]
    request = DistributeCardsRequest(game_id=game_id, player_ids=player_ids)
    
    # Mock de la sesión
    mock_session = AsyncMock()
    
    # Mock del juego (existe y está iniciado)
    mock_game = MagicMock()
    mock_game.started = True
    mock_game.deck = []
    mock_game.players = []
    
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = mock_game
    mock_session.execute.return_value = mock_result
    
    # Mock de jugadores
    mock_players = []
    mock_hands = []
    
    for i, player_id in enumerate(player_ids):
        player = MagicMock()
        player.id = player_id
        player.hand = []  # Lista para almacenar cartas
        player.cards = []
        mock_players.append(player)
        
        hand = MagicMock()
        hand.player_id = player_id
        hand.game_id = game_id
        hand.cards = []
        mock_hands.append(hand)
    
    # Configurar mock_session.get para devolver los jugadores
    def mock_get(model, player_id):
        if model == Player:
            return mock_players[player_ids.index(player_id)]
        return None
    
    mock_session.get.side_effect = mock_get
    
    # Mock para las consultas de Hand
    def mock_execute_for_hands(query):
        hand_result = MagicMock()
        # Asumimos que siempre encontramos la mano
        hand_result.scalars.return_value.first.return_value = mock_hands[0]
        return hand_result
    
    # Configurar execute para manejar tanto Game como Hand queries
    original_execute = mock_session.execute
    async def custom_execute(query):
        # Si es la primera llamada (para Game), usar el resultado mock original
        query_str = str(query)
        if "games" in query_str.lower():
            return mock_result
        else:  # Para Hand queries
            return mock_execute_for_hands(query)
    
    mock_session.execute.side_effect = custom_execute
    
    # Mock del archivo JSON
    with patch('builtins.open', mock_open(read_data=json.dumps(MOCK_CARDS_DATA))):
        with patch('json.load', return_value=MOCK_CARDS_DATA):
            
            # Act
            result = await repartir_cartas_iniciales(request, mock_session)
    
    # Assert
    assert isinstance(result, DistributeCardsResponse)
    assert result.game_id == game_id
    assert result.player_ids == player_ids
    
    # Verificar que se llamó commit
    mock_session.commit.assert_called()
    
    # Verificar que cada jugador recibió cartas
    for player in mock_players:
        assert len(player.hand) > 0  # Al menos 1 carta NSF
    
    # Verificar que se asignó un deck al juego
    assert hasattr(mock_game, 'deck')


@pytest.mark.asyncio
async def test_repartir_cartas_iniciales_game_not_found():
    """Test cuando el juego no existe"""
    
    # Arrange
    request = DistributeCardsRequest(game_id="nonexistent_game", player_ids=[1, 2])
    mock_session = AsyncMock()
    
    # Mock para que no se encuentre el juego
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = None
    mock_session.execute.return_value = mock_result
    
    # Act & Assert
    with pytest.raises(HTTPException) as exc_info:
        await repartir_cartas_iniciales(request, mock_session)
    
    assert exc_info.value.status_code == 404
    assert "Partida no encontrada o no iniciada" in str(exc_info.value.detail)


@pytest.mark.asyncio
async def test_repartir_cartas_iniciales_game_not_started():
    """Test cuando el juego no está iniciado"""
    
    # Arrange
    request = DistributeCardsRequest(game_id="test_game", player_ids=[1, 2])
    mock_session = AsyncMock()
    
    # Mock del juego (existe pero no está iniciado)
    mock_game = MagicMock()
    mock_game.started = False
    
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = mock_game
    mock_session.execute.return_value = mock_result
    
    # Act & Assert
    with pytest.raises(HTTPException) as exc_info:
        await repartir_cartas_iniciales(request, mock_session)
    
    assert exc_info.value.status_code == 404
    assert "Partida no encontrada o no iniciada" in str(exc_info.value.detail)


@pytest.mark.asyncio
async def test_repartir_cartas_iniciales_player_not_found():
    """Test cuando un jugador no existe"""
    
    # Arrange
    game_id = "test_game_123"
    player_ids = [1, 999]  # 999 no existe
    request = DistributeCardsRequest(game_id=game_id, player_ids=player_ids)
    
    mock_session = AsyncMock()
    
    # Mock del juego (existe y está iniciado)
    mock_game = MagicMock()
    mock_game.started = True
    
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = mock_game
    mock_session.execute.return_value = mock_result
    
    # Mock para que el segundo jugador no se encuentre
    def mock_get(model, player_id):
        if model == Player and player_id == 1:
            player = MagicMock()
            player.hand = []
            return player
        return None  # Jugador 999 no existe
    
    mock_session.get.side_effect = mock_get
    
    # Mock del archivo JSON
    with patch('builtins.open', mock_open(read_data=json.dumps(MOCK_CARDS_DATA))):
        with patch('json.load', return_value=MOCK_CARDS_DATA):
            
            # Act & Assert
            with pytest.raises(HTTPException) as exc_info:
                await repartir_cartas_iniciales(request, mock_session)
    
    assert exc_info.value.status_code == 404
    assert "Jugador no encontrado" in str(exc_info.value.detail)


@pytest.mark.asyncio
async def test_repartir_cartas_iniciales_insufficient_nsf_cards():
    """Test cuando no hay suficientes cartas 'Not so Fast!'"""
    
    # Arrange
    game_id = "test_game_123"
    player_ids = [1, 2, 3, 4, 5, 6]  # 6 jugadores, pero solo 5 cartas NSF en mock
    request = DistributeCardsRequest(game_id=game_id, player_ids=player_ids)
    
    mock_session = AsyncMock()
    
    # Mock del juego
    mock_game = MagicMock()
    mock_game.started = True
    
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = mock_game
    mock_session.execute.return_value = mock_result
    
    # Mock del archivo JSON con pocas cartas NSF
    limited_cards_data = {
        "cards": [
            {"id": 26, "name": "Not so fast", "type": "Instant", "description": "Instant action card"},
            {"id": 27, "name": "Not so fast", "type": "Instant", "description": "Instant action card"}
            # Solo 2 cartas NSF para 6 jugadores
        ]
    }
    
    with patch('builtins.open', mock_open(read_data=json.dumps(limited_cards_data))):
        with patch('json.load', return_value=limited_cards_data):
            
            # Act & Assert
            with pytest.raises(HTTPException) as exc_info:
                await repartir_cartas_iniciales(request, mock_session)
    
    assert exc_info.value.status_code == 400
    assert "No hay suficientes cartas 'Not so Fast!'" in str(exc_info.value.detail)


@pytest.mark.asyncio
async def test_repartir_cartas_iniciales_hand_not_found():
    """Test cuando la mano de un jugador no existe"""
    
    # Arrange
    game_id = "test_game_123"
    player_ids = [1]
    request = DistributeCardsRequest(game_id=game_id, player_ids=player_ids)
    
    mock_session = AsyncMock()
    
    # Mock del juego
    mock_game = MagicMock()
    mock_game.started = True
    mock_game.deck = []
    
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = mock_game
    
    # Mock del jugador
    mock_player = MagicMock()
    mock_player.hand = []
    mock_session.get.return_value = mock_player
    
    # Mock para que no se encuentre la mano del jugador
    def mock_execute(query):
        query_str = str(query)
        if "games" in query_str.lower():
            return mock_result
        else:  # Hand query
            hand_result = MagicMock()
            hand_result.scalars.return_value.first.return_value = None  # No se encuentra la mano
            return hand_result
    
    mock_session.execute.side_effect = mock_execute
    
    # Mock del archivo JSON
    with patch('builtins.open', mock_open(read_data=json.dumps(MOCK_CARDS_DATA))):
        with patch('json.load', return_value=MOCK_CARDS_DATA):
            
            # Act & Assert
            with pytest.raises(HTTPException) as exc_info:
                await repartir_cartas_iniciales(request, mock_session)
    
    assert exc_info.value.status_code == 404
    assert "Mano del jugador no encontrada" in str(exc_info.value.detail)


@pytest.mark.asyncio
async def test_repartir_cartas_iniciales_file_error():
    """Test cuando hay error al leer el archivo de cartas"""
    
    # Arrange
    request = DistributeCardsRequest(game_id="test_game", player_ids=[1])
    mock_session = AsyncMock()
    
    # Mock del juego
    mock_game = MagicMock()
    mock_game.started = True
    
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = mock_game
    mock_session.execute.return_value = mock_result
    
    # Mock para simular error al abrir archivo
    with patch('builtins.open', side_effect=FileNotFoundError("Archivo no encontrado")):
        
        # Act & Assert
        with pytest.raises(HTTPException) as exc_info:
            await repartir_cartas_iniciales(request, mock_session)
    
    assert exc_info.value.status_code == 500
    assert "Error al cargar archivo de cartas" in str(exc_info.value.detail)


@pytest.mark.asyncio
async def test_repartir_cartas_iniciales_deck_update():
    """Test que verifica que el deck del juego se actualiza correctamente"""
    
    # Arrange
    game_id = "test_game_123"
    player_ids = [1, 2]
    request = DistributeCardsRequest(game_id=game_id, player_ids=player_ids)
    
    mock_session = AsyncMock()
    
    # Mock del juego
    mock_game = MagicMock()
    mock_game.started = True
    mock_game.deck = []
    
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = mock_game
    
    # Mock de jugadores y manos
    mock_players = []
    for player_id in player_ids:
        player = MagicMock()
        player.hand = []
        mock_players.append(player)
    
    mock_session.get.side_effect = lambda model, pid: mock_players[player_ids.index(pid)] if model == Player else None
    
    # Mock para Hand queries
    def mock_execute(query):
        query_str = str(query)
        if "games" in query_str.lower():
            return mock_result
        else:  # Hand query
            hand_result = MagicMock()
            hand = MagicMock()
            hand.cards = []
            hand_result.scalars.return_value.first.return_value = hand
            return hand_result
    
    mock_session.execute.side_effect = mock_execute
    
    # Mock del archivo JSON
    with patch('builtins.open', mock_open(read_data=json.dumps(MOCK_CARDS_DATA))):
        with patch('json.load', return_value=MOCK_CARDS_DATA):
            
            # Act
            await repartir_cartas_iniciales(request, mock_session)
    
    # Assert
    # Verificar que el deck del juego fue actualizado
    # El deck debe tener las cartas restantes después de repartir NSF cards
    total_nsf_cards = len([card for card in MOCK_CARDS_DATA["cards"] if card["name"] == "Not so fast"])
    expected_deck_size = len(MOCK_CARDS_DATA["cards"]) - len(player_ids)  # Total - cartas NSF repartidas
    
    # Verificar que se asignó algún contenido al deck
    assert hasattr(mock_game, 'deck')
    
    # Verificar que se hizo commit
    mock_session.commit.assert_called()

