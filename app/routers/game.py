# pylint: disable=missing-function-docstring

from fastapi import APIRouter, status, Depends, WebSocket, WebSocketDisconnect, Query, HTTPException
from fastapi.responses import JSONResponse
from app.services.exceptions import GameError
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
    StealSetResponse,
    GetDeckTopRequest,
    GetDeckTopResponse  # Ensure this import is present
    )

from app.schemas.deck_schema import DeckResponse

from app.services.game_service import (
    get_deck_top_cards_logic,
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
    play_set_logic  # Added missing import
    )
from app.services.game_service import play_set_logic
from app.services.exceptions import GameError
from fastapi.responses import JSONResponse
from app.utils.websockets_manager import manager
from app.db.database import get_session
from app.models.game_model import Game
from app.models.player_model import Player
from sqlalchemy.future import select
import uuid

#SOLO DEFINE RUTAS

router = APIRouter()


# 1. Crear partida
@router.post("/create-game", response_model=GameCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_game(request: GameCreateRequest, session: AsyncSession = Depends(get_session)):
    try:
        return await create_game_logic(request, session)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e)) from e

# 2. Unirse a partida
@router.post("/join-game", response_model=GameStateResponse, status_code=status.HTTP_200_OK)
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
    result = await session.execute(select(Game).where(Game.id == game_id))
    game = result.scalars().first()
    if not game:
        return {"error": "Partida no encontrada"}
    return {"secretos_por_jugador": game.secretos_por_jugador}

# 10. Finalizar Partida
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
    import logging
    logging.warning(f"WebSocket intento de conexión: game_id={game_id}, name='{name}'")
    if not name or not name.strip() or name == "Anon":
        logging.error(f"Conexión rechazada: nombre inválido ('{name}')")
        await websocket.close(code=403)
        return
    await manager.connect(game_id, websocket, player_name = name)
    try:
        while True:
            await websocket.receive_text() #mantiene la conexión abierta
    except WebSocketDisconnect:
        manager.disconnect(game_id, websocket)
        logging.info(f"Limpieza de WebSocket completada para {name}")

@router.get("/get-deck-top", response_model=GetDeckTopResponse, status_code=status.HTTP_200_OK)
async def get_deck_top_cards(
    game_id: str, 
    player_id: int = Query(..., description="ID del jugador"),
    session: AsyncSession = Depends(get_session)
) -> GetDeckTopResponse:
    """
    Obtener las 3 cartas del tope del mazo (solo visual, sin interactuar)
    Se mantienen fijas desde que inicia la partida
    """
    result = await session.execute(select(Game).where(Game.id == game_id))
    game = result.scalars().first()
    
    if not game:
        raise GameError("Partida no encontrada", code=404)
    if not game.started:
        raise GameError("La partida no ha comenzado", code=400)
    

    player = await session.get(Player, player_id)
    if not player or player.game_id != game_id:
        raise GameError("Jugador no está en la partida", code=404)
    try:
        return await get_deck_top_cards_logic(GetDeckTopRequest(player_id=player_id, game_id=game_id), session)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e))
