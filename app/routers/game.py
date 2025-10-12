# pylint: disable=missing-function-docstring

from fastapi import APIRouter, status, Depends, WebSocket, WebSocketDisconnect, Query, HTTPException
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
    PassActionResponse,
    PlaySetRequest,
    StealSetRequest,
    StealSetResponse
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
    pass_action_logic,
    steal_set_logic
    )
from app.services.game_service import play_set_logic
from app.services.exceptions import GameError
from fastapi.responses import JSONResponse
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
    try:
        return await create_game_logic(request, session)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e))

# 2. Unirse a partida
@router.post("/join-game", response_model=GameStateResponse)
async def join_game(request: JoinGameRequest, session: AsyncSession = Depends(get_session)):
    try:
        return await join_game_logic(request, session)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e))

# 3. Iniciar partida
@router.post("/start-game/{game_id}", response_model=GameStateResponse, status_code=status.HTTP_200_OK)
async def start_game(game_id:str, request: StartGameRequest, session: AsyncSession = Depends(get_session)):
    try:
        return await start_game_logic(game_id, request, session)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e))

# 4. Listar partidas
@router.get("/list-games", response_model=list[GameStateResponse], status_code=status.HTTP_200_OK)
async def list_games(session: AsyncSession = Depends(get_session)):
    try:
        return await list_games_logic(session)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e))

# 5. Terminar turno
@router.post("/end-turn", response_model=EndTurnResponse, status_code=status.HTTP_200_OK)
async def end_turn(request: EndTurnRequest, session: AsyncSession = Depends(get_session)) -> EndTurnResponse:
    try:
        return await end_turn_logic(request, session)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e))

# 6. Ver mazo y descarte
@router.get("/{game_id}/decks", response_model=DeckResponse, status_code=status.HTTP_200_OK)
async def get_deck_amounts(game_id: str, session: AsyncSession = Depends(get_session)):
    """
    Devuelve la cantidad de cartas en el mazo regular y el descarte para el juego dado.
    """
    try:
        return await cantidad_mazo_regular_y_descarte(game_id, session)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e))

# 7. Obtener información del turno
@router.get("/{game_id}/turns", response_model=TurnInfoResponse, status_code=status.HTTP_200_OK)
async def get_turn_info(game_id:str, session: AsyncSession = Depends(get_session)):
    try:
        return await get_turn_info_logic(game_id, session)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e))

# 8. No ejecutar acción
@router.post("/pass-action", response_model=PassActionResponse, status_code=status.HTTP_200_OK)
async def pass_action(request: PassActionRequest, session: AsyncSession = Depends(get_session)):
    try:
        return await pass_action_logic(request, session)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e))

# 9. Consultar secretos repartidos
@router.get("/{game_id}/secretos", status_code=status.HTTP_200_OK)
async def get_secretos(game_id: str, session: AsyncSession = Depends(get_session)):
    try:
        result = await session.execute(select(Game).where(Game.id == game_id))
        game = result.scalars().first()
        if not game:
            raise GameError("Partida no encontrada", code=404)
        return {"secretos_por_jugador": game.secretos_por_jugador}
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e))

# 10. Finalizar Juego
@router.post("/{game_id}/finish-game", status_code=status.HTTP_200_OK)
async def finish_game(game_id: str, session: AsyncSession = Depends(get_session)):
    try:
        return await finish_game_logic(game_id, session)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e))

# 11. Jugar set
@router.post("/{game_id}/play/set", status_code=status.HTTP_200_OK)
async def play_set(game_id: str, request: PlaySetRequest, session: AsyncSession = Depends(get_session)):
    """Jugar un set de cartas."""
    try:
        request.game_id = game_id
        return await play_set_logic(request, session)
    except GameError as e:
       
        if getattr(e, "data", None):
            content = {"message": str(e)}
            try:
                content.update(e.data)
            except Exception:
                pass
            return JSONResponse(status_code=e.code, content=content)
        raise HTTPException(status_code=e.code, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# 12. Robar Set
@router.post("/{game_id}/sets/steal", response_model=StealSetResponse, status_code=status.HTTP_200_OK)
async def steal_set(game_id: str, request: StealSetRequest, session: AsyncSession = Depends(get_session)):
    """Permite a un jugador robar un set jugado por otro jugador."""
    try:
        return await steal_set_logic(game_id, request, session)
    except GameError as e:
        if getattr(e, "data", None):
            content = {"message": str(e)}
            try:
                content.update(e.data)
            except Exception:
                pass
            return JSONResponse(status_code=e.code, content=content)
        raise HTTPException(status_code=e.code, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# 13. Websocket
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

