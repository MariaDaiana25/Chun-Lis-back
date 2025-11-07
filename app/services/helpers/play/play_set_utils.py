"""
Utilidades específicas para la manipulación de jugadas y sets.
Incluye helpers para table_cards, cartas_por_levantar, y lógica auxiliar de bajo nivel.
"""

from datetime import datetime
from app.utils.sqlalchemy_safe import safe_flag_modified

def set_cartas_por_levantar(game, player_id, needed: int):
    """
    Helper para fijar el contador de cartas que puede levantar un jugador.
    Normaliza la key a string y marca la columna como modificada para que
    SQLAlchemy persista el cambio.
    """
    if not hasattr(game, "cartas_por_levantar") or game.cartas_por_levantar is None:
        game.cartas_por_levantar = {}
    game.cartas_por_levantar[str(player_id)] = needed
    safe_flag_modified(game, "cartas_por_levantar")


def add_table_card(game, action, player, set_index=None, card=None):
    """
    Agrega una entrada a table_cards para registrar acciones visibles en la mesa.
    """
    if not hasattr(game, 'table_cards') or game.table_cards is None:
        game.table_cards = []
        safe_flag_modified(game, "table_cards")
    table_entry = {
        "action": action,
        "player_id": player.id,
        "player_name": player.name,
        "played_at": datetime.utcnow().isoformat() + "Z"
    }
    if set_index is not None:
        table_entry["set_index"] = set_index
    if card is not None:
        table_entry["card"] = card
    game.table_cards.append(table_entry)
    safe_flag_modified(game, "table_cards")


def add_cards_to_own_set(game, hand, target_set, card_ids):
    """
    Agrega cartas a un set objetivo y las mueve a la pila de descarte.
    """
    for c in card_ids:
        try:
            hand.cards.remove(c)
        except ValueError:
            pass
        if not hasattr(game, 'discard_pile') or game.discard_pile is None:
            game.discard_pile = []
        game.discard_pile.append(c)
        target_set['cards'].append(c)
    safe_flag_modified(hand, "cards")
    safe_flag_modified(game, "discard_pile")
    safe_flag_modified(game, "played_sets")
    target_set['created_at'] = datetime.utcnow().isoformat() + "Z"
