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
    
    Args:
        game: Instancia de Game
        extra_data: {"secret_card": str, "target_player_id": int}
        session: AsyncSession
    
    Returns:
        dict con detalles del efecto
    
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
    
    # Validar que el secreto esté revelado (en revealed_secrets)
    if not hasattr(target_player, 'revealed_secrets') or not target_player.revealed_secrets:
        raise GameError("El jugador objetivo no tiene secretos revelados", code=400)
    
    player_secrets_revealed = target_player.revealed_secrets.get(str(target_player_id), [])
    
    if secret_card not in player_secrets_revealed:
        raise GameError(
            f"El secreto '{secret_card}' no está revelado para este jugador",
            code=400
        )
    
    # Remover de revealed_secrets
    player_secrets_revealed.remove(secret_card)
    target_player.revealed_secrets[str(target_player_id)] = player_secrets_revealed
    
    # Agregar boca abajo a secretos_por_jugador
    if not hasattr(game, 'secretos_por_jugador') or not game.secretos_por_jugador:
        game.secretos_por_jugador = {}
    
    if str(target_player_id) not in game.secretos_por_jugador:
        game.secretos_por_jugador[str(target_player_id)] = []
    
    game.secretos_por_jugador[str(target_player_id)].append(secret_card)
    
    # Verificar si se remueve desgracia social
    social_disgrace_removed = False
    if target_player.is_in_social_disgrace:
        # Si ahora tiene secretos sin revelar, ya no está en desgracia
        remaining_secrets = game.secretos_por_jugador.get(str(target_player_id), [])
        if len(remaining_secrets) > 0:
            target_player.is_in_social_disgrace = False
            social_disgrace_removed = True
    
    # Marcar modificaciones
    safe_flag_modified(target_player, "revealed_secrets")
    safe_flag_modified(game, "secretos_por_jugador")
    
    return {
        "secret_card": secret_card,
        "target_player_id": target_player_id,
        "target_player_name": target_player.name,
        "social_disgrace_removed": social_disgrace_removed,
        "remaining_unrevealed_secrets": len(game.secretos_por_jugador.get(str(target_player_id), []))
    }
