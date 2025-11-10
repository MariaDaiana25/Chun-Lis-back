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
    
    # Buscar el secreto revelado en TODOS los jugadores
    source_player = None
    source_player_key = None
    secret_index = None
    
    for player_key_str, player_secrets in game.secretos_por_jugador.items():
        # Obtener el jugador
        player_id = int(player_key_str)
        player = await session.get(Player, player_id)
        
        if not player or not hasattr(player, 'revealed_secret_indexes'):
            continue
        
        revealed_indexes = player.revealed_secret_indexes.get(player_key_str, [])
        
        # Buscar si este jugador tiene el secreto revelado
        for idx in revealed_indexes:
            if idx < len(player_secrets) and player_secrets[idx] == secret_card:
                source_player = player
                source_player_key = player_key_str
                secret_index = idx
                break
        
        if source_player:
            break
    
    if not source_player or secret_index is None:
        raise GameError(
            f"El secreto '{secret_card}' no está revelado en ningún jugador",
            code=400
        )
    
    # Remover el secreto del jugador origen
    source_secrets = game.secretos_por_jugador[source_player_key]
    removed_secret = source_secrets.pop(secret_index)
    
    # Actualizar los índices revelados del jugador origen (todos los índices >= secret_index deben decrementarse)
    updated_revealed = []
    for idx in source_player.revealed_secret_indexes.get(source_player_key, []):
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
    target_player_key = str(target_player_id)
    if target_player_key not in game.secretos_por_jugador:
        game.secretos_por_jugador[target_player_key] = []
    
    game.secretos_por_jugador[target_player_key].append(removed_secret)
    safe_flag_modified(game, "secretos_por_jugador")
    
    # Verificar si se remueve desgracia social del jugador origen
    social_disgrace_removed_source = False
    if source_player.is_in_social_disgrace:
        # Si ahora tiene secretos sin revelar, ya no está en desgracia
        remaining_revealed = len(source_player.revealed_secret_indexes.get(source_player_key, []))
        total_secrets = len(game.secretos_por_jugador.get(source_player_key, []))
        # Sale de desgracia si: (1) no tiene secretos, o (2) tiene secretos sin revelar
        if total_secrets == 0 or remaining_revealed < total_secrets:
            source_player.is_in_social_disgrace = False
            social_disgrace_removed_source = True
    
    # Verificar si se remueve desgracia social del jugador destino
    social_disgrace_removed_target = False
    if target_player.is_in_social_disgrace:
        # Al añadir un secreto oculto, ahora tiene al menos un secreto sin revelar
        target_revealed = len(target_player.revealed_secret_indexes.get(target_player_key, []))
        target_total = len(game.secretos_por_jugador.get(target_player_key, []))
        if target_revealed < target_total:  # Tiene al menos un secreto sin revelar
            target_player.is_in_social_disgrace = False
            social_disgrace_removed_target = True
    
    return {
        "secret_card": secret_card,
        "source_player_id": source_player.id,
        "source_player_name": source_player.name,
        "target_player_id": target_player_id,
        "target_player_name": target_player.name,
        "social_disgrace_removed_source": social_disgrace_removed_source,
        "social_disgrace_removed_target": social_disgrace_removed_target,
        "remaining_source_secrets": len(game.secretos_por_jugador.get(source_player_key, []))
    }
