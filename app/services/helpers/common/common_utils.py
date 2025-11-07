"""
Utilidades comunes para manejo de cartas y descarte.
"""
from app.models.game_model import Game
from app.models.hand_model import Hand
from app.utils.sqlalchemy_safe import safe_flag_modified


def discard_card_from_hand(
    hand: Hand,
    game: Game,
    card_name: str,
    remove_from_game: bool = False
) -> None:
    """
    Descarta una carta de la mano del jugador.
    
    Si remove_from_game es False, la carta va al discard_pile.
    Si es True, la carta se remueve completamente del juego.
    
    Args:
        hand: Mano del jugador
        game: Instancia del juego
        card_name: Nombre de la carta a descartar
        remove_from_game: Si True, no va al discard_pile (se remueve del juego)
    """
    # Remover carta de la mano
    if card_name in hand.cards:
        hand.cards.remove(card_name)
        safe_flag_modified(hand, "cards")
    
    # Añadir al discard_pile solo si no se remueve del juego
    if not remove_from_game:
        if not hasattr(game, 'discard_pile') or game.discard_pile is None:
            game.discard_pile = []
        game.discard_pile.append(card_name)
        safe_flag_modified(game, "discard_pile")
