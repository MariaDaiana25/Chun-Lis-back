"""
Utilidades comunes para el manejo de eventos
"""
from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand
from app.services.exceptions import GameError
from app.utils.sqlalchemy_safe import safe_flag_modified


# Cartas de evento disponibles
EVENT_CARDS = {
    "Cards off the table",
    "Another Victim",
    "Look into the ashes",
    "And then there was one more...",
    "Delay the murderer's escape!",
    "Early train to Paddington",
    "Card Trade",
    "Point your Suspicions",
    "Dead Card Folly"
}

NOT_SO_FAST = "Not so fast"


async def load_game_entity(game_id: int, session: AsyncSession) -> Game:
    """Carga la entidad Game desde la base de datos."""
    game = await session.get(Game, game_id)
    if not game:
        raise GameError(f"Partida {game_id} no encontrada", code=404)
    return game


async def load_player_entity(player_id: int, session: AsyncSession) -> Player:
    """Carga la entidad Player desde la base de datos."""
    player = await session.get(Player, player_id)
    if not player:
        raise GameError(f"Jugador {player_id} no encontrado", code=404)
    return player


async def load_hand_entity(
    player_id: int, 
    game_id: int, 
    session: AsyncSession
) -> Hand:
    """Carga la mano de un jugador en una partida específica."""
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


def handle_event_card_discard(
    event_card_name: str,
    hand: Hand,
    game: Game
) -> dict[str, Any]:
    """
    Maneja el descarte de la carta de evento.
    
    Algunas cartas se descartan normalmente, otras se remueven del juego.
    
    Args:
        event_card_name: Nombre de la carta de evento
        hand: Mano del jugador
        game: Instancia del juego
    
    Returns:
        dict con información del descarte
    """
    # Cartas que se remueven del juego (no van al descarte)
    REMOVED_FROM_GAME_CARDS = {
        "Delay the murderer's escape!",
        "Early train to Paddington"
    }
    
    # Remover carta de la mano
    if event_card_name in hand.cards:
        hand.cards.remove(event_card_name)
        safe_flag_modified(hand, "cards")
    
    removed_from_game = event_card_name in REMOVED_FROM_GAME_CARDS
    
    if not removed_from_game:
        # Descarte normal
        if not hasattr(game, 'discard_pile') or game.discard_pile is None:
            game.discard_pile = []
        game.discard_pile.append(event_card_name)
        safe_flag_modified(game, "discard_pile")
    
    return {
        "card_discarded": event_card_name,
        "removed_from_game": removed_from_game
    }
