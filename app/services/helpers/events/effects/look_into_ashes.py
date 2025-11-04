"""
Efecto de carta: Look into the ashes

Regla:
"A pattern emerges!
You may look through the top five cards of the discard pile and take one into your hand."
"""
from typing import Any

from app.models.game_model import Game
from app.models.hand_model import Hand
from app.services.exceptions import GameError
from app.utils.sqlalchemy_safe import safe_flag_modified


async def effect_look_into_ashes(
    game: Game,
    hand: Hand,
    extra_data: dict[str, Any]
) -> dict[str, Any]:
    """
    Look Into The Ashes effect.
    
    Flujo de 2 fases:
    1. Sin card_selection: retorna las top 5 del descarte para elegir
    2. Con card_selection: toma la carta elegida y la pone en la mano
    
    Args:
        game: Instancia de Game
        hand: Mano del jugador
        extra_data: {} en fase 1, {"card_selection": str} en fase 2
    
    Returns:
        dict con fase y datos relevantes
    
    Raises:
        GameError: Si descarte vacío o carta no disponible
    """
    if not hasattr(game, 'discard_pile') or not game.discard_pile:
        raise GameError("El descarte está vacío", code=400)
    
    # Obtener las últimas 5 cartas del descarte (las más recientes)
    top_five = game.discard_pile[-5:] if len(game.discard_pile) >= 5 else game.discard_pile[:]
    
    card_selection = extra_data.get("card_selection")
    
    if card_selection is None:
        # Fase 1: Retornar las cartas disponibles para elegir
        return {
            "phase": "selection",
            "available_cards": top_five,
            "message": "Selecciona una carta de las disponibles"
        }
    else:
        # Fase 2: Aplicar la selección
        if card_selection not in top_five:
            raise GameError(
                f"La carta '{card_selection}' no está en las 5 superiores del descarte",
                code=400
            )
        
        # Remover del descarte
        game.discard_pile.remove(card_selection)
        
        # Agregar a la mano
        if not hand.cards:
            hand.cards = []
        hand.cards.append(card_selection)
        
        # Marcar modificaciones
        safe_flag_modified(game, "discard_pile")
        safe_flag_modified(hand, "cards")
        
        return {
            "phase": "completed",
            "card_taken": card_selection,
            "cards_in_hand": len(hand.cards)
        }
