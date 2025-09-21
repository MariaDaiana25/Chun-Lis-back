# pylint: disable=missing-function-docstring

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.models.hand import Hand
from app.models.game import Game, Player
from fastapi import HTTPException

async def obtener_mano(session: AsyncSession,
                       game_id: str, player_id: int) -> Hand | None:
    
    result = await session.execute(
        select(Hand).where(
        (Hand.game_id == game_id) &
        (Hand.player_id == player_id)
        )
    )
    return result.scalars_one_or_none()

async def obtener_mano_con_validaciones(session: AsyncSession,
                                       game_id: str,
                                       player_id: int,
                                       current_user_id: int,
                                       is_admin: bool = False) -> list[str]:
    
    # Se verifica que la partida exista
    result_game = await session.get(Game, game_id)
    game = result_game
    if not game:
        raise HTTPException(status_code=404, detail="Partida no encontrada")
    
    # Verifica que el jugador esté en la partida
    result_player = await session.execute(
        select(Player).where(Player.id == player_id,
                             Player.game_id == game_id)
    )
    player = result_player.scalars().first()

    if not player:
        raise HTTPException(status_code=404, detail="Jugador no encontrado en la partida")
    
    # Verifica acceso (solo el dueño o admin)
    if player.id != current_user_id and not is_admin:
        raise HTTPException(status_code=403,
                            detail="No tienes permiso para ver esta mano")
    
    # Obtiene mano del jugador
    result_hand = await session.execute(
        select(Hand).where(Hand.player_id == player_id,
                           Hand.game_id == game_id)
    )
    hand = result_hand.scalars().first()
    if not hand:
        raise HTTPException(status_code=404, detail="Mano no encontrada")    
    return hand.cards