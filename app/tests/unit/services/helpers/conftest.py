import pytest
from unittest.mock import AsyncMock


@pytest.fixture
def patch_broadcast(monkeypatch):
    """Fixture que parchea `manager.broadcast` como AsyncMock para tests de helpers."""
    mock_b = AsyncMock()
    monkeypatch.setattr("app.utils.websockets_manager.manager.broadcast", mock_b)
    return mock_b
