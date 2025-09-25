# ARCHIVO COMPLETO FALTANTE:
from fastapi import APIRouter, status, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.schemas.schemas import PlayerCreate, PlayerResponse
from app.db.database import get_session
from app.services.player_service import register_player

router = APIRouter()

@router.post("/register", response_model=PlayerResponse, status_code=status.HTTP_201_CREATED)
async def create_player(player: PlayerCreate, session: AsyncSession = Depends(get_session)):
    return await register_player(player, session)