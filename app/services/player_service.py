from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from fastapi import HTTPException
from app.models.player import Player
from app.schemas.schemas import PlayerCreate, PlayerResponse

async def registrar_player(player: PlayerCreate, session: AsyncSession) -> PlayerResponse:
    nuevo_player = Player(
        nombre=player.nombre,
        fecha_nacimiento=player.fecha_nacimiento,
        avatar=player.avatar
    )
    session.add(nuevo_player)
    await session.commit()
    await session.refresh(nuevo_player)
    return PlayerResponse(
        id=nuevo_player.id,
        nombre=nuevo_player.nombre,
        fecha_nacimiento=nuevo_player.fecha_nacimiento,
        avatar=nuevo_player.avatar
    )
