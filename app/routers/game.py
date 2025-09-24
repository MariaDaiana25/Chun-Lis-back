# pylint: disable=missing-function-docstring

from fastapi import APIRouter, status, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession
from app.schemas.schemas import JoinGameRequest, GameStateResponse
from app.db.database import get_session
from app.services.game_service import join_game_logic, list_games_logic
from app.utils.websockets_manager import manager



from app.models.game import Game

import uuid

#SOLO DEFINE RUTAS

router = APIRouter()

@router.post("/join-game", response_model=GameStateResponse, status_code=status.HTTP_200_OK)
async def join_game(request: JoinGameRequest, session: AsyncSession = Depends(get_session)):
    return await join_game_logic(request, session)


@router.websocket("/ws/{game_id}")
async def websocket_endpoint(websocket: WebSocket, game_id: str):
    await manager.connect(game_id, websocket)
    try:
        while True:
            await websocket.receive_text() #mantiene la conexión abierta
    except WebSocketDisconnect:
        manager.disconnect(game_id, websocket)


# Creado para probar crear partida

@router.post("/create-game", status_code=status.HTTP_201_CREATED)
async def create_game(max_players: int, session: AsyncSession = Depends(get_session)):
    new_game = Game(id=str(uuid.uuid4()), started=False, max_players=max_players)
    session.add(new_game)
    await session.commit()
    return {"message": "Partida creada", "game_id": new_game.id}

@router.get("/list-games", response_model=list[GameStateResponse], status_code=status.HTTP_200_OK)
async def list_games(session: AsyncSession = Depends(get_session)):
    return await list_games_logic(session)

# Crear partida

@router.post("/create-game", status_code=status.HTTP_201_CREATED)
async def create_game(max_players: int, session: AsyncSession = Depends(get_session)):
    return await create_game_logic(max_players, session)