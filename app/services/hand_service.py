from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.models.hand import Hand

async def obtener_mano(session: AsyncSession,
                       game_id: str, player_id: int) -> Hand | None:
    
    result = await session.execute(
        select(Hand).where(
        (Hand.game_id == game_id) &
        (Hand.player_id == player_id)
        )
    )
    return result.scalars_one_or_none()