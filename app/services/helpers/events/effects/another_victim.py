"""
Efecto de carta: Another Victim

Regla:
"Take any existing set from another player and play it front of you.
You now own this set."
"""
from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand
from app.services.exceptions import GameError
from app.utils.sqlalchemy_safe import safe_flag_modified


async def effect_another_victim(
    game: Game,
    player: Player,
    extra_data: dict[str, Any],
    session: AsyncSession,
    hand: Hand | None = None
) -> dict[str, Any]:
    """
    Another Victim effect.
    
    Roba un set existente de otro jugador y transfiere la propiedad.
    
    Args:
        game: Instancia de Game
        player: Jugador que ejecuta el evento
        extra_data: {"set_index": int, "target_player_id": int}
    
    Raises:
        GameError: Si no hay sets, índice inválido, o si intentas robarte a vos mismo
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
    
    # Importar helpers de steal
    from app.services.helpers.steal.steal_utils import transfer_set_ownership
    from app.services.helpers.steal.effects.steal_effects import apply_another_victim_effect, register_visible_card

    # Transferir propiedad usando helper
    transfer_set_ownership(game, set_index, player, target_player)

    # Remover y descartar carta usando helper
    # Preferir la mano pasada por el orquestador (evita lazy-load de relaciones)
    if hand is None:
        # Cargar la mano del jugador de forma explícita (async) para evitar lazy-loading
        result = await session.execute(
            select(Hand).where(Hand.player_id == player.id, Hand.game_id == game.id)
        )
        hand = result.scalars().first()

    if hand:
        apply_another_victim_effect(game, hand, player)

    # Registrar carta visible en la mesa
    register_visible_card(game, player)

    return {
        "set_stolen": True,
        "set_index": set_index,
        "stolen_from": target_player_id,
        "stolen_from_name": target_player.name,
        "set_type": target_set.get("type", "unknown")
    }
