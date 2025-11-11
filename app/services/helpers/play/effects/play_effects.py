"""
Efectos específicos para jugar sets de cartas.
Incluye lógica para crear nuevos sets, añadir a sets existentes y efectos especiales.
"""
from datetime import datetime

from app.services.exceptions import GameError
from app.utils.sqlalchemy_safe import safe_flag_modified
from app.utils.set_utils import create_set_entry, classify_cards, check_requirements, JOKER
from app.services.helpers.play.effects.detective_effects import effect_ariadne_oliver

from ..play_utils import set_cartas_por_levantar, add_table_card, add_cards_to_own_set


def apply_new_set(game, hand, player, card_ids, first_type):
    """
    Aplica un nuevo set a la mesa.
    
    Args:
        game: Instancia del juego
        hand: Mano del jugador
        player: Jugador que juega el set
        card_ids: IDs de las cartas del set
        first_type: Tipo de detective del set
    
    Returns:
        dict con la información del set creado
    """
    set_entry = create_set_entry(player.id, player.name, card_ids, first_type)
    
    # Remover cartas de la mano
    for c in card_ids:
        try:
            hand.cards.remove(c)
        except ValueError:
            pass
    safe_flag_modified(hand, "cards")
    safe_flag_modified(game, "discard_pile")
    
    # Agregar set al juego
    if not hasattr(game, 'played_sets') or game.played_sets is None:
        game.played_sets = []
    
    set_entry['created_at'] = datetime.utcnow().isoformat() + "Z"
    game.played_sets.append(set_entry)
    safe_flag_modified(game, "played_sets")
    
    # Registrar en table_cards
    try:
        add_table_card(
            game,
            action="played_set",
            player=player,
            set_index=len(game.played_sets) - 1
        )
    except Exception:
        pass
    
    return set_entry


def process_new_set(game, hand, player, request, first_type):
    """
    Procesa la creación de un nuevo set: valida requisitos, aplica set y repone mano.
    
    Args:
        game: Instancia del juego
        hand: Mano del jugador
        player: Jugador que juega el set
        request: PlaySetRequest
        first_type: Tipo de detective del set
    
    Raises:
        GameError: Si las cartas no cumplen los requisitos
    """
    # Validar que las cartas cumplen los requisitos del set
    try:
        check_requirements(first_type, *classify_cards(request.card_ids, joker=JOKER))
    except ValueError as e:
        raise GameError(str(e), code=400)

    # Aplicar el set
    apply_new_set(game, hand, player, request.card_ids, first_type)

    # Permitir reponer mano hasta 6 cartas
    needed = 6 - len(hand.cards)
    if needed > 0:
        set_cartas_por_levantar(game, player.id, needed)
    
    # Cambiar fase del turno
    game.turn_phase = "discard_and_end_turn"


async def process_existing_set(game, hand, player, request, non_jokers, jokers, target_idx, session) -> dict:
    """
    Procesa la adición a un set existente (propio o de otro jugador - Ariadne).
    
    Args:
        game: Instancia del juego
        hand: Mano del jugador
        player: Jugador que añade cartas
        request: PlaySetRequest
        non_jokers: Lista de cartas no-joker
        jokers: Lista de jokers
        target_idx: Índice del set objetivo
        session: AsyncSession
    
    Returns:
        dict con información para el broadcast (action, cards, target_set_index, set_type)
    
    Raises:
        GameError: Si la operación no es válida
    """
    # Validar que existen sets
    if not hasattr(game, 'played_sets') or not game.played_sets:
        raise GameError(
            "No hay sets en la mesa para añadir",
            code=409,
            data={"played_sets": game.played_sets or []}
        )
    
    # Validar índice del set
    if target_idx < 0 or target_idx >= len(game.played_sets):
        raise GameError(
            "Índice de set objetivo inválido",
            code=409,
            data={"played_sets": game.played_sets}
        )

    target_set = game.played_sets[target_idx]
    target_owner = target_set.get('player_id')
    target_type = target_set.get('type')

    # No se permiten jokers en sets existentes
    if jokers:
        raise GameError("No se pueden añadir comodines a sets existentes", code=400)

    # Caso 1: Añadir a set propio
    if target_owner == player.id:
        return await _add_to_own_set(game, hand, player, request, target_set, target_type, non_jokers, target_idx, session)
    
    # Caso 2: Añadir Ariadne a set de otro jugador
    else:
        return await _add_ariadne_to_other_set(game, hand, player, request, target_set, target_type, non_jokers, target_idx, session)


async def _add_to_own_set(game, hand, player, request, target_set, target_type, non_jokers, target_idx, session) -> dict:
    """Añade cartas al set propio del jugador."""
    # Validar que las cartas son del mismo tipo (o Tommy/Tuppence entre sí)
    valid_types = [target_type]
    if target_type == "Tommy Beresford":
        valid_types.append("Tuppence Beresford")
    if target_type == "Tuppence Beresford":
        valid_types.append("Tommy Beresford")
    
    if any(c not in valid_types for c in non_jokers):
        raise GameError(
            "Solo puedes añadir detectives originales del mismo tipo (o Tommy/Tuppence entre sí) a tu set",
            code=400
        )

    # Añadir cartas al set
    add_cards_to_own_set(game, hand, target_set, request.card_ids)
    
    # Reponer mano si es necesario
    needed = 6 - len(hand.cards)
    if needed > 0 and (getattr(request, 'draw_source', None) is not None or getattr(request, 'draft_index', None) is not None):
        await _replenish_hand_async(
            game.id, player.id, session, needed,
            preferred_source=getattr(request, 'draw_source', None),
            draft_indexes=getattr(request, 'draft_index', None)
        )
    
    # Cambiar fase del turno
    game.turn_phase = "discard_and_end_turn"
    
    return {
        "action": "add_to_own_set",
        "cards": request.card_ids,
        "target_set_index": target_idx,
        "set_type": target_type
    }


async def _add_ariadne_to_other_set(game, hand, player, request, target_set, target_type, non_jokers, target_idx, session) -> dict:
    """Añade Ariadne Oliver al set de otro jugador y revela secreto del dueño."""
    ARIADNE = "Ariadne Oliver"
    
    # Validar que solo se añade una Ariadne
    if len(request.card_ids) != 1 or non_jokers[0] != ARIADNE:
        raise GameError(
            "Solo puedes añadir una carta 'Ariadne Oliver' a un set de otro jugador",
            code=400
        )
    
    # Validar que el set destino es de detectives
    detective_types = [
        "Hercule Poirot", "Miss Marple", "Mr Satterthwaite", "Parker Pyne",
        "Lady Eileen 'Bundle' Brent", "Tommy Beresford", "Tuppence Beresford"
    ]
    if target_type not in detective_types:
        raise GameError(
            "Solo puedes añadir Ariadne Oliver a sets de detectives",
            code=400
        )
    
    # Obtener el player_id del dueño del set
    target_player_id = target_set.get('player_id')
    if target_player_id is None:
        raise GameError("El set objetivo no tiene un dueño válido", code=400)

    # Obtener el objeto Player del dueño del set
    from app.models.player_model import Player
    target_player = await session.get(Player, target_player_id)
    if target_player is None:
        raise GameError(f"No se encontró el jugador con ID {target_player_id}", code=404)

    # 🎭 FLUJO ARIADNE OLIVER EN DOS PASOS:
    # Si NO se especificó el secreto, solo añadir Ariadne y enviar solicitud al dueño
    if request.effect_secret_index is None:
        # Solo añadir la carta al set sin revelar secreto todavía
        try:
            hand.cards.remove(ARIADNE)
        except ValueError:
            pass
        
        target_set['cards'].append(ARIADNE)
        target_set['created_at'] = datetime.utcnow().isoformat() + "Z"
        safe_flag_modified(hand, "cards")
        safe_flag_modified(game, "discard_pile")
        safe_flag_modified(game, "played_sets")
        
        # Enviar WebSocket al dueño del set solicitando que revele un secreto
        from app.utils.websockets_manager import manager
        await manager.broadcast(game.id, {
            "event": "ariadne_reveal_request",
            "player_id": target_player_id,
            "requester_id": player.id,
            "requester_name": player.name,
            "set_index": target_idx,
            "message": f"{player.name} agregó Ariadne Oliver a tu set. Debes revelar un secreto."
        })
        
        # Reponer mano
        needed = 6 - len(hand.cards)
        if needed > 0 and (getattr(request, 'draw_source', None) is not None or getattr(request, 'draft_index', None) is not None):
            await _replenish_hand_async(
                game.id, player.id, session, needed,
                preferred_source=getattr(request, 'draw_source', None),
                draft_indexes=getattr(request, 'draft_index', None)
            )
        
        if needed > 0:
            set_cartas_por_levantar(game, player.id, needed)
        
        game.turn_phase = "discard_and_end_turn"
        
        return {
            "action": "add_ariadne_to_other",
            "cards": [ARIADNE],
            "target_set_index": target_idx,
            "set_type": target_type,
            "waiting_for_reveal": True,
            "target_player_id": target_player_id
        }
    
    # Si ya se especificó el secreto, revelar inmediatamente (flujo síncrono)
    effect_result = effect_ariadne_oliver(
        game, 
        hand, 
        target_set, 
        player,
        target_player,
        request.effect_secret_index
    )
    
    # Reponer mano si es necesario
    needed = 6 - len(hand.cards)
    if needed > 0 and (getattr(request, 'draw_source', None) is not None or getattr(request, 'draft_index', None) is not None):
        await _replenish_hand_async(
            game.id, player.id, session, needed,
            preferred_source=getattr(request, 'draw_source', None),
            draft_indexes=getattr(request, 'draft_index', None)
        )
    
    # Permitir levantar cartas manualmente si no se especificó fuente
    if needed > 0:
        set_cartas_por_levantar(game, player.id, needed)
    
    # Cambiar fase del turno
    game.turn_phase = "discard_and_end_turn"
    
    return {
        "action": "add_ariadne_to_other",
        "cards": [ARIADNE],
        "target_set_index": target_idx,
        "set_type": target_type,
        "detective_effect": effect_result  # Incluir info de secreto revelado
    }


async def _replenish_hand_async(game_id, player_id, session, needed, preferred_source=None, draft_indexes=None):
    """
    Orquesta el flujo de reponer la mano usando los servicios existentes.
    
    Args:
        game_id: ID del juego
        player_id: ID del jugador
        session: AsyncSession
        needed: Cantidad de cartas necesarias
        preferred_source: Fuente preferida ('deck', 'draft', o lista)
        draft_indexes: Índices del draft (int o lista)
    
    Returns:
        Lista de cartas robadas
    """
    from app.services.game_service import take_card_from_draft_logic
    from app.services.card_service import draw_from_deck
    from app.schemas.card_schema import DrawFromDeckRequest
    from app.schemas.schemas import TakeDraftCardRequest
    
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
