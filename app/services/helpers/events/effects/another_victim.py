"""
Efecto de carta: Another Victim

Regla:
"Take any existing set from another player and play it front of you.
You now own this set."
"""
from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.game_model import Game
from app.models.player_model import Player
from app.services.exceptions import GameError
from app.utils.sqlalchemy_safe import safe_flag_modified


async def effect_another_victim(
    game: Game,
    player: Player,
    extra_data: dict[str, Any],
    session: AsyncSession
) -> dict[str, Any]:
    """
    Another Victim effect.
    
    Roba un set existente de otro jugador y transfiere la propiedad.
    
    Args:
        game: Instancia de Game
        player: Jugador que ejecuta el evento
        extra_data: {"set_index": int, "target_player_id": int}
        session: AsyncSession
    
    Returns:
        dict con detalles del robo
    
    Raises:
        GameError: Si no hay sets, índice inválido, o intentas robarte a ti mismo
    """
    set_index = extra_data.get("set_index")
    target_player_id = extra_data.get("target_player_id")
    
    if set_index is None:
        raise GameError("Debes especificar 'set_index' en extra_data", code=400)
    
    if not target_player_id:
        raise GameError("Debes especificar 'target_player_id' en extra_data", code=400)
    
    # Validar que hay sets jugados
    if not game.played_sets or len(game.played_sets) == 0:
        raise GameError("No hay sets para robar", code=400)
    
    # Validar índice de set
    if set_index < 0 or set_index >= len(game.played_sets):
        raise GameError(f"Índice de set inválido: {set_index}", code=400)
    
    target_set = game.played_sets[set_index]
    
    # Validar que el set pertenece al jugador objetivo
    if target_set["player_id"] != target_player_id:
        raise GameError(
            f"El set no pertenece al jugador objetivo (pertenece a {target_set['player_id']})",
            code=400
        )
    
    # No puedes robarte a ti mismo
    if target_player_id == player.id:
        raise GameError("No puedes robarte un set a ti mismo", code=400)
    
    # Cargar jugador objetivo para obtener su nombre
    target_player = await session.get(Player, target_player_id)
    if not target_player:
        raise GameError("Jugador objetivo no encontrado", code=404)
    
    # Transferir propiedad del set
    original_owner_name = target_set["player_name"]
    target_set["player_id"] = player.id
    target_set["player_name"] = player.name
    target_set["stolen"] = True
    target_set["stolen_from"] = target_player_id
    target_set["stolen_from_name"] = original_owner_name
    target_set["stolen_at"] = game.current_turn_index
    target_set["usable_from_turn"] = game.current_turn_index + 1
    
    # Registrar en table_cards
    if not hasattr(game, 'table_cards') or game.table_cards is None:
        game.table_cards = []
    
    game.table_cards.append({
        "action": "stole_set_via_event",
        "player_id": player.id,
        "player_name": player.name,
        "set_index": set_index,
        "event_card": "Another Victim"
    })
    
    # Marcar modificaciones
    safe_flag_modified(game, "played_sets")
    safe_flag_modified(game, "table_cards")
    
    return {
        "set_stolen": True,
        "set_index": set_index,
        "stolen_from": target_player_id,
        "stolen_from_name": original_owner_name,
        "set_type": target_set.get("type", "unknown")
    }
