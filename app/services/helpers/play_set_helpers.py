from datetime import datetime
from typing import List, Tuple

from app.utils.sqlalchemy_safe import safe_flag_modified
from app.utils.set_utils import create_set_entry, classify_cards, check_requirements, JOKER
from app.services.exceptions import GameError
from app.services.helpers.validation.validation_helpers import validate_play_set_request
from app.services.helpers.effects.card_effects import effect_ariadne
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand
from app.utils.websockets_manager import manager
from app.schemas.schemas import PlaySetResponse
from app.services.helpers.play.play_set_utils import set_cartas_por_levantar, add_table_card, add_cards_to_own_set
from app.schemas.card_schema import DrawFromDeckRequest
from app.schemas.schemas import TakeDraftCardRequest
from app.services.card_service import draw_from_deck




def apply_new_set(game, hand, player, card_ids, first_type):
    set_entry = create_set_entry(player.id, player.name, card_ids, first_type)
    for c in card_ids:
        try:
            hand.cards.remove(c)
        except ValueError:
            pass
    safe_flag_modified(hand, "cards")
    safe_flag_modified(game, "discard_pile")
    if not hasattr(game, 'played_sets') or game.played_sets is None:
        game.played_sets = []
        safe_flag_modified(game, "played_sets")
    set_entry['created_at'] = datetime.utcnow().isoformat() + "Z"
    game.played_sets.append(set_entry)
    safe_flag_modified(game, "played_sets")
    try:
        add_table_card(game, action="played_set", player=player, set_index=len(game.played_sets) - 1)
    except Exception:
        pass
    return set_entry


def process_new_set(game, hand, player, request, first_type):
    """Procesa la creación de un nuevo set: valida requisitos, aplica set y repone mano."""
    try:
        check_requirements(first_type, *classify_cards(request.card_ids, joker=JOKER))
    except ValueError as e:
        raise GameError(str(e), code=400)

    apply_new_set(game, hand, player, request.card_ids, first_type)

    needed = 6 - len(hand.cards)
    if needed > 0:
        try:
            set_cartas_por_levantar(game, player.id, needed)
        except Exception:
            pass
    game.turn_phase = "discard_and_end_turn"


def process_add_to_own_set(game, hand, target_set, request_card_ids, draw_source=None, draft_index=None):
    add_cards_to_own_set(game, hand, target_set, request_card_ids)
    needed = 6 - len(hand.cards)
    if needed > 0:
        set_cartas_por_levantar(game, target_set.get('player_id', ''), needed)
    game.turn_phase = "discard_and_end_turn"


def process_add_ariadne(game, hand, target_set, player, draw_source=None, draft_index=None):
    effect_ariadne(game, hand, target_set, player)
    if 'Another Victim' in hand.cards:
        hand.cards.remove('Another Victim')
        safe_flag_modified(hand, "cards")
    add_table_card(game, action=None, player=player, card="Another Victim")
    needed = 6 - len(hand.cards)
    if needed > 0:
        set_cartas_por_levantar(game, player.id, needed)
    game.turn_phase = "discard_and_end_turn"


async def process_existing_set(game, hand, player, request, non_jokers, jokers, target_idx, session) -> dict:
    """
    Procesa la adición a un set existente (propio o de otro jugador - Ariadne).
    Retorna un diccionario con información para el broadcast, p.ej. action y cards.
    """
    if not hasattr(game, 'played_sets') or not game.played_sets:
        raise GameError("No hay sets en la mesa para añadir", code=409, data={"played_sets": game.played_sets or []})
    if target_idx < 0 or target_idx >= len(game.played_sets):
        raise GameError("Índice de set objetivo inválido", code=409, data={"played_sets": game.played_sets})

    target_set = game.played_sets[target_idx]
    target_owner = target_set.get('player_id')
    target_type = target_set.get('type')

    if jokers:
        raise GameError("No se pueden añadir comodines a sets existentes", code=400)

    # Añadir a set propio
    if target_owner == player.id:
        valid_types = [target_type]
        if target_type == "Tommy Beresford":
            valid_types.append("Tuppence Beresford")
        if target_type == "Tuppence Beresford":
            valid_types.append("Tommy Beresford")
        if any(c not in valid_types for c in non_jokers):
            raise GameError("Solo puedes añadir detectives originales del mismo tipo (o Tommy/Tuppence entre sí) a tu set", code=400)

        add_cards_to_own_set(game, hand, target_set, request.card_ids)
        # Reponer mano según la preferencia del jugador (si se indicó)
        needed = 6 - len(hand.cards)
        if needed > 0 and (getattr(request, 'draw_source', None) is not None or getattr(request, 'draft_index', None) is not None):
            await replenish_hand_async(game.id, player.id, session, needed, preferred_source=getattr(request, 'draw_source', None), draft_indexes=getattr(request, 'draft_index', None))
        # Después de añadir a un set propio, el jugador debe pasar a la fase de descarte y poder terminar el turno
        game.turn_phase = "discard_and_end_turn"
        action = "add_to_own_set"
        cards = request.card_ids

    else:
        # Añadir a set de otro jugador (solo Ariadne Oliver)
        ARIADNE = "Ariadne Oliver"
        if len(request.card_ids) != 1 or non_jokers[0] != ARIADNE:
            raise GameError("Solo puedes añadir una carta 'Ariadne Oliver' a un set de otro jugador", code=400)
        detective_types = [
            "Hercule Poirot", "Miss Marple", "Mr Satterthwaite", "Parker Pyne",
            "Lady Eileen 'Bundle' Brent", "Tommy Beresford", "Tuppence Beresford"
        ]
        if target_type not in detective_types:
            raise GameError("Solo puedes añadir Ariadne Oliver a sets de detectives", code=400)

        effect_ariadne(game, hand, target_set, player)
        # Reponer mano según la preferencia del jugador (si se indicó)
        needed = 6 - len(hand.cards)
        if needed > 0 and (getattr(request, 'draw_source', None) is not None or getattr(request, 'draft_index', None) is not None):
            await replenish_hand_async(game.id, player.id, session, needed, preferred_source=getattr(request, 'draw_source', None), draft_indexes=getattr(request, 'draft_index', None))
        # Si el llamador no solicitó una fuente de robo explícita, permitir que el
        # jugador robe manualmente estableciendo cartas_por_levantar para que pueda
        # llamar a /deck/draw después. Esto refleja el comportamiento de nuevos sets.
        try:
            if needed > 0:
                if not hasattr(game, "cartas_por_levantar") or game.cartas_por_levantar is None:
                    game.cartas_por_levantar = {}
                set_cartas_por_levantar(game, player.id, needed)
        except Exception:
            pass
        # Después de añadir Ariadne a otro jugador, el turno también debe pasar a la fase de descarte
        game.turn_phase = "discard_and_end_turn"
        action = "add_ariadne_to_other"
        cards = [ARIADNE]

    return {"action": action, "cards": cards, "target_set_index": target_idx, "set_type": target_type}


async def replenish_hand_async(game_id, player_id, session, needed, preferred_source=None, draft_indexes=None):
    """
    Orquesta el flujo de reponer la mano usando los servicios existentes.
    Llama a draw_from_deck y take_card_from_draft_logic según preferencia.
    """
    from app.services.game_service import take_card_from_draft_logic
    drawn = []
    draft_idx_list = []
    if isinstance(draft_indexes, int):
        draft_idx_list = [draft_indexes]
    elif isinstance(draft_indexes, list):
        draft_idx_list = draft_indexes.copy()

    # Caso: preferencia explícita de fuentes (lista)
    if isinstance(preferred_source, list):
        for src in preferred_source:
            if len(drawn) >= needed:
                break
            if src == 'deck':
                req = DrawFromDeckRequest(player_id=player_id)
                resp = await draw_from_deck(game_id, req, session)
                drawn.append(resp.added_card)
            elif src == 'draft':
                idx = draft_idx_list.pop(0) if draft_idx_list else 0
                req = TakeDraftCardRequest(game_id=game_id, player_id=player_id, draft_index=idx)
                resp = await take_card_from_draft_logic(req, session)
                drawn.append(resp.taken_card)
    # Caso: solo mazo
    elif preferred_source == 'deck' or preferred_source is None:
        for _ in range(needed):
            req = DrawFromDeckRequest(player_id=player_id)
            resp = await draw_from_deck(game_id, req, session)
            drawn.append(resp.added_card)
    # Caso: solo draft
    elif preferred_source == 'draft':
        for i in range(needed):
            idx = draft_idx_list.pop(0) if draft_idx_list else 0
            req = TakeDraftCardRequest(game_id=game_id, player_id=player_id, draft_index=idx)
            resp = await take_card_from_draft_logic(req, session)
            drawn.append(resp.taken_card)

    return drawn


async def orchestrate_play_set(session, request) -> PlaySetResponse:
    """Carga datos, delega validaciones/acciones a los helpers, realiza commits/refresh y broadcast.
    Retorna un instancia de PlaySetResponse lista para devolver desde el servicio.
    """
    # Cargar partida, jugador y mano
    result = await session.execute(select(Game).options(selectinload(Game.players)).where(Game.id == request.game_id))
    game = result.scalars().first()
    player = await session.get(Player, request.player_id)
    result_hand = await session.execute(select(Hand).where(Hand.player_id == request.player_id, Hand.game_id == request.game_id))
    hand = result_hand.scalars().first()

    try:
        non_jokers, jokers, first_type, target_idx = validate_play_set_request(game, player, hand, request)

        if target_idx is None:
            # nuevo set
            process_new_set(game, hand, player, request, first_type)
            try:
                # Asegurar que cualquier cambio en turn_phase sea detectado
                try:
                    safe_flag_modified(game, "turn_phase")
                except Exception:
                    pass
                await session.commit()
                await session.refresh(hand)
                await session.refresh(game)
            except Exception:
                await session.rollback()
                raise

            await manager.broadcast(request.game_id, {
                "event": "set_played",
                "game_id": request.game_id,
                "player_id": player.id,
                "player_name": player.name,
                "cards": request.card_ids,
                "set_type": first_type,
                "action": "new_set"
            })

            return PlaySetResponse(success=True, message="Set jugado correctamente", player_hand=hand.cards, played_sets=game.played_sets)

        # añadir a set existente
        result_info = await process_existing_set(game, hand, player, request, non_jokers, jokers, target_idx, session)
        try:
            # Asegurar persistencia de cambios en la fase
            try:
                safe_flag_modified(game, "turn_phase")
            except Exception:
                pass
            await session.commit()
            await session.refresh(hand)
            await session.refresh(game)
        except Exception:
            await session.rollback()
            raise

        action = result_info.get("action")
        if action == "add_to_own_set":
            await manager.broadcast(request.game_id, {
                "event": "set_added_to",
                "game_id": request.game_id,
                "player_id": player.id,
                "player_name": player.name,
                "target_set_index": result_info.get("target_set_index"),
                "cards": result_info.get("cards"),
                "action": action
            })
            return PlaySetResponse(success=True, message="Cartas añadidas a tu set", player_hand=hand.cards, played_sets=game.played_sets)

        if action == "add_ariadne_to_other":
            await manager.broadcast(request.game_id, {
                "event": "set_added_by_ariadne",
                "game_id": request.game_id,
                "player_id": player.id,
                "player_name": player.name,
                "target_set_index": result_info.get("target_set_index"),
                "cards": result_info.get("cards"),
                "action": action
            })
            return PlaySetResponse(success=True, message="Ariadne añadida al set", player_hand=hand.cards, played_sets=game.played_sets)

        raise GameError("Operación de añadir a set no permitida", code=400)
    except GameError:
        await session.rollback()
        raise
    except Exception as exc:
        await session.rollback()
        raise GameError("Error al procesar jugada de set (orquestador)", code=500) from exc
