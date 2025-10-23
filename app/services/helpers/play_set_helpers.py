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


def replenish_hand(game, hand, needed: int) -> List[str]:
    """
    Rellena la mano del jugador hasta la cantidad `needed` (número de cartas a robar),
    consumiendo `game.deck`. Modifica in-place `game.deck` y `hand.cards`.
    Retorna la lista de cartas robadas.
    """
    drawn = []
    remaining = getattr(game, 'deck', []) or []
    i = 0
    while i < needed and remaining:
        drawn.append(remaining.pop(0))
        i += 1
    if drawn:
        hand.cards.extend(drawn)
        game.deck = remaining
        safe_flag_modified(hand, "cards")
        safe_flag_modified(game, "deck")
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
        if not hasattr(game, 'discard_pile') or game.discard_pile is None:
            game.discard_pile = []
        game.discard_pile.append(c)

    safe_flag_modified(hand, "cards")
    safe_flag_modified(game, "discard_pile")

    if not hasattr(game, 'played_sets') or game.played_sets is None:
        game.played_sets = []
        safe_flag_modified(game, "played_sets")

    # Añadir metadata
    set_entry['created_at'] = datetime.utcnow().isoformat() + "Z"
    game.played_sets.append(set_entry)
    safe_flag_modified(game, "played_sets")

    return set_entry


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
    if not hasattr(game, 'discard_pile') or game.discard_pile is None:
        game.discard_pile = []
    game.discard_pile.append(ARIADNE)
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
    if needed > 0:
        replenish_hand(game, hand, needed)

    game.turn_phase = "discard_and_end_turn"


def process_add_to_own_set(game, hand, target_set, request_card_ids):
    add_cards_to_own_set(game, hand, target_set, request_card_ids)
    needed = 6 - len(hand.cards)
    if needed > 0:
        replenish_hand(game, hand, needed)
    game.turn_phase = "discard_and_end_turn"


def process_add_ariadne(game, hand, target_set, player):
    add_ariadne_to_other(game, hand, target_set, player)
    needed = 6 - len(hand.cards)
    if needed > 0:
        replenish_hand(game, hand, needed)
    # mantener comportamiento adicional idéntico al previo: eliminar Another Victim y asegurar mano
    if 'Another Victim' in hand.cards:
        try:
            hand.cards.remove('Another Victim')
        except ValueError:
            pass
        safe_flag_modified(hand, "cards")
    while len(hand.cards) < 6 and hasattr(game, 'deck') and game.deck:
        nueva_carta = game.deck.pop(0)
        hand.cards.append(nueva_carta)
        safe_flag_modified(game, "deck")
        safe_flag_modified(hand, "cards")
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
