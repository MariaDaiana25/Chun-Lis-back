"""
Efecto de carta: And then there was one more...

Regla:
"Choose one revealed secret card and add it, face-down, to any player's secrets,
including your own. This may remove social disgrace."
"""
from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.game_model import Game
from app.models.player_model import Player
from app.services.exceptions import GameError
from app.utils.sqlalchemy_safe import safe_flag_modified


async def effect_and_then_there_was_one_more(
    game: Game,
    extra_data: dict[str, Any],
    session: AsyncSession
) -> dict[str, Any]:
    """
    And Then There Was One More effect.
    
    Mueve un secreto revelado de vuelta a los secretos ocultos de un jugador.
    Puede remover desgracia social si el jugador queda con secretos sin revelar.
    
    Raises:
        GameError: Si el secreto no está revelado o el jugador no existe
    """
    secret_card = extra_data.get("secret_card")
    target_player_id = extra_data.get("target_player_id")
    
    if not secret_card:
        raise GameError("Debes especificar 'secret_card' en extra_data", code=400)
    
    if not target_player_id:
        raise GameError("Debes especificar 'target_player_id' en extra_data", code=400)
    
    # Cargar jugador objetivo
    target_player = await session.get(Player, target_player_id)
    if not target_player or target_player.game_id != game.id:
        raise GameError("Jugador objetivo no encontrado en la partida", code=404)
    
    player_key = str(target_player_id)
    
    # Validar que el jugador tenga secretos revelados (usando revealed_secret_indexes)
    if not hasattr(target_player, 'revealed_secret_indexes') or not target_player.revealed_secret_indexes:
        raise GameError("El jugador objetivo no tiene secretos revelados", code=400)
    
    revealed_indexes = target_player.revealed_secret_indexes.get(player_key, [])
    
    if not revealed_indexes:
        raise GameError("El jugador objetivo no tiene secretos revelados", code=400)
    
    # Obtener todos los secretos del jugador
    if not hasattr(game, 'secretos_por_jugador') or not game.secretos_por_jugador:
        raise GameError("No hay secretos en el juego", code=400)
    
    player_secrets = game.secretos_por_jugador.get(player_key, [])
    
    # Buscar el índice del secreto revelado que coincida con secret_card
    secret_index = None
    for idx in revealed_indexes:
        if idx < len(player_secrets) and player_secrets[idx] == secret_card:
            secret_index = idx
            break
    
    if secret_index is None:
        raise GameError(
            f"El secreto '{secret_card}' no está revelado para este jugador",
            code=400
        )
    
    # Remover el índice de revealed_secret_indexes (ya no está revelado)
    target_player.revealed_secret_indexes[player_key].remove(secret_index)
    safe_flag_modified(target_player, "revealed_secret_indexes")
    
    # Verificar si se remueve desgracia social
    social_disgrace_removed = False
    if target_player.is_in_social_disgrace:
        # Si ahora tiene secretos sin revelar, ya no está en desgracia
        remaining_revealed = len(target_player.revealed_secret_indexes.get(player_key, []))
        if remaining_revealed == 0:
            target_player.is_in_social_disgrace = False
            social_disgrace_removed = True
    
    return {
        "secret_card": secret_card,
        "target_player_id": target_player_id,
        "target_player_name": target_player.name,
        "social_disgrace_removed": social_disgrace_removed,
        "remaining_unrevealed_secrets": len(player_secrets) - len(target_player.revealed_secret_indexes.get(player_key, []))
    }
