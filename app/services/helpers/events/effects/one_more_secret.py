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
    
    Toma un secreto revelado de CUALQUIER jugador y lo añade (oculto) a otro jugador.
    Puede remover desgracia social si el jugador origen queda con secretos sin revelar.
    
    Raises:
        GameError: Si el secreto no está revelado o el jugador no existe
    """
    
    # Buscar el secreto revelado en TODOS los jugadores
    source_player_id = extra_data.get("source_player_id")
    secret_index = extra_data.get("secret_index")
    target_player_id = extra_data.get("target_player_id")

    if source_player_id is None:
        raise GameError("Debes especificar 'source_player_id' en extra_data", code=400)
    if secret_index is None:
        raise GameError("Debes especificar 'secret_index' en extra_data", code=400)
    if target_player_id is None:
        raise GameError("Debes especificar 'target_player_id' en extra_data", code=400)

    # Cargar jugador origen y destino
    source_player = await session.get(Player, source_player_id)
    if not source_player or source_player.game_id != game.id:
        raise GameError("Jugador origen no encontrado en la partida", code=404)
    target_player = await session.get(Player, target_player_id)
    if not target_player or target_player.game_id != game.id:
        raise GameError("Jugador objetivo no encontrado en la partida", code=404)

    source_player_key = str(source_player_id)
    target_player_key = str(target_player_id)

    # Validar que el índice corresponde a un secreto revelado del jugador origen
    revealed_indexes = source_player.revealed_secret_indexes.get(source_player_key, [])
    if secret_index not in revealed_indexes:
        raise GameError("El índice de secreto no corresponde a un secreto revelado del jugador origen", code=400)

    # Remover el secreto del jugador origen
    source_secrets = game.secretos_por_jugador.get(source_player_key, [])
    if secret_index >= len(source_secrets):
        raise GameError("El índice de secreto está fuera de rango", code=400)
    removed_secret = source_secrets.pop(secret_index)

    # Actualizar los índices revelados del jugador origen (todos los índices >= secret_index deben decrementarse)
    updated_revealed = []
    for idx in revealed_indexes:
        if idx == secret_index:
            continue  # Este índice se elimina
        elif idx > secret_index:
            updated_revealed.append(idx - 1)  # Decrementar índices mayores
        else:
            updated_revealed.append(idx)
    source_player.revealed_secret_indexes[source_player_key] = updated_revealed
    safe_flag_modified(source_player, "revealed_secret_indexes")
    safe_flag_modified(game, "secretos_por_jugador")

    # Añadir el secreto (oculto) al jugador objetivo
    if target_player_key not in game.secretos_por_jugador:
        game.secretos_por_jugador[target_player_key] = []
    game.secretos_por_jugador[target_player_key].append(removed_secret)
    safe_flag_modified(game, "secretos_por_jugador")

    # Verificar si se remueve desgracia social del jugador origen
    social_disgrace_removed_source = False
    if source_player.is_in_social_disgrace:
        remaining_revealed = len(source_player.revealed_secret_indexes.get(source_player_key, []))
        total_secrets = len(game.secretos_por_jugador.get(source_player_key, []))
        if total_secrets == 0 or remaining_revealed < total_secrets:
            source_player.is_in_social_disgrace = False
            social_disgrace_removed_source = True
            # Broadcast del evento de salida de desgracia social
            from app.utils.websockets_manager import manager
            await manager.broadcast(game.id, {
                "event": "removed_social_disgrace",
                "player_id": source_player.id,
                "player_name": source_player.name,
                "game_id": game.id,
                "message": f"{source_player.name} ya no está en desgracia social"
            })

    # Verificar si se remueve desgracia social del jugador destino
    social_disgrace_removed_target = False
    if target_player.is_in_social_disgrace:
        target_revealed = len(target_player.revealed_secret_indexes.get(target_player_key, []))
        target_total = len(game.secretos_por_jugador.get(target_player_key, []))
        if target_revealed < target_total:
            target_player.is_in_social_disgrace = False
            social_disgrace_removed_target = True
            # Broadcast del evento de salida de desgracia social
            from app.utils.websockets_manager import manager
            await manager.broadcast(game.id, {
                "event": "removed_social_disgrace",
                "player_id": target_player.id,
                "player_name": target_player.name,
                "game_id": game.id,
                "message": f"{target_player.name} ya no está en desgracia social"
            })

    return {
        "removed_secret": removed_secret,
        "from_player_id": source_player_id,
        "from_player_name": source_player.name,
        "to_player_id": target_player_id,
        "to_player_name": target_player.name,
        "social_disgrace_removed_source": social_disgrace_removed_source,
        "social_disgrace_removed_target": social_disgrace_removed_target,
        "remaining_unrevealed_secrets_source": len(game.secretos_por_jugador.get(source_player_key, [])) - len(source_player.revealed_secret_indexes.get(source_player_key, [])),
        "remaining_unrevealed_secrets_target": len(game.secretos_por_jugador.get(target_player_key, [])) - len(target_player.revealed_secret_indexes.get(target_player_key, []))
    }
