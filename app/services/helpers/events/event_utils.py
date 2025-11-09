"""
Utilidades específicas para el manejo de eventos.
Para utilidades comunes ver: app.services.helpers.common
"""
from typing import Any

from app.models.game_model import Game
from app.models.hand_model import Hand
from app.services.helpers.common import discard_card_from_hand


# Cartas de evento disponibles
EVENT_CARDS = {
    "Cards off the table",
    "Another Victim",
    "Look into the ashes",
    "And then there was one more...",
    "Delay the murderer's escape!",
    "Early train to Paddington",
    "Card trade",
    "Point your suspicions",
    "Dead card folly"
}

NOT_SO_FAST = "Not so fast"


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
    
    removed_from_game = event_card_name in REMOVED_FROM_GAME_CARDS
    
    # Usar función común de descarte
    discard_card_from_hand(
        hand=hand,
        game=game,
        card_name=event_card_name,
        remove_from_game=removed_from_game
    )
    
    return {
        "card_discarded": event_card_name,
        "removed_from_game": removed_from_game
    }

