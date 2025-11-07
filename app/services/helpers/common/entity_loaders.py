"""
Funciones para cargar entidades de la base de datos.
Compartidas entre todos los orchestrators (events, play, steal).
"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand
from app.services.exceptions import GameError


async def load_game_entity(game_id: int, session: AsyncSession) -> Game:
    """
    Carga la entidad Game desde la base de datos.
    
    Args:
        game_id: ID de la partida
        session: AsyncSession de SQLAlchemy
    
    Returns:
        Instancia de Game
    
    Raises:
        GameError: Si la partida no existe
    """
    game = await session.get(Game, game_id)
    if not game:
        raise GameError(f"Partida {game_id} no encontrada", code=404)
    return game


async def load_player_entity(player_id: int, session: AsyncSession) -> Player:
    """
    Carga la entidad Player desde la base de datos.
    
    Args:
        player_id: ID del jugador
        session: AsyncSession de SQLAlchemy
    
    Returns:
        Instancia de Player
    
    Raises:
        GameError: Si el jugador no existe
    """
    player = await session.get(Player, player_id)
    if not player:
        raise GameError(f"Jugador {player_id} no encontrado", code=404)
    return player


async def load_hand_entity(
    player_id: int,
    game_id: int,
    session: AsyncSession
) -> Hand:
    """
    Carga la mano de un jugador en una partida específica.
    
    Args:
        player_id: ID del jugador
        game_id: ID de la partida
        session: AsyncSession de SQLAlchemy
    
    Returns:
        Instancia de Hand
    
    Raises:
        GameError: Si la mano no existe
    """
    result = await session.execute(
        select(Hand).where(
            Hand.player_id == player_id,
            Hand.game_id == game_id
        )
    )
    hand = result.scalars().first()
    if not hand:
        raise GameError(
            f"Mano no encontrada para jugador {player_id} en partida {game_id}",
            code=404
        )
    return hand
