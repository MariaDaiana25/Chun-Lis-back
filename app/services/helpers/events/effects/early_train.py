"""
Efecto de carta: Early train to Paddington

Regla:
"The murderer's escape nears!
Take the top six cards from the draw pile and place them face-up on the discard pile,
then remove this card from the game.
Discarding this card is treated the same as if you had played it."
"""
from typing import Any

from app.models.game_model import Game
from app.services.exceptions import GameError
from app.utils.sqlalchemy_safe import safe_flag_modified


async def effect_early_train_to_paddington(
    game: Game
) -> dict[str, Any]:
    """
    Early Train To Paddington effect.
    
    Mueve 6 cartas del tope del mazo al descarte.
    NOTA: La carta de evento se remueve del juego (no va al descarte).
    
    Args:
        game: Instancia de Game
    
    Returns:
        dict con cartas movidas y flag de remoción
    
    Raises:
        GameError: Si el mazo está vacío
    """
    if not hasattr(game, 'deck') or not game.deck:
        raise GameError("El mazo está vacío", code=400)
    
    # Tomar hasta 6 cartas del tope del deck
    cards_to_move = []
    for _ in range(min(6, len(game.deck))):
        card = game.deck.pop(0)  # Tomar del inicio (tope del mazo)
        cards_to_move.append(card)
    
    # Agregar al descarte
    if not hasattr(game, 'discard_pile') or game.discard_pile is None:
        game.discard_pile = []
    
    game.discard_pile.extend(cards_to_move)
    
    # Marcar modificaciones
    safe_flag_modified(game, "deck")
    safe_flag_modified(game, "discard_pile")
    
    return {
        "cards_moved": len(cards_to_move),
        "cards": cards_to_move,
        "removed_from_game": True,  # La carta de evento se remueve, no se descarta
        "new_deck_size": len(game.deck),
        "new_discard_size": len(game.discard_pile)
    }
