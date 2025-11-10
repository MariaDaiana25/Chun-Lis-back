"""
Efectos específicos de las cartas de detective.
Cada carta tiene su efecto único relacionado con revelar/ocultar secretos.
"""
from app.services.exceptions import GameError
from app.utils.sqlalchemy_safe import safe_flag_modified
from datetime import datetime


def effect_hercule_poirot(game, player_id, target_player, secret_index):
    """
    Hercule Poirot: Elige un jugador que debe revelar un secreto de TU elección.
    
    Args:
        game: Instancia del juego
        player_id: ID del jugador que juega Poirot
        target_player: Objeto Player objetivo
        secret_index: Índice del secreto a revelar (elegido por quien juega)
    
    Returns:
        dict con el secreto revelado
    """
    target_key = str(target_player.id)
    
    # Validar que el jugador tiene secretos
    if not hasattr(game, 'secretos_por_jugador') or target_key not in game.secretos_por_jugador:
        raise GameError(f"El jugador {target_player.id} no tiene secretos", code=400)
    
    secrets = game.secretos_por_jugador[target_key]
    
    # Validar índice
    if secret_index < 0 or secret_index >= len(secrets):
        raise GameError(f"Índice de secreto inválido: {secret_index}", code=400)
    
    # Revelar el secreto en el player
    if not hasattr(target_player, 'revealed_secret_indexes') or target_player.revealed_secret_indexes is None:
        target_player.revealed_secret_indexes = {}
    
    if target_key not in target_player.revealed_secret_indexes:
        target_player.revealed_secret_indexes[target_key] = []
    
    if secret_index not in target_player.revealed_secret_indexes[target_key]:
        target_player.revealed_secret_indexes[target_key].append(secret_index)
    
    safe_flag_modified(target_player, "revealed_secret_indexes")
    
    return {
        "effect": "hercule_poirot",
        "target_player_id": target_player.id,
        "secret_revealed": secrets[secret_index],
        "secret_index": secret_index
    }


def effect_miss_marple(game, player_id, target_player, secret_index):
    """
    Miss Marple: Elige un jugador que debe revelar un secreto de TU elección.
    
    (Mismo efecto que Hercule Poirot)
    """
    result = effect_hercule_poirot(game, player_id, target_player, secret_index)
    result["effect"] = "miss_marple"
    return result


def effect_mr_satterthwaite(game, player_id, target_player, secret_index, has_harley_quin=False):
    """
    Mr Satterthwaite: Elige un jugador que debe revelar un secreto de SU elección.
    Si se jugó con Harley Quin Wildcard, añades el secreto revelado boca abajo a tus secretos.
    
    Args:
        game: Instancia del juego
        player_id: ID del jugador que juega Satterthwaite
        target_player: Objeto Player objetivo
        secret_index: Índice del secreto (elegido por el jugador objetivo)
        has_harley_quin: Si el set incluye Harley Quin Wildcard
    
    Returns:
        dict con el secreto revelado y si se añadió al jugador
    """
    target_key = str(target_player.id)
    player_key = str(player_id)
    
    # Validar que el jugador tiene secretos
    if not hasattr(game, 'secretos_por_jugador') or target_key not in game.secretos_por_jugador:
        raise GameError(f"El jugador {target_player.id} no tiene secretos", code=400)
    
    secrets = game.secretos_por_jugador[target_key]
    
    # Validar índice
    if secret_index < 0 or secret_index >= len(secrets):
        raise GameError(f"Índice de secreto inválido: {secret_index}", code=400)
    
    # Revelar el secreto en el player
    if not hasattr(target_player, 'revealed_secret_indexes') or target_player.revealed_secret_indexes is None:
        target_player.revealed_secret_indexes = {}
    
    if target_key not in target_player.revealed_secret_indexes:
        target_player.revealed_secret_indexes[target_key] = []
    
    if secret_index not in target_player.revealed_secret_indexes[target_key]:
        target_player.revealed_secret_indexes[target_key].append(secret_index)
    
    safe_flag_modified(target_player, "revealed_secret_indexes")
    
    result = {
        "effect": "mr_satterthwaite",
        "target_player_id": target_player.id,
        "secret_revealed": secrets[secret_index],
        "secret_index": secret_index,
        "harley_quin_bonus": False
    }
    
    # Bonus: Si tiene Harley Quin, añadir secreto a tus secretos (boca abajo)
    if has_harley_quin:
        if player_key not in game.secretos_por_jugador:
            game.secretos_por_jugador[player_key] = []
        
        game.secretos_por_jugador[player_key].append(secrets[secret_index])
        safe_flag_modified(game, "secretos_por_jugador")
        result["harley_quin_bonus"] = True
    
    return result


async def effect_parker_pyne(game, player_id, target_player, secret_index, session):
    """
    Parker Pyne: En lugar de revelar un secreto, voltea un secreto revelado boca abajo.
    Esto puede remover la desgracia social.
    
    Args:
        game: Instancia del juego
        player_id: ID del jugador que juega Parker Pyne
        target_player: Objeto Player objetivo
        secret_index: Índice del secreto a ocultar
        session: Sesión de base de datos
    
    Returns:
        dict con el secreto ocultado y estados de desgracia social
    """
    from app.services.secret_logic import hide_secret_logic
    from app.schemas.secret_schema import HideSecretRequest
    
    target_key = str(target_player.id)
    
    # Validar que hay secretos revelados
    if not hasattr(target_player, 'revealed_secret_indexes') or target_key not in target_player.revealed_secret_indexes:
        raise GameError(f"El jugador {target_player.id} no tiene secretos revelados", code=400)
    
    # Validar que el secreto está revelado
    if secret_index not in target_player.revealed_secret_indexes[target_key]:
        raise GameError(f"El secreto {secret_index} no está revelado", code=400)
    
    # Obtener el secreto que se va a ocultar
    player_secrets = game.secretos_por_jugador.get(target_key, [])
    if secret_index >= len(player_secrets):
        raise GameError(f"Índice de secreto inválido", code=400)
    
    secret_to_hide = player_secrets[secret_index]
    
    # Usar hide_secret_logic para ocultar el secreto correctamente
    hide_request = HideSecretRequest(
        game_id=game.id,
        player_id=target_player.id,
        secret=secret_to_hide
    )
    
    hide_result = await hide_secret_logic(hide_request, session)
    
    return {
        "effect": "parker_pyne",
        "target_player_id": target_player.id,
        "secret_hidden": secret_index,
        "was_in_social_disgrace": hide_result.was_in_social_disgrace,
        "social_disgrace_removed": hide_result.social_disgrace_removed
    }


def effect_bundle_brent(game, player_id, target_player, secret_index):
    """
    Lady Eileen "Bundle" Brent: Elige un jugador que debe revelar un secreto de su elección.
    Si se cancela con "Not so fast...", el set se devuelve a la mano.
    
    Nota: La mecánica de "Not so fast" se maneja en el orchestrator.
    """
    target_key = str(target_player.id)
    
    # Validar que el jugador tiene secretos
    if not hasattr(game, 'secretos_por_jugador') or target_key not in game.secretos_por_jugador:
        raise GameError(f"El jugador {target_player.id} no tiene secretos", code=400)
    
    secrets = game.secretos_por_jugador[target_key]
    
    # Validar índice
    if secret_index < 0 or secret_index >= len(secrets):
        raise GameError(f"Índice de secreto inválido: {secret_index}", code=400)
    
    # Revelar el secreto en el player
    if not hasattr(target_player, 'revealed_secret_indexes') or target_player.revealed_secret_indexes is None:
        target_player.revealed_secret_indexes = {}
    
    if target_key not in target_player.revealed_secret_indexes:
        target_player.revealed_secret_indexes[target_key] = []
    
    if secret_index not in target_player.revealed_secret_indexes[target_key]:
        target_player.revealed_secret_indexes[target_key].append(secret_index)
    
    safe_flag_modified(target_player, "revealed_secret_indexes")
    
    return {
        "effect": "bundle_brent",
        "target_player_id": target_player.id,
        "secret_revealed": secrets[secret_index],
        "secret_index": secret_index,
        "can_be_cancelled": True
    }


def effect_tommy_beresford(game, player_id, target_player, secret_index, has_tuppence=False):
    """
    Tommy Beresford: Elige un jugador que debe revelar un secreto de su elección.
    Si Tommy y Tuppence están en el mismo set, no se puede cancelar con "Not so fast...".
    """
    target_key = str(target_player.id)
    
    # Validar que el jugador tiene secretos
    if not hasattr(game, 'secretos_por_jugador') or target_key not in game.secretos_por_jugador:
        raise GameError(f"El jugador {target_player.id} no tiene secretos", code=400)
    
    secrets = game.secretos_por_jugador[target_key]
    
    # Validar índice
    if secret_index < 0 or secret_index >= len(secrets):
        raise GameError(f"Índice de secreto inválido: {secret_index}", code=400)
    
    # Revelar el secreto en el player
    if not hasattr(target_player, 'revealed_secret_indexes') or target_player.revealed_secret_indexes is None:
        target_player.revealed_secret_indexes = {}
    
    if target_key not in target_player.revealed_secret_indexes:
        target_player.revealed_secret_indexes[target_key] = []
    
    if secret_index not in target_player.revealed_secret_indexes[target_key]:
        target_player.revealed_secret_indexes[target_key].append(secret_index)
    
    safe_flag_modified(target_player, "revealed_secret_indexes")
    
    return {
        "effect": "tommy_beresford",
        "target_player_id": target_player.id,
        "secret_revealed": secrets[secret_index],
        "secret_index": secret_index,
        "cannot_be_cancelled": has_tuppence
    }


def effect_tuppence_beresford(game, player_id, target_player, secret_index, has_tommy=False):
    """
    Tuppence Beresford: Elige un jugador que debe revelar un secreto de su elección.
    Si Tuppence y Tommy están en el mismo set, no se puede cancelar con "Not so fast...".
    """
    result = effect_tommy_beresford(game, player_id, target_player, secret_index, has_tommy)
    result["effect"] = "tuppence_beresford"
    return result


def effect_ariadne_oliver(game, hand, target_set, player, target_player, secret_index):
    """
    Ariadne Oliver: Añade a un set existente de otro jugador.
    El dueño del set debe revelar un secreto de su elección.
    
    Args:
        game: Instancia del juego
        hand: Mano del jugador
        target_set: Set objetivo
        player: Jugador que juega Ariadne
        target_player: Objeto Player dueño del set
        secret_index: Índice del secreto a revelar
    """
    
    ARIADNE = "Ariadne Oliver"
    
    # Remover Ariadne de la mano y añadirla al set
    try:
        hand.cards.remove(ARIADNE)
    except ValueError:
        pass
    
    target_set['cards'].append(ARIADNE)
    target_set['created_at'] = datetime.utcnow().isoformat() + "Z"
    safe_flag_modified(hand, "cards")
    safe_flag_modified(game, "discard_pile")
    safe_flag_modified(game, "played_sets")

    # Si el set es propio, se repite la acción del set (no se revela secreto)
    if player.id == target_player.id:
        return {
            "effect": "ariadne_oliver_repeat",
            "ariadne_added_to_set": True,
            "repetir_accion_set": True
        }
    
    # Revelar secreto del dueño del set
    target_key = str(target_player.id)
    
    if not hasattr(game, 'secretos_por_jugador') or target_key not in game.secretos_por_jugador:
        raise GameError(f"El jugador {target_player.id} no tiene secretos", code=400)
    
    secrets = game.secretos_por_jugador[target_key]
    
    if secret_index < 0 or secret_index >= len(secrets):
        raise GameError(f"Índice de secreto inválido: {secret_index}", code=400)
    
    # Revelar el secreto en el player
    if not hasattr(target_player, 'revealed_secret_indexes') or target_player.revealed_secret_indexes is None:
        target_player.revealed_secret_indexes = {}
    
    if target_key not in target_player.revealed_secret_indexes:
        target_player.revealed_secret_indexes[target_key] = []
    
    if secret_index not in target_player.revealed_secret_indexes[target_key]:
        target_player.revealed_secret_indexes[target_key].append(secret_index)
    
    safe_flag_modified(target_player, "revealed_secret_indexes")
    
    return {
        "effect": "ariadne_oliver",
        "target_player_id": target_player.id,
        "secret_revealed": secrets[secret_index],
        "secret_index": secret_index,
        "ariadne_added_to_set": True
    }


# Mapeo de cartas a sus efectos
DETECTIVE_EFFECTS = {
    "Hercule Poirot": effect_hercule_poirot,
    "Miss Marple": effect_miss_marple,
    "Mr Satterthwaite": effect_mr_satterthwaite,
    "Parker Pyne": effect_parker_pyne,
    "Lady Eileen 'Bundle' Brent": effect_bundle_brent,
    "Tommy Beresford": effect_tommy_beresford,
    "Tuppence Beresford": effect_tuppence_beresford,
    "Ariadne Oliver": effect_ariadne_oliver
}


def get_detective_effect(card_name):
    """
    Obtiene la función de efecto para una carta de detective.
    
    Args:
        card_name: Nombre de la carta
    
    Returns:
        Función de efecto o None si no tiene efecto
    """
    return DETECTIVE_EFFECTS.get(card_name)
