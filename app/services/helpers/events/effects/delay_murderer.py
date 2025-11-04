"""
Efecto de carta: Delay the murderer's escape!

Regla:
"Take up to five cards from the top of the discard pile and place them face-down
on the draw pile in any order, then remove this card from the game."
"""
from typing import Any

from app.models.game_model import Game
from app.services.exceptions import GameError
from app.utils.sqlalchemy_safe import safe_flag_modified


async def effect_delay_murderer_escape(
    game: Game,
    extra_data: dict[str, Any]
) -> dict[str, Any]:
    """
    Delay The Murderer Escape effect.
    
    Flujo de 2 fases (opcional):
    1. Sin card_selection: retorna las top 5 del descarte para elegir (opcional)
    2. Con card_selection: mueve hasta 5 cartas del descarte al mazo
    
    Args:
        game: Instancia de Game
        extra_data: {} en fase 1, {"card_selection": list[str]} en fase 2
    
    Returns:
        dict con fase y datos relevantes
    
    Raises:
        GameError: Si descarte vacío, más de 5 cartas, o carta no disponible
    """
    if not hasattr(game, 'discard_pile') or not game.discard_pile:
        raise GameError("El descarte está vacío", code=400)
    
    # Obtener selección de cartas y orden
    card_selection = extra_data.get("card_selection", [])
    
    # Obtener las últimas 5 del descarte
    top_five = game.discard_pile[-5:] if len(game.discard_pile) >= 5 else game.discard_pile[:]
    
    if not card_selection:
        # Fase 1 (opcional): Mostrar cartas disponibles
        return {
            "phase": "selection",
            "available_cards": top_five,
            "message": "Selecciona hasta 5 cartas del descarte (en el orden que quieras ponerlas en el mazo)"
        }
    
    # Fase 2: Aplicar la selección
    if len(card_selection) > 5:
        raise GameError("Solo puedes tomar hasta 5 cartas", code=400)
    
    # Validar que todas las cartas seleccionadas están en el top 5
    for card in card_selection:
        if card not in top_five:
            raise GameError(
                f"La carta '{card}' no está en las 5 superiores del descarte",
                code=400
            )
    
    # Remover las cartas del descarte
    for card in card_selection:
        game.discard_pile.remove(card)
    
    # Agregar al mazo en el orden especificado (boca abajo = al inicio del deck)
    if not hasattr(game, 'deck') or game.deck is None:
        game.deck = []
    
    # Insertar al inicio del deck en el orden dado
    for card in reversed(card_selection):  # Reversed para mantener el orden
        game.deck.insert(0, card)
    
    # Marcar modificaciones
    safe_flag_modified(game, "discard_pile")
    safe_flag_modified(game, "deck")
    
    return {
        "phase": "completed",
        "cards_moved": len(card_selection),
        "cards": card_selection,
        "removed_from_game": True,  # La carta de evento se remueve, no se descarta
        "new_deck_size": len(game.deck)
    }
