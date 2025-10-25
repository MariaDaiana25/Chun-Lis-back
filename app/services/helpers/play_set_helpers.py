from datetime import datetime
from typing import List, Tuple

from app.utils.sqlalchemy_safe import safe_flag_modified
from app.utils.set_utils import create_set_entry, classify_cards, check_requirements, JOKER
from app.services.exceptions import GameError
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand
from app.utils.websockets_manager import manager
from app.schemas.schemas import PlaySetResponse
from datetime import datetime


def replenish_hand(game, hand, needed: int, preferred_source: str | List[str] | None = None, draft_indexes: list[int] | int | None = None) -> List[str]:
    """
    Rellena la mano del jugador hasta la cantidad `needed`.
    preferred_source puede ser:
      - 'deck' -> solo del mazo principal
      - 'draft' -> solo del draft
      - lista como ['deck','draft','deck'] -> orden por carta: cada elemento indica de dónde
        tomar una carta (permite mezclar por ejemplo una del mazo y otra del draft)
      - None -> comportamiento por defecto: intentar del mazo principal y luego del draft.

    Modifica in-place `game.deck` / `game.draft_deck` y `hand.cards`.
    Retorna la lista de cartas robadas.
    """
    drawn: List[str] = []
    remaining_needed = needed

    draft_idx_list: list[int] = []
    if isinstance(draft_indexes, int):
        draft_idx_list = [draft_indexes]
    elif isinstance(draft_indexes, list):
        draft_idx_list = draft_indexes.copy()

    # Lógica de robo según preferred_source
    if isinstance(preferred_source, list):
        for src in preferred_source:
            if remaining_needed <= 0:
                break
            if src == 'deck':
                main = getattr(game, 'deck', []) or []
                if main:
                    drawn.append(main.pop(0))
                    game.deck = main
                    safe_flag_modified(game, "deck")
            elif src == 'draft':
                # Si hay draft_indexes, intentar tomar los índices especificados en orden
                if draft_idx_list:
                    idx = draft_idx_list.pop(0)
                    draft = getattr(game, 'draft_deck', []) or []
                    if 0 <= idx < len(draft):
                        drawn.append(draft.pop(idx))
                        game.draft_deck = draft
                        safe_flag_modified(game, "draft_deck")
                    else:
                        # Si el índice no es válido, tomar la carta superior si hay
                        if draft:
                            drawn.append(draft.pop(0))
                            game.draft_deck = draft
                            safe_flag_modified(game, "draft_deck")
                else:
                    draft = getattr(game, 'draft_deck', []) or []
                    if draft:
                        drawn.append(draft.pop(0))
                        game.draft_deck = draft
                        safe_flag_modified(game, "draft_deck")
            # Actualizar remaining_needed
            remaining_needed = needed - len(drawn)

    elif preferred_source == 'deck':
        main = getattr(game, 'deck', []) or []
        i = 0
        while i < remaining_needed and main:
            drawn.append(main.pop(0))
            i += 1
        if i > 0:
            game.deck = main
            safe_flag_modified(game, "deck")
        remaining_needed = needed - len(drawn)
    elif preferred_source == 'draft':
        # Si hay draft_indexes, intentar tomar los índices especificados en orden
        if draft_idx_list:
            i = 0
            while i < remaining_needed and draft_idx_list:
                idx = draft_idx_list.pop(0)
                draft = getattr(game, 'draft_deck', []) or []
                if 0 <= idx < len(draft):
                    drawn.append(draft.pop(idx))
                    game.draft_deck = draft
                    safe_flag_modified(game, "draft_deck")
                else:
                    if draft:
                        drawn.append(draft.pop(0))
                        game.draft_deck = draft
                        safe_flag_modified(game, "draft_deck")
                i += 1
            remaining_needed = needed - len(drawn)
            if remaining_needed > 0:
                draft = getattr(game, 'draft_deck', []) or []
                j = 0
                while j < remaining_needed and draft:
                    drawn.append(draft.pop(0))
                    j += 1
                if j > 0:
                    game.draft_deck = draft
                    safe_flag_modified(game, "draft_deck")
                remaining_needed = needed - len(drawn)
        else:
            draft = getattr(game, 'draft_deck', []) or []
            i = 0
            while i < remaining_needed and draft:
                drawn.append(draft.pop(0))
                i += 1
            if i > 0:
                game.draft_deck = draft
                safe_flag_modified(game, "draft_deck")
        remaining_needed = needed - len(drawn)
    else:
        # Si no hay preferencia, tomar del mazo principal
        main = getattr(game, 'deck', []) or []
        i = 0
        while i < remaining_needed and main:
            drawn.append(main.pop(0))
            i += 1
        if i > 0:
            game.deck = main
            safe_flag_modified(game, "deck")
        remaining_needed = needed - len(drawn)
        if remaining_needed > 0:
            draft = getattr(game, 'draft_deck', []) or []
            j = 0
            while j < remaining_needed and draft:
                drawn.append(draft.pop(0))
                j += 1
            if j > 0:
                game.draft_deck = draft
                safe_flag_modified(game, "draft_deck")
            remaining_needed = needed - len(drawn)

    if drawn:
        hand.cards.extend(drawn)
        safe_flag_modified(hand, "cards")

    return drawn


def apply_new_set(game, hand, player, card_ids, first_type):
    """
    Crea la entrada del set usando `create_set_entry`, mueve las cartas de la mano
    al `discard_pile` y agrega el set a `game.played_sets`.
    Retorna el diccionario `set_entry` creado.
    """
    set_entry = create_set_entry(player.id, player.name, card_ids, first_type)

    for c in card_ids:
        # Remover de la mano y agregar al descarte
        try:
            hand.cards.remove(c)
        except ValueError:
            # si no está (race o ya removida), ignorar
            pass

    safe_flag_modified(hand, "cards")
    safe_flag_modified(game, "discard_pile")

    if not hasattr(game, 'played_sets') or game.played_sets is None:
        game.played_sets = []
        safe_flag_modified(game, "played_sets")

    # Agregar metadata
    set_entry['created_at'] = datetime.utcnow().isoformat() + "Z"
    game.played_sets.append(set_entry)
    safe_flag_modified(game, "played_sets")

    # Agregar una marca en table_cards para indicar que este jugador realizó
    # una jugada visible en la mesa (permite que end_turn detecte la acción).
    try:
        if not hasattr(game, 'table_cards') or game.table_cards is None:
            game.table_cards = []
            safe_flag_modified(game, "table_cards")
        table_entry = {
            "action": "played_set",
            "player_id": player.id,
            "player_name": player.name,
            "set_index": len(game.played_sets) - 1,
            "played_at": datetime.utcnow().isoformat() + "Z"
        }
        game.table_cards.append(table_entry)
        safe_flag_modified(game, "table_cards")
    except Exception:
        # No bloquear la jugada si falla el marcado de table_cards
        pass

    return set_entry


def set_cartas_por_levantar(game, player_id, needed: int):
    """
    Helper pequeño para fijar el contador de cartas que puede levantar un jugador.
    Normaliza la key a string y marca la columna como modificada para que
    SQLAlchemy persista el cambio.
    """
    if not hasattr(game, "cartas_por_levantar") or game.cartas_por_levantar is None:
        game.cartas_por_levantar = {}
    game.cartas_por_levantar[str(player_id)] = needed
    safe_flag_modified(game, "cartas_por_levantar")


def add_cards_to_own_set(game, hand, target_set, card_ids):
    for c in card_ids:
        try:
            hand.cards.remove(c)
        except ValueError:
            pass
        if not hasattr(game, 'discard_pile') or game.discard_pile is None:
            game.discard_pile = []
        game.discard_pile.append(c)
        target_set['cards'].append(c)

    safe_flag_modified(hand, "cards")
    safe_flag_modified(game, "discard_pile")
    safe_flag_modified(game, "played_sets")

    target_set['created_at'] = datetime.utcnow().isoformat() + "Z"


def add_ariadne_to_other(game, hand, target_set, player):
    # Se asume que ya se validó que la carta ARIADNE está en la mano
    ARIADNE = "Ariadne Oliver"
    try:
        hand.cards.remove(ARIADNE)
    except ValueError:
        pass
    target_set['cards'].append(ARIADNE)
    target_set['created_at'] = datetime.utcnow().isoformat() + "Z"

    safe_flag_modified(hand, "cards")
    safe_flag_modified(game, "discard_pile")
    safe_flag_modified(game, "played_sets")


def validate_play_set_request(game, player, hand, request) -> Tuple[list, list, str, int]:
    """
    Valida precondiciones del request para jugar un set y clasifica las cartas.
    Retorna (non_jokers, jokers, first_type, target_idx).
    Lanza GameError en caso de fallo.
    """
    if not game:
        raise GameError("Partida no encontrada", code=404)
    if not hasattr(game, 'turn_order') or not game.turn_order:
        raise GameError("Orden de turnos no establecido", code=400)
    current_player_name = game.turn_order[game.current_turn_index]
    if player.name != current_player_name:
        raise GameError("No es tu turno", code=403)
    if not hand:
        raise GameError("Mano no encontrada", code=404)
    if not request.card_ids or len(request.card_ids) == 0:
        raise GameError("Debes enviar al menos una carta para jugar", code=400)

    # Verificar propiedad de cartas
    for c in request.card_ids:
        if c not in hand.cards:
            raise GameError(f"No posees la carta: {c}", code=400)

    # Clasificar cartas
    try:
        non_jokers, jokers = classify_cards(request.card_ids, joker=JOKER)
    except ValueError as e:
        raise GameError(str(e), code=400)

    if not non_jokers:
        raise GameError("No se detectaron cartas válidas en la jugada", code=400)

    first_type = non_jokers[0]
    target_idx = request.target_set_index

    if target_idx is not None and (not hasattr(game, 'played_sets') or not game.played_sets):
        target_idx = None

    return non_jokers, jokers, first_type, target_idx


def process_new_set(game, hand, player, request, first_type):
    """Procesa la creación de un nuevo set: valida requisitos, aplica set y repone mano."""
    try:
        check_requirements(first_type, *classify_cards(request.card_ids, joker=JOKER))
    except ValueError as e:
        raise GameError(str(e), code=400)

    apply_new_set(game, hand, player, request.card_ids, first_type)

    needed = 6 - len(hand.cards)
    # Permitir robos manuales desde el deck tras jugar el set
    # Rellenar la mano solo si el request indicó preferencia de robo
    # (draw_source o draft_index). Si no se indicó, no se auto-repone
    # completar la mano tras la jugada.
    if needed > 0:
        try:
            if not hasattr(game, "cartas_por_levantar") or game.cartas_por_levantar is None:
                game.cartas_por_levantar = {}
            set_cartas_por_levantar(game, player.id, needed)
        except Exception:
            # no bloquear la jugada si falla esta actualización
            pass

    game.turn_phase = "discard_and_end_turn"


def process_add_to_own_set(game, hand, target_set, request_card_ids, draw_source=None, draft_index=None):
    add_cards_to_own_set(game, hand, target_set, request_card_ids)
    needed = 6 - len(hand.cards)
    # Permitir robos manuales desde el deck tras añadir al set
    if needed > 0:
        try:
            if not hasattr(game, "cartas_por_levantar") or game.cartas_por_levantar is None:
                game.cartas_por_levantar = {}
            # establecer cuántas cartas puede robar este jugador manualmente
            set_cartas_por_levantar(game, target_set.get('player_id', ''), needed)
        except Exception:
            pass
    game.turn_phase = "discard_and_end_turn"


def process_add_ariadne(game, hand, target_set, player, draw_source=None, draft_index=None):
    add_ariadne_to_other(game, hand, target_set, player)
    # No se auto-repone la mano a menos que el jugador lo solicite explícitamente.
    # Mantener compatible la firma pero evitar robar aquí silenciosamente.
    # mantener comportamiento adicional idéntico al previo: eliminar Another Victim y asegurar mano
    if 'Another Victim' in hand.cards:
        try:
            hand.cards.remove('Another Victim')
        except ValueError:
            pass
        safe_flag_modified(hand, "cards")
    # NOTE: comportamiento anterior llenaba la mano desde el mazo incondicionalmente.
    # Eso se eliminó para asegurar que el jugador decida cuándo robar.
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
    # Permitir robos manuales desde el deck tras añadir a Ariadne
    try:
        needed = 6 - len(hand.cards)
        if needed > 0:
            if not hasattr(game, "cartas_por_levantar") or game.cartas_por_levantar is None:
                game.cartas_por_levantar = {}
            # Mantener el mismo comportamiento que otras rutas: almacenar la key como string
            set_cartas_por_levantar(game, player.id, needed)
    except Exception:
        pass

    game.turn_phase = "discard_and_end_turn"


def process_existing_set(game, hand, player, request, non_jokers, jokers, target_idx) -> dict:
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
            replenish_hand(game, hand, needed, preferred_source=getattr(request, 'draw_source', None), draft_indexes=getattr(request, 'draft_index', None))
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

        add_ariadne_to_other(game, hand, target_set, player)
        # Reponer mano según la preferencia del jugador (si se indicó)
        needed = 6 - len(hand.cards)
        if needed > 0 and (getattr(request, 'draw_source', None) is not None or getattr(request, 'draft_index', None) is not None):
            replenish_hand(game, hand, needed, preferred_source=getattr(request, 'draw_source', None), draft_indexes=getattr(request, 'draft_index', None))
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
        result_info = process_existing_set(game, hand, player, request, non_jokers, jokers, target_idx)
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
