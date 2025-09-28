# pylint: disable=missing-function-docstring

from fastapi import APIRouter, status, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession
from app.schemas.schemas import (
    JoinGameRequest,
    GameStateResponse,
    StartGameRequest,
    StartGameResponse,
    EndTurnResponse,
    EndTurnRequest,
    GameCreateRequest,
    GameCreateResponse,
    SecretsDistributeRequest,
    SecretsDistributeResponse
    )
from app.schemas.deck_schema import DeckResponse
from app.db.database import get_session
from app.services.game_service import (
    join_game_logic,
    list_games_logic,
    start_game_logic,
    create_game_logic,
    end_turn_logic,
    cantidad_mazo_regular_y_descarte,
    repartir_secretos
    )
from app.utils.websockets_manager import manager

from app.models.game_model import Game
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

@router.post("/start-game/{game_id}", response_model=GameStateResponse, status_code=status.HTTP_200_OK)
async def start_game(game_id:str, request: StartGameRequest, session: AsyncSession = Depends(get_session)):
    return await start_game_logic(game_id, request, session)

@router.post("/create-game", response_model=GameCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_game(request: GameCreateRequest, session: AsyncSession = Depends(get_session)):
    return await create_game_logic(request, session)


@router.get("/list-games", response_model=list[GameStateResponse], status_code=status.HTTP_200_OK)
async def list_games(session: AsyncSession = Depends(get_session)):
    return await list_games_logic(session)

# TERMINAR TURNO
@router.post("/end-turn", response_model=EndTurnResponse, status_code=status.HTTP_200_OK)
async def end_turn(request: EndTurnRequest, session: AsyncSession = Depends(get_session)) -> EndTurnResponse:
    return await end_turn_logic(request, session)
  

@router.get("/{game_id}/decks", response_model=DeckResponse, status_code=status.HTTP_200_OK)
async def get_deck_amounts(game_id: str, session: AsyncSession = Depends(get_session)):
    """
    Devuelve la cantidad de cartas en el mazo regular y el descarte para el juego dado.
    """
    return await cantidad_mazo_regular_y_descarte(game_id, session)

@router.post("/repartir-secretos", response_model=SecretsDistributeResponse, status_code=status.HTTP_200_OK)
async def repartir_secretos_endpoint(request: SecretsDistributeRequest, session: AsyncSession = Depends(get_session)) -> SecretsDistributeResponse:
    return await repartir_secretos(request, session)