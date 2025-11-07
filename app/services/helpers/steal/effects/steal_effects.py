"""Efectos específicos para la carta 'Another Victim' y robo de sets."""
from datetime import datetime
from app.utils.sqlalchemy_safe import safe_flag_modified


def apply_another_victim_effect(game, hand, player):
    """
    Aplica el efecto de jugar 'Another Victim':
    - Remueve la carta de la mano del jugador
    - La descarta a la pila de descarte
    """
    card_name = "Another Victim"
    
    if card_name in hand.cards:
        hand.cards.remove(card_name)
        safe_flag_modified(hand, "cards")
    
    # Agregar a pila de descarte
    if not hasattr(game, 'discard_pile') or game.discard_pile is None:
        game.discard_pile = []
    game.discard_pile.append(card_name)
    safe_flag_modified(game, "discard_pile")


def register_visible_card(game, player):
    """
    Registra 'Another Victim' como carta visible en la mesa (table_cards).
    Esto permite que otros jugadores vean qué carta se jugó.
    """
    if not hasattr(game, 'table_cards') or game.table_cards is None:
        game.table_cards = []
        safe_flag_modified(game, "table_cards")

    table_entry = {
        "card": "Another Victim",
        "player_id": player.id,
        "player_name": player.name,
        "played_at": datetime.utcnow().isoformat() + "Z"
    }
    game.table_cards.append(table_entry)
    safe_flag_modified(game, "table_cards")
