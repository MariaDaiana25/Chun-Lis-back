# pylint: disable=missing-function-docstring

from fastapi import APIRouter, status, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession
from app.schemas.schemas import JoinGameRequest, GameStateResponse, StartGameRequest, StartGameResponse
from app.db.database import get_session
from app.services.game_service import join_game_logic, list_games_logic, create_game_logic, start_game_logic
# from app.services.player_service import register_player as register_player_service
from app.utils.websockets_manager import manager
# from app.schemas.schemas import CardResponse
# from app.services.hand_service import obtener_mano_con_validaciones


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

@router.get("/games", response_model=list[GameStateResponse], status_code=status.HTTP_200_OK)
async def list_games(session: AsyncSession = Depends(get_session)):
    return await list_games_logic(session)

        
@router.post("/start-game/{game_id}", response_model=GameStateResponse, status_code=status.HTTP_200_OK)
async def start_game(game_id:str, request: StartGameRequest, session: AsyncSession = Depends(get_session)):
    return await start_game_logic(game_id, request, session)



# Creado para probar crear partida

@router.post("/create-game", status_code=status.HTTP_201_CREATED)
async def create_game(max_players: int, private: bool, session: AsyncSession = Depends(get_session)):
    return await create_game_logic(max_players, private, session)