# ARCHIVO COMPLETO FALTANTE:

from fastapi import APIRouter, status, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.schemas.schemas import PlayerCreate, PlayerResponse, PlayerSchema
from app.db.database import get_session, get_async_session
from app.services.player_service import register_player
from app.models.player_model import Player
from typing import List

router = APIRouter()


@router.post("/register", response_model=PlayerResponse, status_code=status.HTTP_201_CREATED)
async def create_player(player: PlayerCreate, session: AsyncSession = Depends(get_session)):
    return await register_player(player, session)

# Nuevo endpoint: listar todos los jugadores
@router.get("/players", response_model=List[PlayerSchema])
async def list_all_players(session: AsyncSession = Depends(get_async_session)):
    result = await session.execute(select(Player))
    players = result.scalars().all()
    return players

# Nuevo endpoint: listar jugadores por partida
@router.get("/game/{game_id}/players", response_model=List[PlayerSchema])
async def list_players_by_game(game_id: str, session: AsyncSession = Depends(get_async_session)):
    result = await session.execute(select(Player).where(Player.game_id == game_id))
    players = result.scalars().all()
    return players