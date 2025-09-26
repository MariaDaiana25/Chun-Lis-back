# pylint: disable=missing-function-docstring

from fastapi import APIRouter, status, Depends, Request, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_session
from app.services.hand_service import (
    obtener_mano_con_validaciones,
    descarte_carta,
    descarte_carta_obligatorio,
    tomar_carta
)
from app.schemas.schemas import (
    DiscardCardRequest,
    DiscardCardResponse,
    DiscardCardObligatedRQ,
    DrawCardRequest, DrawCardResponse
)
from app.schemas.hand_schema import HandResponse
from app.utils.websockets_manager import manager

# Define el router
router = APIRouter()

# Simulación de autenticación
async def get_current_user_id(request: Request) -> int:
    user_id = request.headers.get("X-Player-Id")
    if user_id is None:
        raise HTTPException(status_code=400, detail="X-Player-Id header is required")
    return int(user_id)

async def get_is_admin(request: Request) -> bool:
    admin = request.headers.get("X-Is-Admin", "false")
    return admin.lower() == "true"

# Nueva ruta: Obtener cartas de un jugador (con validaciones)
@router.get("/{game_id}/players/{player_id}/cards", response_model=HandResponse)
async def obtener_mano_endpoint(game_id: str, player_id: int,
                                current_id: int = Depends(get_current_user_id),
                                is_admin: bool = Depends(get_is_admin),
                                session: AsyncSession = Depends(get_session)):
    cards = await obtener_mano_con_validaciones(
        session,
        game_id,
        player_id,
        current_id,
        is_admin
    )
    return HandResponse(player_id=player_id, cards=cards)

# Ruta: Descarte normal
@router.post("/discard-card", response_model=DiscardCardResponse, status_code=status.HTTP_200_OK)
async def discard_card(request: DiscardCardRequest, session: AsyncSession = Depends(get_session)):
    return await descarte_carta(request, session)

# Ruta: Descarte obligatorio
@router.post("/discard-card-obligated", response_model=DiscardCardResponse)
async def discard_card_obligated(request: DiscardCardObligatedRQ, session: AsyncSession = Depends(get_session)):
    return await descarte_carta_obligatorio(request, session)

# Ruta antigua (opcional si querés mantenerla, o eliminarla si ya no se usa)
@router.get("/hand/{game_id}/{player_id}")
async def get_player_hand(game_id: str, player_id: int, current_user_id: int, session: AsyncSession = Depends(get_session)):
    return await obtener_mano_con_validaciones(session, game_id, player_id, current_user_id)

# Ruta: Tomar carta
@router.post("/draw-card", response_model=DrawCardResponse, status_code=status.HTTP_200_OK)
async def discard_card(request: DrawCardRequest, session: AsyncSession = Depends(get_session)):
    return await tomar_carta(request, session)
