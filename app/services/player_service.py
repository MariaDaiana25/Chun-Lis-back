from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from fastapi import HTTPException
from app.models.player_model import Player
from app.schemas.schemas import PlayerCreate, PlayerResponse

async def register_player(player: PlayerCreate, session: AsyncSession) -> PlayerResponse:
    # Check if name already exists
    result = await session.execute(select(Player).where(Player.name == player.name))
    if result.scalars().first():
        raise HTTPException(status_code=400, detail="Name already registered")

    new_player = Player(
        name=player.name,
        birthdate=player.birthdate,
        avatar=player.avatar
    )
    session.add(new_player)
    await session.commit()
    await session.refresh(new_player)
    
    # Debug: verificar que el ID se asignó correctamente
    print(f"DEBUG: Player creado con ID: {new_player.id}")
    
    if new_player.id is None:
        raise HTTPException(status_code=500, detail="Error: no se pudo asignar ID al jugador")
    
    return PlayerResponse(
        id=new_player.id,
        name=new_player.name,
        birthdate=new_player.birthdate,
        avatar=new_player.avatar
    )
