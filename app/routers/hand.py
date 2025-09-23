# pylint: disable=missing-function-docstring

from fastapi import APIRouter, status, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession
from app.schemas.schemas import DiscardCardRequest, DiscardCardResponse
from app.db.database import get_session
from app.services.hand_service import descarte_carta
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