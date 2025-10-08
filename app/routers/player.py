from fastapi import APIRouter, status, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.schemas.schemas import PlayerCreate, PlayerResponse
from app.db.database import get_session
from app.services.player_service import register_player
from app.services.exceptions import GameError  # Importa tu excepción de negocio

router = APIRouter()

@router.post("/register", response_model=PlayerResponse, status_code=status.HTTP_201_CREATED)
async def create_player(player: PlayerCreate, session: AsyncSession = Depends(get_session)):
    try:
        return await register_player(player, session)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e))