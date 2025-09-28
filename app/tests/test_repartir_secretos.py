# pylint: disable=missing-function-docstring, wrong-import-position, unused-import

"""
Tests para la funcionalidad de repartir secretos en el juego.
"""

import sys
import os
import json
from unittest.mock import mock_open

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi import HTTPException

from app.schemas.schemas import SecretsDistributeRequest, SecretsDistributeResponse
from app.services.game_service import repartir_secretos
from app.models.player_model import Player
from app.models.game_model import Game

class MockPlayer:
    def __init__(self, id, name, game_id):
        self.id = id
        self.name = name
        self.game_id = game_id
        self.secrets = []

class MockGame:
    def __init__(self, id, started, max_players, player_ids=None):
        self.id = id
        self.started = started
        self.max_players = max_players
        self.players = [MockPlayer(pid, f"Player{pid}", id) for pid in (player_ids or [])]


@pytest.mark.asyncio
async def test_repartir_secretos_3_jugadores_success():
    """Test de distribución exitosa de secretos con 3 jugadores"""
    
    # Crear jugadores mock
    player1 = MockPlayer(1, "Ana", "game1")
    player2 = MockPlayer(2, "Bruno", "game1")  
    player3 = MockPlayer(3, "Carlos", "game1")
    
    # Crear partida mock iniciada
    game = MockGame(id="game1", started=True, max_players=3)
    game.players = [player1, player2, player3]
    
    # Request de distribución de secretos
    request = SecretsDistributeRequest(
        game_id="game1",
        player_ids=[1, 2, 3]
    )
    
    # Mock de secretos desde archivo JSON
    mock_secrets_data = {
        "secrets": [
            {"id": 1, "name": "Varios", "description": None},
            {"id": 2, "name": "Varios", "description": None},
            {"id": 3, "name": "Varios", "description": None},
            {"id": 4, "name": "Varios", "description": None},
            {"id": 5, "name": "Varios", "description": None},
            {"id": 6, "name": "Varios", "description": None},
            {"id": 7, "name": "Varios", "description": None},
            {"id": 8, "name": "Varios", "description": None},
            {"id": 9, "name": "Varios", "description": None},
            {"id": 10, "name": "Your'e the Murderer!", "description": "Eres el asesino"},
            {"id": 11, "name": "Your'e the Accomplice!", "description": "Eres el cómplice"}
        ]
    }
    
    # Configurar mocks
    mock_session = AsyncMock()
    
    # Mock para session.get que devuelve los jugadores
    async def mock_get(model, player_id):
        if model == Player:
            return game.players[player_id - 1]  # player_id - 1 para indexar correctamente
        return None
    
    mock_session.get = mock_get
    mock_session.commit = AsyncMock()
    
    # Mock del WebSocket manager y SQLAlchemy imports
    with patch('app.services.game_service.manager') as mock_manager, \
         patch('app.services.game_service.select') as mock_select, \
         patch('app.services.game_service.selectinload') as mock_selectinload:
        
        mock_manager.broadcast = AsyncMock()
        
        # Mock del selectinload para evitar problemas de relaciones SQLAlchemy
        mock_selectinload.return_value = MagicMock()
        
        # Mock del select query
        mock_query = MagicMock()
        mock_select.return_value.options.return_value.where.return_value = mock_query
        
        # Mock del resultado de session.execute
        mock_result = MagicMock()
        mock_result.scalars.return_value.first.return_value = game
        mock_session.execute.return_value = mock_result
        
        # Mock del archivo de secretos
        with patch('builtins.open', mock_open(read_data=json.dumps(mock_secrets_data))):
            with patch('app.services.game_service.random.choice') as mock_choice:
                # Forzar que el jugador 1 sea el asesino (con 3 jugadores no hay cómplice)
                mock_choice.return_value = 1
                
                # Ejecutar la función
                result = await repartir_secretos(request, mock_session)
    
    # Verificaciones
    assert result.game_id == "game1"
    assert result.murderer_id == 1
    assert result.accomplice_id is None  # Con 3 jugadores no hay cómplice
    assert len(result.players_secrets) == 3
    
    # Verificar que el asesino tiene 3 secretos (1 especial + 2 varios)
    murderer_secrets = result.players_secrets[1]
    assert len(murderer_secrets) == 3
    assert any(secret["name"] == "Your'e the Murderer!" for secret in murderer_secrets)
    varios_count_murderer = sum(1 for secret in murderer_secrets if secret["name"] == "Varios")
    assert varios_count_murderer == 2
    
    # Verificar que los otros jugadores tienen 3 secretos "Varios" cada uno
    for player_id in [2, 3]:
        player_secrets = result.players_secrets[player_id]
        assert len(player_secrets) == 3
        assert all(secret["name"] == "Varios" for secret in player_secrets)
    
    # Verificar que se guardaron los secretos en los objetos jugador
    assert len(player1.secrets) == 3
    assert len(player2.secrets) == 3  
    assert len(player3.secrets) == 3
    
    # Verificar que se hizo commit
    mock_session.commit.assert_called_once()
    
    # Verificar que se envió broadcast
    mock_manager.broadcast.assert_called_once_with(
        "game1",
        {
            "event": "secrets_distributed",
            "murderer_id": 1,
            "accomplice_id": None,
            "secrets": {1: player1.secrets, 2: player2.secrets, 3: player3.secrets}
        }
    )


@pytest.mark.asyncio
async def test_repartir_secretos_5_jugadores_success():
    """Test de distribución exitosa de secretos con 5 jugadores"""

    # Crear jugadores mock
    player1 = MockPlayer(1, "Ana", "game1")
    player2 = MockPlayer(2, "Bruno", "game1")  
    player3 = MockPlayer(3, "Carlos", "game1")
    player4 = MockPlayer(4, "Jose", "game1")
    player5 = MockPlayer(5, "Maria", "game1")
    
    # Crear partida mock iniciada
    game = MockGame(id="game1", started=True, max_players=5)
    game.players = [player1, player2, player3, player4, player5]

    # Request de distribución de secretos
    request = SecretsDistributeRequest(
        game_id="game1",
        player_ids=[1, 2, 3, 4, 5]
    )
    
    # Mock de secretos desde archivo JSON  
    mock_secrets_data = {
        "secrets": [
            {"id": 1, "name": "Varios", "description": None},
            {"id": 2, "name": "Varios", "description": None},
            {"id": 3, "name": "Varios", "description": None},
            {"id": 4, "name": "Varios", "description": None},
            {"id": 5, "name": "Varios", "description": None},
            {"id": 6, "name": "Varios", "description": None},
            {"id": 7, "name": "Varios", "description": None},
            {"id": 8, "name": "Varios", "description": None},
            {"id": 9, "name": "Varios", "description": None},
            {"id": 10, "name": "Varios", "description": None},
            {"id": 11, "name": "Varios", "description": None},
            {"id": 12, "name": "Varios", "description": None},
            {"id": 13, "name": "Varios", "description": None},
            {"id": 14, "name": "Varios", "description": None},
            {"id": 15, "name": "Varios", "description": None},
            {"id": 16, "name": "Your'e the Murderer!", "description": "Eres el asesino"},
            {"id": 17, "name": "Your'e the Accomplice!", "description": "Eres el cómplice"}
        ]
    }
    
    # Configurar mocks
    mock_session = AsyncMock()

    # Mock para session.get que devuelve los jugadores
    async def mock_get(model, player_id):
        if model == Player:
            return game.players[player_id - 1]  # player_id - 1 para indexar correctamente
        return None

    mock_session.get = mock_get
    mock_session.commit = AsyncMock()

    # Mock del WebSocket manager y SQLAlchemy imports
    with patch('app.services.game_service.manager') as mock_manager, \
         patch('app.services.game_service.select') as mock_select, \
         patch('app.services.game_service.selectinload') as mock_selectinload:
        
        mock_manager.broadcast = AsyncMock()
        
        # Mock del selectinload para evitar problemas de relaciones SQLAlchemy
        mock_selectinload.return_value = MagicMock()
        
        # Mock del select query
        mock_query = MagicMock()
        mock_select.return_value.options.return_value.where.return_value = mock_query
        
        # Mock del resultado de session.execute
        mock_result = MagicMock()
        mock_result.scalars.return_value.first.return_value = game
        mock_session.execute.return_value = mock_result
        
        # Mock del archivo de secretos
        with patch('builtins.open', mock_open(read_data=json.dumps(mock_secrets_data))):
            with patch('app.services.game_service.random.choice') as mock_choice:
                mock_choice.side_effect = [1, 2]
                
                # Ejecutar la función
                result = await repartir_secretos(request, mock_session)
    
    # Verificaciones
    assert result.game_id == "game1"
    assert result.murderer_id == 1
    assert result.accomplice_id == 2  # Con 5 jugadores debe haber cómplice
    assert len(result.players_secrets) == 5
    
    # Verificar que el asesino tiene 3 secretos (1 especial + 2 varios)
    murderer_secrets = result.players_secrets[1]
    assert len(murderer_secrets) == 3
    assert any(secret["name"] == "Your'e the Murderer!" for secret in murderer_secrets)
    varios_count_murderer = sum(1 for secret in murderer_secrets if secret["name"] == "Varios")
    assert varios_count_murderer == 2
    
    # Verificar que el cómplice tiene 3 secretos (1 especial + 2 varios)
    accomplice_secrets = result.players_secrets[2]
    assert len(accomplice_secrets) == 3
    assert any(secret["name"] == "Your'e the Accomplice!" for secret in accomplice_secrets)
    varios_count_accomplice = sum(1 for secret in accomplice_secrets if secret["name"] == "Varios")
    assert varios_count_accomplice == 2
    
    # Verificar que los otros jugadores normales tienen 3 secretos "Varios" cada uno
    for player_id in [3, 4, 5]:
        player_secrets = result.players_secrets[player_id]
        assert len(player_secrets) == 3
        assert all(secret["name"] == "Varios" for secret in player_secrets)
    
    # Verificar que se guardaron los secretos en los objetos jugador
    assert len(player1.secrets) == 3  # Asesino
    assert len(player2.secrets) == 3  # Cómplice
    assert len(player3.secrets) == 3  # Normal
    assert len(player4.secrets) == 3  # Normal
    assert len(player5.secrets) == 3  # Normal
    
    # Verificar que se hizo commit
    mock_session.commit.assert_called_once()
    
    # Verificar que se envió broadcast
    mock_manager.broadcast.assert_called_once_with(
        "game1",
        {
            "event": "secrets_distributed",
            "murderer_id": 1,
            "accomplice_id": 2,
            "secrets": {
                1: player1.secrets, 
                2: player2.secrets, 
                3: player3.secrets,
                4: player4.secrets,
                5: player5.secrets
            }
        }
    )


