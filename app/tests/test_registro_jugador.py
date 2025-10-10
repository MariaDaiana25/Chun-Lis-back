import pytest
from unittest.mock import AsyncMock, MagicMock
from fastapi.testclient import TestClient

from app.services.player_service import register_player
from app.schemas.schemas import PlayerCreate
from app.services.exceptions import GameError

from app.main import app
from app.db.database import engine, Base

class MockScalar:
    def __init__(self, data):
        self.data = data

    def first(self):
        return self.data

@pytest.mark.asyncio
async def test_register_player_service_unique_name():
    mock_session = MagicMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value = MockScalar(None)
    mock_session.execute = AsyncMock(return_value=mock_result)
    mock_session.add = MagicMock()
    mock_session.commit = AsyncMock()
    mock_session.refresh = AsyncMock()

    # Mock the refreshed player
    def refresh_effect(player):
        player.id = 1
    mock_session.refresh.side_effect = refresh_effect

    player_data = PlayerCreate(name="Guile", birthdate="1985-06-01", avatar="https://example.com/guile.png")
    result = await register_player(player_data, mock_session)
    
    assert result.name == "Guile"
    assert str(result.birthdate) == "1985-06-01"
    assert result.avatar == "https://example.com/guile.png"

@pytest.mark.asyncio
async def test_register_player_service_duplicate_name():
    mock_session = MagicMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value = MockScalar(object())
    mock_session.execute = AsyncMock(return_value=mock_result)

    player_data = PlayerCreate(name="Guile", birthdate="1985-06-01", avatar="https://example.com/guile.png")
    with pytest.raises(GameError) as exc:
        await register_player(player_data, mock_session)
    assert "Nombre ya registrado" in str(exc.value)


def setup_module(module):
    import asyncio
    async def migrate():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    asyncio.run(migrate())


def test_register_player():
    import time
    unique_name = f"Chun-Li-{int(time.time())}"
    client = TestClient(app)
    response = client.post("/player/register", json={
        "name": unique_name,
        "birthdate": "1992-05-01",
        "avatar": "https://example.com/chunli.png"
    })
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == unique_name
    assert "id" in data

def test_register_duplicate_name():
    import time
    unique_name = f"Ryu-{int(time.time())}"
    client = TestClient(app)
    # First registration
    response1 = client.post("/player/register", json={
        "name": unique_name,
        "birthdate": "1990-01-01",
        "avatar": "https://example.com/ryu.png"
    })
    assert response1.status_code == 201
    # Second registration with same name
    response2 = client.post("/player/register", json={
        "name": unique_name,
        "birthdate": "1991-02-02",
        "avatar": "https://example.com/ryu2.png"
    })
    assert response2.status_code == 400
    assert response2.json()["detail"] == "Nombre ya registrado"