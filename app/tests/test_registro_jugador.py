
from unittest.mock import AsyncMock, MagicMock
from app.services.player_service import register_player
from app.schemas.schemas import PlayerCreate
import pytest

class MockScalar:
    def __init__(self, value):
        self._value = value
    def first(self):
        return self._value

@pytest.mark.asyncio
async def test_register_player_service_unique_name():
    mock_session = MagicMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value = MockScalar(None)
    mock_session.execute = AsyncMock(return_value=mock_result)
    mock_session.add = MagicMock()
    mock_session.commit = AsyncMock()
    mock_session.refresh = AsyncMock()

    player_data = PlayerCreate(name="Guile", birthdate="1985-06-01", avatar="https://example.com/guile.png")
    # Patch: assign id to the new_player instance inside the service
    import app.services.player_service
    orig_Player = app.services.player_service.Player
    class PatchedPlayer(orig_Player):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.id = 1
    app.services.player_service.Player = PatchedPlayer
    result = await register_player(player_data, mock_session)
    app.services.player_service.Player = orig_Player
    assert result.name == "Guile"
    assert result.avatar == "https://example.com/guile.png"

@pytest.mark.asyncio
async def test_register_player_service_duplicate_name():
    mock_session = MagicMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value = MockScalar(object())
    mock_session.execute = AsyncMock(return_value=mock_result)

    player_data = PlayerCreate(name="Guile", birthdate="1985-06-01", avatar="https://example.com/guile.png")
    with pytest.raises(Exception) as exc:
        await register_player(player_data, mock_session)
    assert "Name already registered" in str(exc.value)


import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.db.database import engine, Base

def setup_module(module):
    import asyncio
    async def migrate():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    asyncio.run(migrate())


def test_register_player():
    client = TestClient(app)
    response = client.post("/game/players/login", json={
        "name": "Chun-Li",
        "birthdate": "1992-05-01",
        "avatar": "https://example.com/chunli.png"
    })
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Chun-Li"
    assert "id" in data

def test_register_duplicate_name():
    client = TestClient(app)
    # First registration
    response1 = client.post("/game/players/login", json={
        "name": "Ryu",
        "birthdate": "1990-01-01",
        "avatar": "https://example.com/ryu.png"
    })
    assert response1.status_code == 201
    # Second registration with same name
    response2 = client.post("/game/players/login", json={
        "name": "Ryu",
        "birthdate": "1991-02-02",
        "avatar": "https://example.com/ryu2.png"
    })
    assert response2.status_code == 400
    assert response2.json()["detail"] == "Name already registered"
