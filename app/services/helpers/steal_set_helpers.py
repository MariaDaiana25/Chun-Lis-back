from datetime import datetime
from typing import List

from app.utils.sqlalchemy_safe import safe_flag_modified
from app.services.helpers.play_set_helpers import replenish_hand, set_cartas_por_levantar
from app.services.exceptions import GameError
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand
from app.utils.websockets_manager import manager
from app.schemas.schemas import StealSetResponse
from typing import Any
import traceback
import sys


def validate_steal_request(game, player, hand, request, target_player) -> None:
    """Valida las precondiciones para robar un set. Lanza GameError si falla."""
    if not game:
        raise GameError("Partida no encontrada", code=404)
    if not game.started:
        raise GameError("La partida no ha comenzado", code=400)
    if not player or player.game_id != getattr(game, 'id', None):
        raise GameError("Jugador no está en la partida", code=404)
    if hasattr(game, 'turn_order') and hasattr(game, 'current_turn_index'):
        current_player_name = game.turn_order[game.current_turn_index]
        if player.name != current_player_name:
            raise GameError(f"No es tu turno para jugar 'Another Victim' (turno actual: {current_player_name})", code=403)
        current_phase = getattr(game, 'turn_phase', None)
        if current_phase != "main_action":
            raise GameError(f"La carta 'Another Victim' debe jugarse durante tu acción principal (fase actual: {current_phase})", code=400)
    if not hand or 'Another Victim' not in hand.cards:
        raise GameError("Debes jugar la carta 'Another Victim' para robar un set", code=400)
    if not target_player or target_player.game_id != getattr(game, 'id', None):
        raise GameError("Jugador objetivo no está en la partida", code=404)
    if player.id == target_player.id:
        raise GameError("No puedes robarte a ti mismo", code=400)
    if not hasattr(game, 'played_sets') or not game.played_sets:
        raise GameError("No hay sets jugados en la partida", code=409)
    if request.set_index < 0 or request.set_index >= len(game.played_sets):
        raise GameError("Índice de set inválido", code=409, data={"played_sets": game.played_sets})
    target_set = game.played_sets[request.set_index]
    if target_set.get('player_id') != target_player.id:
        raise GameError("El set no pertenece al jugador objetivo", code=400)


def perform_steal(game, hand, player, target_player, set_index, preferred_source: list | str | None = None, draft_index: int | list[int] | None = None) -> dict:
    """
    Realiza la lógica de robar un set: cambia la propiedad del set, marca metadatos,
    remueve 'Another Victim' de la mano, rellena la mano desde el deck y registra
    la carta visible en `game.table_cards`.
    Retorna un dict con la información mínima (p. ej. cartas robadas).
    """
    target_set = game.played_sets[set_index]

    original_owner = target_player.name if getattr(target_player, 'name', None) else target_set.get('player_name')
    target_set['player_id'] = player.id
    target_set['player_name'] = player.name
    target_set['stolen_from'] = target_player.id
    target_set['stolen_from_name'] = original_owner
    target_set['stolen_at'] = datetime.utcnow().isoformat() + "Z"
    target_set['stolen'] = True
    target_set['usable_from_turn'] = game.current_turn_index if hasattr(game, 'current_turn_index') else None
    safe_flag_modified(game, "played_sets")

    # Quitar 'Another Victim' de la mano
    try:
        hand.cards.remove('Another Victim')
    except ValueError:
        pass
    safe_flag_modified(hand, "cards")

    # Rellenar mano hasta 6 SOLO si el request explícitamente indicó una preferencia
    # (draw_source o draft_index). Si no se indicó, no se auto-repone: el jugador
    # elige de donde quiere reponer (mazo regular o del draft)
    needed = 6 - len(hand.cards)
    drawn = []
    if needed > 0 and (preferred_source is not None or draft_index is not None):

        drawn = replenish_hand(game, hand, needed, preferred_source=preferred_source, draft_indexes=draft_index)

    # Registrar carta visible en la mesa (table_cards)
    if not hasattr(game, 'table_cards') or game.table_cards is None:
        game.table_cards = []
        safe_flag_modified(game, "table_cards")


    table_entry = {
        "card": "Another Victim",
        "player_id": player.id,
        "player_name": player.name,
        "played_at": datetime.utcnow().isoformat() + "Z"
    }

    try:
        needed = 6 - len(hand.cards)
        if needed > 0:
            set_cartas_por_levantar(game, player.id, needed)
    except Exception:
        pass

    game.table_cards.append(table_entry)
    safe_flag_modified(game, "table_cards")

    # Cambiar fase
    game.turn_phase = "discard_and_end_turn"

    return {"drawn": drawn}


async def orchestrate_steal_set(session: Any, game_id: str, request) -> StealSetResponse:
    """Orquesta la operación de robar set: carga entidades, valida, ejecuta el robo,
    persiste, refresca y hace broadcast. Retorna un StealSetResponse listo para devolver.
    """
    result = await session.execute(select(Game).options(selectinload(Game.players)).where(Game.id == game_id))
    game = result.scalars().first()
    player = await session.get(Player, request.player_id)
    target_player = await session.get(Player, request.target_player_id)

    # Cargar la mano SOLO si player fue encontrado para evitar AttributeError
    hand = None
    if player is not None:
        result_hand = await session.execute(select(Hand).where(Hand.player_id == player.id, Hand.game_id == game_id))
        hand = result_hand.scalars().first()

    try:
        validate_steal_request(game, player, hand, request, target_player)
        info = perform_steal(game, hand, player, target_player, request.set_index, preferred_source=getattr(request, 'draw_source', None), draft_index=getattr(request, 'draft_index', None))

        try:
            await session.commit()
            await session.refresh(game)
            await session.refresh(hand)
        except Exception:
            await session.rollback()
            raise

        player_hand = [str(card) for card in hand.cards] if hand else []
        original_owner = target_player.name if getattr(target_player, 'name', None) else game.played_sets[request.set_index].get('player_name')

        await manager.broadcast(game_id, {
            "event": "set_stolen",
            "game_id": game_id,
            "player_id": player.id,
            "player_name": player.name,
            "target_player_id": target_player.id,
            "target_player_name": original_owner,
            "set_index": request.set_index,
            "table_cards": game.table_cards,
            "action": "set_stolen"
        })

        return StealSetResponse(
            success=True,
            message=f"Set robado exitosamente de {original_owner}. El set ahora te pertenece.",
            played_sets=game.played_sets,
            player_hand=player_hand
        )
    except GameError:
        await session.rollback()
        raise
    except Exception as exc:
        await session.rollback()

        tb = traceback.format_exc()
        print("[orchestrate_steal_set] Exception:\n", tb, file=sys.stderr)

        raise GameError(f"Error al orquestar robo de set: {exc.__class__.__name__}: {str(exc)}", code=500) from exc
