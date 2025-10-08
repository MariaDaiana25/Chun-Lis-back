# pylint: disable=missing-function-docstring

from fastapi import APIRouter, status, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_session
from app.services.hand_service import (
    obtener_mano_simple,
    descarte_carta,
    descarte_carta_obligatorio,
)
from app.services.exceptions import GameError  # Importa tu excepción de negocio
from app.schemas.schemas import (
    DiscardCardRequest,
    DiscardCardResponse,
    DiscardCardObligatedRequest,
    DiscardCardObligatedResponse
)
from app.schemas.hand_schema import HandResponse

# Define el router
router = APIRouter()

# Endpoint: Obtener cartas de un jugador (sin validaciones de autenticación)
@router.get("/{game_id}/players/{player_id}/cards", response_model=HandResponse)
async def obtener_mano_endpoint(game_id: str, player_id: int,
                                session: AsyncSession = Depends(get_session)):
    try:
        cards = await obtener_mano_simple(session, game_id, player_id)
        return HandResponse(player_id=player_id, cards=cards)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e)) from e

# Ruta: Descarte normal
@router.post("/discard-card", response_model=DiscardCardResponse, status_code=status.HTTP_200_OK)
async def discard_card(request: DiscardCardRequest, session: AsyncSession = Depends(get_session)):
    try:
        return await descarte_carta(request, session)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e))


# Ruta: Descarte Obligatorio
@router.post("/discard-card-obligated", response_model=DiscardCardObligatedResponse, status_code=status.HTTP_200_OK)
async def discard_card_obligated(request: DiscardCardObligatedRequest, session: AsyncSession = Depends(get_session)):
    try:
        return await descarte_carta_obligatorio(request, session)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e))
