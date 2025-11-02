import os
import pytest
from unittest.mock import AsyncMock

from app.tests.mocks.play_set_factories import make_player, make_hand, make_game
from app.tests.mocks.sqlalchemy_mocks import make_mock_select


@pytest.fixture
def mock_session():
    session = AsyncMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    return session


@pytest.fixture
def game_and_hand(mock_session):
    # Default test data; individual tests can mutate the returned objects if needed
    player = make_player(1, "Player1", "game-123")
    hand = make_hand(1, "game-123", cards=["Mr Satterthwaite", "Harley Quin Wildcard", "Card1", "Card2", "Card3", "Card4"]) 
    game = make_game("game-123", players=[player], deck=["Card5", "Card6", "Card7", "Card8"], played_sets=[])

    mock_session.execute.side_effect = make_mock_select(game=game, hand=hand)
    mock_session.get = AsyncMock(return_value=player)

    return {
        "session": mock_session,
        "game": game,
        "hand": hand,
        "player": player,
    }


def pytest_runtest_setup(item):
    # Skip integration tests by default unless RUN_INTEGRATION=1 is set in the environment.
    if "integration" in item.keywords and os.getenv("RUN_INTEGRATION") != "1":
        pytest.skip("Integration tests are skipped by default. Set RUN_INTEGRATION=1 to run them.")
