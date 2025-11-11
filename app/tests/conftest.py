"""
Fixtures globales para todos los tests.

Siguiendo Writing Pretty Code:
- Fixtures en conftest.py
- Factories en mocks/
- Patrón Arrange-Act-Assert
"""
import os
import pytest
from unittest.mock import AsyncMock, MagicMock

from app.tests.mocks.factories import make_player, make_hand, make_game
from app.tests.mocks.helpers import setup_session_mocks


# ===== FIXTURES BÁSICAS =====

@pytest.fixture
def session():
    """
    Fixture que crea una Session de SQLAlchemy mockeada.
    
    Returns:
        Mock de session con métodos básicos configurados
    """
    session = MagicMock()
    session.commit = MagicMock()
    session.refresh = MagicMock()
    session.query = MagicMock()
    return session


@pytest.fixture
def mock_session():
    """
    Fixture que crea una AsyncSession mockeada (para tests async).
    
    Returns:
        Mock de async session con métodos async configurados
    """
    session = AsyncMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    return session


# ===== FACTORIES COMO FIXTURES =====

@pytest.fixture
def player_factory():
    """
    Fixture que retorna la factory make_player.
    
    Uso:
        def test_algo(player_factory):
            player = player_factory(1, "Alice", "game-123")
    """
    return make_player


@pytest.fixture
def game_factory():
    """
    Fixture que retorna la factory make_game.
    
    Uso:
        def test_algo(game_factory):
            game = game_factory("game-123", players=[...])
    """
    return make_game


@pytest.fixture
def hand_factory():
    """
    Fixture que retorna la factory make_hand.
    
    Uso:
        def test_algo(hand_factory):
            hand = hand_factory(1, "game-123", ["Card1", "Card2"])
    """
    return make_hand


@pytest.fixture
def patch_broadcast(monkeypatch):
    """
    Fixture que mockea WebSockets (manager.broadcast).
    
    Uso:
        def test_algo(patch_broadcast):
            # manager.broadcast está mockeado automáticamente
    
    Returns:
        AsyncMock del broadcast
    """
    mock_b = AsyncMock()
    monkeypatch.setattr("app.utils.websockets_manager.manager.broadcast", mock_b)
    return mock_b


# ===== FIXTURE LEGACY (para compatibilidad con tests viejos) =====

@pytest.fixture
def game_and_hand(mock_session):
    """
    Fixture legacy que crea un escenario completo pre-configurado.
    
    NOTA: Esta fixture se mantiene para compatibilidad con tests existentes.
    Para nuevos tests, usa las factories individuales (player_factory, etc.)
    
    Returns:
        dict con keys: session, game, hand, player
    """
    from app.tests.mocks.sqlalchemy_mocks import make_mock_select
    
    player = make_player(1, "Player1", "game-123")
    hand = make_hand(
        1,
        "game-123",
        ["Mr Satterthwaite", "Harley Quin Wildcard", "Card1", "Card2", "Card3", "Card4"]
    )
    game = make_game(
        "game-123",
        players=[player],
        deck=["Card5", "Card6", "Card7", "Card8"],
        played_sets=[]
    )

    mock_session.execute.side_effect = make_mock_select(game=game, hand=hand)
    mock_session.get = AsyncMock(return_value=player)

    return {
        "session": mock_session,
        "game": game,
        "hand": hand,
        "player": player,
    }


# ===== CONFIGURACIÓN GLOBAL =====

def pytest_runtest_setup(item):
    """Skip integration tests por defecto."""
    if "integration" in item.keywords and os.getenv("RUN_INTEGRATION") != "1":
        pytest.skip("Integration tests are skipped by default. Set RUN_INTEGRATION=1 to run them.")

