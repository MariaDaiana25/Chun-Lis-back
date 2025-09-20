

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
        "nombre": "Chun-Li",
        "fecha_nacimiento": "1992-05-01",
        "avatar": "https://example.com/chunli.png"
    })
    assert response.status_code == 201
    data = response.json()
    assert data["nombre"] == "Chun-Li"
    assert "id" in data
