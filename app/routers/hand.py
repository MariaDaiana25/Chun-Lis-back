# pylint: disable=missing-function-docstring

from fastapi import APIRouter, status, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession
from app.schemas.schemas import DiscardCardRequest, DiscardCardResponse, DiscardCardObligatedRQ
from app.db.database import get_session
from app.services.hand_service import descarte_carta, descarte_obligatorio, obtener_mano_con_validaciones
# from app.services.player_service import register_player as register_player_service
from app.utils.websockets_manager import manager
# from app.schemas.schemas import CardResponse
# from app.services.hand_service import obtener_mano_con_validaciones


import uuid

#SOLO DEFINE RUTAS

router = APIRouter()

@router.post("/discard-card", response_model=DiscardCardResponse, status_code=status.HTTP_200_OK)
async def discard_card(request: DiscardCardRequest, session: AsyncSession = Depends(get_session)):
    return await descarte_carta(request, session)

# FALTA ESTA RUTA:
@router.post("/discard-card-obligated", response_model=DiscardCardResponse)
async def discard_card_obligated(request: DiscardCardObligatedRQ, session: AsyncSession = Depends(get_session)):
    return await descarte_obligatorio(request, session)

# FALTA ESTA RUTA:
@router.get("/hand/{game_id}/{player_id}")
async def get_player_hand(game_id: str, player_id: int, current_user_id: int, session: AsyncSession = Depends(get_session)):
    return await obtener_mano_con_validaciones(session, game_id, player_id, current_user_id)