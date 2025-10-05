# pylint: disable=missing-function-docstring

from fastapi import APIRouter, status, Depends, WebSocket, WebSocketDisconnect, Query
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
    TurnInfoResponse,
    PassActionRequest,
    PassActionResponse
    )

from app.schemas.deck_schema import DeckResponse

from app.services.game_service import (
    join_game_logic,
    list_games_logic,
    start_game_logic,
    create_game_logic,
    end_turn_logic,
    cantidad_mazo_regular_y_descarte,
    get_turn_info_logic,
    finish_game_logic,
    pass_action_logic
    )
from app.utils.websockets_manager import manager
from app.db.database import get_session
from app.models.game_model import Game
from sqlalchemy.future import select
import uuid
import logging

#SOLO DEFINE RUTAS

router = APIRouter()


# 1. Crear partida
@router.post("/create-game", response_model=GameCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_game(request: GameCreateRequest, session: AsyncSession = Depends(get_session)):
    return await create_game_logic(request, session)

# 2. Unirse a partida
@router.post("/join-game", response_model=GameStateResponse, status_code=status.HTTP_200_OK)
async def join_game(request: JoinGameRequest, session: AsyncSession = Depends(get_session)):
    return await join_game_logic(request, session)

# 3. Iniciar partida
@router.post("/start-game/{game_id}", response_model=GameStateResponse, status_code=status.HTTP_200_OK)
async def start_game(game_id:str, request: StartGameRequest, session: AsyncSession = Depends(get_session)):
    return await start_game_logic(game_id, request, session)

# 4. Listar partidas
@router.get("/list-games", response_model=list[GameStateResponse], status_code=status.HTTP_200_OK)
async def list_games(session: AsyncSession = Depends(get_session)):
    return await list_games_logic(session)

# 5. Terminar turno
@router.post("/end-turn", response_model=EndTurnResponse, status_code=status.HTTP_200_OK)
async def end_turn(request: EndTurnRequest, session: AsyncSession = Depends(get_session)) -> EndTurnResponse:
    return await end_turn_logic(request, session)

# 6. Ver mazo y descarte
@router.get("/{game_id}/decks", response_model=DeckResponse, status_code=status.HTTP_200_OK)
async def get_deck_amounts(game_id: str, session: AsyncSession = Depends(get_session)):
    """
    Devuelve la cantidad de cartas en el mazo regular y el descarte para el juego dado.
    """
    return await cantidad_mazo_regular_y_descarte(game_id, session)

# 7. Obtener información del turno
@router.get("/{game_id}/turns", response_model=TurnInfoResponse, status_code=status.HTTP_200_OK)
async def get_turn_info(game_id:str, session: AsyncSession = Depends(get_session)):
    return await get_turn_info_logic(game_id, session)

# 8. No ejecutar acción
@router.post("/pass-action", response_model=PassActionResponse, status_code=status.HTTP_200_OK)
async def pass_action(request: PassActionRequest, session: AsyncSession = Depends(get_session)):
    return await pass_action_logic(request, session)

# 9. Consultar secretos repartidos
@router.get("/{game_id}/secretos", status_code=status.HTTP_200_OK)
async def get_secretos(game_id: str, session: AsyncSession = Depends(get_session)):
    result = await session.execute(select(Game).where(Game.id == game_id))
    game = result.scalars().first()
    if not game:
        return {"error": "Partida no encontrada"}
    return {"secretos_por_jugador": game.secretos_por_jugador}

@router.post("/{game_id}/finish-game", status_code=status.HTTP_200_OK)
async def finish_game(game_id: str, session: AsyncSession = Depends(get_session)):
    return await finish_game_logic(game_id, session)

# 10. Websocket
@router.websocket("/ws/{game_id}")
async def websocket_endpoint(websocket: WebSocket, game_id: str, name: str = Query(...)):

    logging.info(f"WebSocket intento de conexión: game_id={game_id}, name='{name}'")

    if not name or not name.strip() or name == "Anon":
        logging.error(f"Conexión rechazada: nombre inválido ('{name}')")
        await websocket.close(code=403)
        return

    try:
        logging.info(f"Aceptando conexión WebSocket para {name} en partida {game_id}")
        await manager.connect(game_id, websocket, player_name=name)
        logging.info(f"WebSocket conectado exitosamente")

        while True:
            try:
                data = await websocket.receive_text()
                logging.debug(f"Mensaje recibido del WebSocket: {data}")
                # Aquí puedes procesar mensajes del cliente si es necesario
            except WebSocketDisconnect:
                logging.info(f"Cliente desconectó WebSocket para {name}")
                break
            except Exception as e:
                logging.error(f"Error procesando mensaje WebSocket: {e}")
                break

    except WebSocketDisconnect:
        logging.info(f"WebSocket desconectado para {name}")
    except Exception as e:
        logging.error(f"Error en WebSocket: {e}")
    finally:
        manager.disconnect(game_id, websocket)
        logging.info(f"Limpieza de WebSocket completada para {name}")
