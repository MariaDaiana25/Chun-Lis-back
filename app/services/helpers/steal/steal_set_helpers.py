from datetime import datetime
from typing import List

from app.utils.sqlalchemy_safe import safe_flag_modified
from app.services.helpers.play.play_set_utils import set_cartas_por_levantar
from app.services.helpers.steal.steal_set_utils import transfer_set_ownership
from app.services.helpers.validation.validation_helpers import validate_steal_request
from app.services.helpers.effects.card_effects import effect_another_victim_steal_action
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


async def perform_steal(game, hand, player, target_player, set_index, preferred_source: list | str | None = None, draft_index: int | list[int] | None = None, session=None) -> dict:
    """
    Orquesta el robo de set: delega la transferencia de propiedad, aplica efecto especial,
    repone mano si corresponde y registra la carta visible en la mesa.
    """
    # Transferir propiedad y actualizar metadatos del set robado
    transfer_set_ownership(game, set_index, player, target_player)

    # Aplicar efecto especial (remover 'Another Victim' de la mano, etc.)
    effect_another_victim_steal_action(game, hand, player)

    # Rellenar mano hasta 6 SOLO si el request explícitamente indicó una preferencia
    needed = 6 - len(hand.cards)
    drawn = []
    if needed > 0 and (preferred_source is not None or draft_index is not None) and session is not None:
        from app.services.helpers.play.play_set_helpers import replenish_hand_async
        drawn = await replenish_hand_async(game.id, player.id, session, needed, preferred_source=preferred_source, draft_indexes=draft_index)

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
    game.table_cards.append(table_entry)
    safe_flag_modified(game, "table_cards")

    # Si no se repuso la mano automáticamente, dejar cartas_por_levantar para que el jugador elija
    try:
        needed = 6 - len(hand.cards)
        if needed > 0:
            set_cartas_por_levantar(game, player.id, needed)
    except Exception:
        pass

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
        info = await perform_steal(game, hand, player, target_player, request.set_index, preferred_source=getattr(request, 'draw_source', None), draft_index=getattr(request, 'draft_index', None), session=session)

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
