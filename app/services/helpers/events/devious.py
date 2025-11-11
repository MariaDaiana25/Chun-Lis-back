from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand

from app.services.exceptions import GameError
from app.utils.sqlalchemy_safe import safe_flag_modified
from app.utils.websockets_manager import manager
from app.schemas.card_schema import (
    SocialFauxPasRequest, 
    SocialFauxPasResponse,
    RevealSecretFromSocialFauxPasRequest,
    RevealSecretFromSocialFauxPasResponse
)


def _get_card_name(raw_card: object) -> str | None:
    """Normaliza y devuelve el nombre de la carta desde distintos formatos.

    Soporta:
    - string (nombre directamente)
    - dict (keys: 'name', 'card_name', 'card_type')
    - objetos con atributos 'name', 'card_name' o 'card_type'
    """
    if isinstance(raw_card, str):
        return raw_card
    if isinstance(raw_card, dict):
        return raw_card.get('name') or raw_card.get('card_name') or raw_card.get('card_type')
    return getattr(raw_card, 'name', None) or getattr(raw_card, 'card_name', None) or getattr(raw_card, 'card_type', None)


async def _notify_blackmailed(game_id: str, sender, receiver, card_name: str) -> None:
    """Envía un broadcast cuando una carta 'Blackmailed' es enviada entre jugadores.

    sender/receiver pueden ser dicts o objetos ORM; se extrae el id de forma segura.
    """
    sender_id = sender['id'] if isinstance(sender, dict) else getattr(sender, 'id', None)
    receiver_id = receiver['id'] if isinstance(receiver, dict) else getattr(receiver, 'id', None)
    _msg = {
        "type": "blackmailed_sent",
        "from_player_id": sender_id,
        "to_player_id": receiver_id,
        "card": card_name
    }
    try:
        await manager.broadcast(game_id, _msg)
    except Exception:
        # No queremos que falle el intercambio por un problema de WS
        return
    
async def _notify_social_faux_pas(game_id: str, sender, receiver, revealed_card: str) -> None:
    """Envía un broadcast cuando una carta 'Social Faux Pas' es jugada."""
    sender_id = sender['id'] if isinstance(sender, dict) else getattr(sender, 'id', None)
    receiver_id = receiver['id'] if isinstance(receiver, dict) else getattr(receiver, 'id', None)
    msg = {
        "type": "social_faux_pas_played",
        "from_player_id": sender_id,
        "to_player_id": receiver_id,
        "revealed_card": revealed_card,
    }
    try:
        await manager.broadcast(game_id, msg)
    except Exception:
        # No queremos que falle la partida si el broadcast da error
        return
    
async def play_social_faux_pas_logic(request, session: AsyncSession) -> SocialFauxPasResponse:
    """
    Maneja la lógica de jugar la carta 'Social Faux Pas'.
    """
    result = await session.execute(select(Game).where(Game.id == request.game_id))
    game = result.scalars().first()

    if not game:
        raise GameError(f"Partida con ID {request.game_id} no encontrada", code=404)

    # Obtener jugadores
    player = await session.get(Player, request.player_id)
    target = await session.get(Player, request.target_id)

    if not player:
        raise GameError(f"Jugador con ID {request.player_id} no encontrado", code=404)
    if not target:
        raise GameError(f"Jugador (target) con ID {request.target_id} no encontrado", code=404)

    # Validar que no sea contra sí mismo
    if player.id == target.id:
        raise GameError("No puedes realizar una acción contra ti", code=400)

    # Validar turno
    if not game.turn_order or game.turn_order[game.current_turn_index] != player.name:
        raise GameError("No tienes el turno", code=403)

    # Validar secretos del objetivo
    secretos_objetivo = game.secretos_por_jugador.get(str(target.id), [])
    if not secretos_objetivo:
        raise GameError("El jugador no tiene más cartas para revelar", code=400)

    # Simular revelación: por simplicidad, se revela la primera
    revealed_card = secretos_objetivo.pop(0)

    # Guardar cambios
    game.secretos_por_jugador[str(target.id)] = secretos_objetivo
    await session.commit()

    # Notificar por WS (opcional)
    await _notify_social_faux_pas(game.id, player, target, _get_card_name(revealed_card))

    return SocialFauxPasResponse(
        success=True,
        player_id=player.id,
        target_id=target.id,
        revealed_card_id=_get_card_name(revealed_card)
    )


async def reveal_secret_from_social_faux_pas_logic(
    request: RevealSecretFromSocialFauxPasRequest, 
    session: AsyncSession
) -> RevealSecretFromSocialFauxPasResponse:
    """
    Maneja la revelación de un secreto cuando el jugador recibe 'Social Faux Pas'
    mediante Card Trade o Dead Card Folly.
    """
    result = await session.execute(select(Game).where(Game.id == request.game_id))
    game = result.scalars().first()

    if not game:
        raise GameError(f"Partida con ID {request.game_id} no encontrada", code=404)

    # Obtener jugador
    player = await session.get(Player, request.player_id)
    if not player:
        raise GameError(f"Jugador con ID {request.player_id} no encontrado", code=404)

    # Validar que el jugador tenga secretos
    player_key = str(player.id)
    secretos_jugador = game.secretos_por_jugador.get(player_key, [])
    if not secretos_jugador:
        raise GameError("El jugador no tiene secretos para revelar", code=400)

    # Validar índice del secreto
    if request.secret_index < 0 or request.secret_index >= len(secretos_jugador):
        raise GameError("Índice de secreto inválido", code=400)

    # Verificar que el secreto no esté ya revelado
    revealed_indexes = player.revealed_secret_indexes.get(player_key, [])
    if request.secret_index in revealed_indexes:
        raise GameError("Este secreto ya está revelado", code=400)

    # Revelar el secreto
    revealed_secret = secretos_jugador[request.secret_index]
    revealed_indexes.append(request.secret_index)
    player.revealed_secret_indexes[player_key] = revealed_indexes
    safe_flag_modified(player, "revealed_secret_indexes")

    # Verificar si entra en desgracia social
    entered_social_disgrace = False
    if len(revealed_indexes) == len(secretos_jugador) and len(secretos_jugador) > 0:
        player.is_in_social_disgrace = True
        entered_social_disgrace = True
        
        # Broadcast evento de desgracia social
        await manager.broadcast(game.id, {
            "event": "social_disgrace_entered",
            "player_id": player.id,
            "player_name": player.name,
            "game_id": game.id,
            "message": f"{player.name} ha entrado en desgracia social",
            "secret": "Social Disgrace",
            "isSocialDisgrace": True
        })

    await session.commit()

    # Broadcast del secreto revelado
    await manager.broadcast(game.id, {
        "event": "secret_revealed",
        "player_id": player.id,
        "player_name": player.name,
        "secret": revealed_secret,
        "secret_index": request.secret_index,
        "source": "Social Faux Pas",
        "message": f"{player.name} reveló un secreto debido a 'Social Faux Pas'"
    })

    return RevealSecretFromSocialFauxPasResponse(
        success=True,
        player_id=player.id,
        revealed_secret=revealed_secret,
        entered_social_disgrace=entered_social_disgrace
    )