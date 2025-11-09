# pylint: disable=missing-function-docstring

from fastapi import APIRouter, status, Depends, WebSocket, WebSocketDisconnect, Query, HTTPException
from fastapi.responses import JSONResponse
from app.services.exceptions import GameError
from sqlalchemy.ext.asyncio import AsyncSession
from app.schemas.schemas import (
    JoinGameRequest,
    GameStateResponse,
    StartGameRequest,StartGameResponse,
    EndTurnResponse,EndTurnRequest,
    GameCreateRequest,GameCreateResponse,
    TurnInfoResponse,
    PassActionRequest,PassActionResponse,
    GetDeckTopRequest,GetDeckTopResponse,
    PlaySetRequest,
    StealSetRequest,StealSetResponse,
    TakeDraftCardRequest,TakeDraftCardResponse,
    SelectTargetResponse, SelectTargetRequest,
    QuitGameLobbyRequest, QuitGameLobbyResponse,
    CancelGameLobbyRequest, CancelGameLobbyResponse,
    SocialDisgraceResponse, SocialDisgraceRequest
)


from app.schemas.deck_schema import DeckResponse

from app.services.game_service import (
    cancel_game_lobby_logic,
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
    play_set_logic,  # Added missing import
    get_played_sets_logic,
    steal_set_logic,
    take_card_from_draft_logic,
    select_target_player_logic,
    quit_game_lobby_logic,
    manage_social_disgrace_logic)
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

# 9. Consultar secreto de un jugador
@router.get("/{game_id}/secretos", status_code=status.HTTP_200_OK)
async def get_secretos(game_id: str, player_id: int = Query(..., description="ID del jugador"), session: AsyncSession = Depends(get_session)):
    result = await session.execute(select(Game).where(Game.id == game_id))
    game = result.scalars().first()
    if not game:
        return {"error": "Partida no encontrada"}
    
    # Obtener el jugador para acceder a revealed_secret_indexes
    player_result = await session.execute(select(Player).where(Player.game_id == game_id, Player.id == player_id))
    player = player_result.scalars().first()
    
    secretos = game.secretos_por_jugador
    secrets = secretos.get(str(player_id)) if secretos else None
    if secrets is None:
        return {"error": "Secreto no encontrado para el jugador"}
    
    # Obtener índices revelados del jugador
    revealed_indexes = []
    if player and hasattr(player, 'revealed_secret_indexes') and player.revealed_secret_indexes:
        revealed_indexes = player.revealed_secret_indexes.get(str(player_id), [])
    
    print(f"🔍 GET /secretos - Player {player_id}: revealed_indexes = {revealed_indexes}")
    
    return {
        "secrets": secrets,
        "revealed_secret_indexes": revealed_indexes
    }

# 10. Finalizar Partida
@router.post("/{game_id}/finish-game", status_code=status.HTTP_200_OK)
async def finish_game(game_id: str, session: AsyncSession = Depends(get_session)):
    """
    Endpoint para finalizar el juego.
    El frontend debe llamar este endpoint cuando esté listo (ej: después de mostrar animaciones).
    """
    try:
        result = await finish_game_logic(game_id, session)
        
        # Broadcast del resultado final a todos los jugadores
        await manager.broadcast(game_id, {
            "event": "game_finished",
            "winner": result.get("winner"),
            "reason": result.get("reason"),
            "message": result.get("message")
        })
        
        return result
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e))


# 11. Obtener cartas del tope del mazo draft
@router.get("/get-deck-top", response_model=GetDeckTopResponse, status_code=status.HTTP_200_OK)
async def get_deck_top_cards(
    game_id: str,
    session: AsyncSession = Depends(get_session)
) -> GetDeckTopResponse:
    """
    Obtener las 3 cartas del tope del mazo draft (públicas, sin requerir jugador).
    """
    result = await session.execute(select(Game).where(Game.id == game_id))
    game = result.scalars().first()
    if not game:
        raise GameError("Partida no encontrada", code=404)
    if not game.started:
        raise GameError("La partida no ha comenzado", code=400)
    try:
        return await get_deck_top_cards_logic(GetDeckTopRequest(game_id=game_id), session)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e))
    

# 12. Tomar carta del draft
@router.post("/take-draft-card", response_model=TakeDraftCardResponse, status_code=status.HTTP_200_OK)
async def take_draft_card(request: TakeDraftCardRequest, session: AsyncSession = Depends(get_session)):
    """Permite a un jugador tomar una carta del draft y repone automáticamente."""
    try:
        return await take_card_from_draft_logic(request, session)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e))



# 13. Jugar set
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
    



# Endpoint especial para agregar Ariadne Oliver a un set de otro jugador
@router.post("/{game_id}/play/ariadne", status_code=status.HTTP_200_OK)
async def play_ariadne(game_id: str, request: PlaySetRequest, session: AsyncSession = Depends(get_session)):
    """Agregar Ariadne Oliver a un set de otro jugador (endpoint dedicado para el front)."""
    try:
        request.game_id = game_id
        # Forzar que solo se pueda usar para Ariadne Oliver
        if not request.card_ids or len(request.card_ids) != 1 or request.card_ids[0] != "Ariadne Oliver":
            raise HTTPException(status_code=400, detail="Este endpoint solo permite agregar Ariadne Oliver a un set ajeno.")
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
    

# 14. Obtener sets jugados
@router.get("/{game_id}/sets", status_code=status.HTTP_200_OK)
async def get_played_sets(game_id: str, session: AsyncSession = Depends(get_session)):
    try:
        return await get_played_sets_logic(game_id, session)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e))
    


# 15. Robar Set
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

#16. Seleccionar Jugador para una acción
@router.post("/{game_id}/action/select-player", response_model=SelectTargetResponse, status_code=status.HTTP_200_OK)
async def select_target_player(game_id: str, request: SelectTargetRequest, session: AsyncSession = Depends(get_session)):
    """Permite a un jugador seleccionar otro para realizar un efecto"""
    try:
        return await select_target_player_logic(request,session)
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
    
    
    
#17. Manejar estado de Desgracia Social
    #Entrar en Desgracia Social
@router.post("/{game_id}/social-disgrace/enter", response_model=SocialDisgraceResponse, status_code=status.HTTP_200_OK)
async def enter_social_disgrace(game_id: str, request: SocialDisgraceRequest, session: AsyncSession = Depends(get_session)):
    """Permite que un jugador entre en desgracia social."""
    try:
        request.game_id = game_id
        return await manage_social_disgrace_logic("Enter", request, session)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e))

    #Salir de Desgracia Social
@router.post("/{game_id}/social-disgrace/leave", response_model=SocialDisgraceResponse, status_code=status.HTTP_200_OK)
async def leave_social_disgrace(game_id: str, request: SocialDisgraceRequest, session: AsyncSession = Depends(get_session)):
    """Permite que un jugador salga de desgracia social."""
    try:
        request.game_id = game_id
        return await manage_social_disgrace_logic("Exit", request, session)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e))

    #Jugar en Desgracia Social
@router.post("/{game_id}/social-disgrace/play", response_model=SocialDisgraceResponse, status_code=status.HTTP_200_OK)
async def play_in_social_disgrace(game_id: str, request: SocialDisgraceRequest, session: AsyncSession = Depends(get_session)):
    """Permite jugar una carta en desgracia social (solo 'Not So Fast')."""
    try:
        request.game_id = game_id
        return await manage_social_disgrace_logic("Play", request, session)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e))



# 18. Websocket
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

@router.post("/{game_id}/leave", response_model=QuitGameLobbyResponse, status_code=status.HTTP_200_OK)
async def quit_game_lobby(player_id:int, game_id:str, session: AsyncSession = Depends(get_session))-> QuitGameLobbyResponse:
    try:
        request = QuitGameLobbyRequest(player_id=player_id, game_id=game_id)
        return await quit_game_lobby_logic(request, session)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e))
    
@router.post("/{game_id}/cancel", response_model=CancelGameLobbyResponse, status_code=status.HTTP_200_OK)
async def cancel_game_lobby(host_id:int, game_id:str, session: AsyncSession = Depends(get_session))-> CancelGameLobbyResponse:
    try:
        request = CancelGameLobbyRequest(host_id=host_id, game_id=game_id)
        return await cancel_game_lobby_logic(request, session)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e))

