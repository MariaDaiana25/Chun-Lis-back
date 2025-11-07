"""
Fixtures para tests de play/.

Siguiendo Writing Pretty Code y el patrón de events/:
- Fixtures compartidas para todos los tests de play
- Reutiliza factories globales de app/tests/mocks/
- Escenarios pre-configurados comunes
"""
import pytest
from unittest.mock import AsyncMock, MagicMock

from app.tests.mocks.factories import make_player, make_hand, make_game


def setup_session_mocks(mock_session, game, player, hand, extra_players=None):
    """
    Helper para configurar mocks de session correctamente PARA PLAY.
    
    Play orchestrator hace:
    1. session.execute(select(Game)...) → game
    2. session.get(Player, ...) → player
    3. session.execute(select(Hand)...) → hand
    
    Args:
        mock_session: AsyncSession mockeada
        game: Mock del juego
        player: Mock del jugador principal
        hand: Mock de la mano
        extra_players: Lista de jugadores adicionales (para tests con target_player)
    """
    # Primer execute: Game
    mock_game_result = MagicMock()
    mock_game_result.scalars.return_value.first.return_value = game
    
    # Segundo execute: Hand
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand
    
    # Configurar execute para devolver game primero, luego hand
    mock_session.execute = AsyncMock(side_effect=[mock_game_result, mock_hand_result])
    
    # session.get se llama para Player (y opcionalmente extra players)
    get_side_effects = [player]
    if extra_players:
        get_side_effects.extend(extra_players)
    mock_session.get = AsyncMock(side_effect=get_side_effects)


@pytest.fixture
def basic_setup(mock_session):
    """
    Fixture que prepara un escenario básico para jugar sets con:
    - 2 jugadores
    - 1 mano con cartas variadas
    - 1 juego iniciado con secretos configurados
    """
    player1 = make_player(1, "Alice", "game-123")
    player2 = make_player(2, "Bob", "game-123")
    hand = make_hand(1, "game-123", ["Miss Marple", "Miss Marple", "Miss Marple", "Card1", "Card2"])
    game = make_game("game-123", started=True, players=[player1, player2])
    
    # Configurar turno actual
    game.turn_player_id = player1.id
    game.current_turn_index = 0
    
    # Configurar secretos (3 por jugador como en el juego)
    game.secretos_por_jugador = {
        "1": [
            {"type": "Secret1", "value": 5},
            {"type": "Secret2", "value": 3},
            {"type": "Secret3", "value": 2}
        ],
        "2": [
            {"type": "Secret4", "value": 7},
            {"type": "Secret5", "value": 4},
            {"type": "Secret6", "value": 1}
        ]
    }
    game.revealed_secrets = {"1": [], "2": []}
    
    # Configurar mocks usando helper
    setup_session_mocks(mock_session, game, player1, hand, extra_players=[player2])
    
    return {
        "player1": player1,
        "player2": player2,
        "hand": hand,
        "game": game,
        "session": mock_session
    }


@pytest.fixture
def detective_setup(mock_session):
    """
    Fixture específica para tests de efectos de detective con:
    - 2 jugadores
    - Secretos configurados para ambos jugadores
    - Sets jugados en la mesa
    """
    player1 = make_player(1, "Alice", "game-123")
    player2 = make_player(2, "Bob", "game-123")
    hand = make_hand(1, "game-123", ["Hercule Poirot", "Miss Marple", "Card1"])
    game = make_game("game-123", started=True, players=[player1, player2])
    
    # Configurar secretos revelados y ocultos
    game.secretos_por_jugador = {
        "1": [
            {"type": "Secret1", "value": 5},
            {"type": "Secret2", "value": 3}
        ],
        "2": [
            {"type": "Secret3", "value": 7},
            {"type": "Secret4", "value": 2}
        ]
    }
    game.revealed_secrets = {
        "1": [0],  # Secret1 revelado
        "2": []
    }
    
    # Sets jugados en la mesa (para efectos que agregan a sets existentes)
    game.played_sets = [
        {
            "type": "Hercule Poirot",
            "player_id": player1.id,
            "cards": ["Hercule Poirot", "Hercule Poirot", "Hercule Poirot"],
            "is_on_table": True
        }
    ]
    
    setup_session_mocks(mock_session, game, player1, hand, extra_players=[player2])
    
    return {
        "player1": player1,
        "player2": player2,
        "hand": hand,
        "game": game,
        "session": mock_session
    }
