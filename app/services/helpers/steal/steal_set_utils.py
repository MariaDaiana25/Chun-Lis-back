from datetime import datetime
from app.utils.sqlalchemy_safe import safe_flag_modified

def transfer_set_ownership(game, set_index, new_player, original_player):
    """
    Cambia la propiedad de un set robado, actualiza metadatos y marca el set como robado.
    """
    target_set = game.played_sets[set_index]
    original_owner = original_player.name if getattr(original_player, 'name', None) else target_set.get('player_name')
    target_set['player_id'] = new_player.id
    target_set['player_name'] = new_player.name
    target_set['stolen_from'] = original_player.id
    target_set['stolen_from_name'] = original_owner
    target_set['stolen_at'] = datetime.utcnow().isoformat() + "Z"
    target_set['stolen'] = True
    target_set['usable_from_turn'] = getattr(game, 'current_turn_index', None)
    safe_flag_modified(game, "played_sets")
    return target_set
