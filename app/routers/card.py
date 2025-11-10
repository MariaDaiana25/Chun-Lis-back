# pylint: disable=missing-function-docstring

from fastapi import APIRouter, status, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_session
from app.services.card_service import draw_from_deck, tomar_carta, take_last_discarded_logic
from app.services.helpers.events.devious import play_social_faux_pas_logic
from app.services.exceptions import GameError
from fastapi import HTTPException
from app.schemas.card_schema import (DrawFromDeckRequest, DrawFromDeckResponse,
                                    DrawCardRequest, DrawCardResponse,
                                    LastDiscardedCardsResponse, LastDiscardedCardsRequest,
                                    SocialFauxPasRequest, SocialFauxPasResponse)

# Define el router
router = APIRouter()

# Ruta: Sacar carta del mazo
@router.post("/{game_id}/deck/draw", response_model=DrawFromDeckResponse, status_code=status.HTTP_200_OK)
async def draw_from_deck_endpoint(game_id: str, request: DrawFromDeckRequest, session: AsyncSession = Depends(get_session)):
    try:
        return await draw_from_deck(game_id, request, session)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e)) from e

# Ruta: Tomar cartas específicas
@router.post("/draw-card", response_model=DrawCardResponse, status_code=status.HTTP_200_OK)
async def draw_card_endpoint(request: DrawCardRequest, session: AsyncSession = Depends(get_session)):
    try:
        return await tomar_carta(request, session)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e)) from e


# Ruta: Ver últimas n cartas del descarte
@router.get("/{game_id}/discard", response_model=LastDiscardedCardsResponse, status_code=status.HTTP_200_OK)
async def take_last_discarded_endpoint(game_id: str, player_id: int, n_last: int, session: AsyncSession = Depends(get_session)):
    try:
        request = LastDiscardedCardsRequest(game_id=game_id, player_id=player_id)
        return await take_last_discarded_logic(request, n_last, session)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e)) from e
    
    
#Ruta: Acción de la carta Social Faux Pas
@router.post("/{game_id}/card/social-faux-pas", response_model=SocialFauxPasResponse, status_code=status.HTTP_200_OK)
async def play_social_faux_pas(game_id: str, request: SocialFauxPasRequest, session: AsyncSession = Depends(get_session)):
    """Permite a un jugador jugar la carta 'Social Faux Pas' y forzar al objetivo a revelar un secreto."""
    try:
        return await play_social_faux_pas_logic(request, session)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e))