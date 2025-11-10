"""
Orquestador principal para el manejo de eventos
"""
from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand
from app.services.exceptions import GameError
from app.utils.websockets_manager import ConnectionManager
from app.utils.sqlalchemy_safe import safe_flag_modified
from app.services.helpers.play.play_utils import set_cartas_por_levantar
from app.services.helpers.common import (
    load_game_entity,
    load_player_entity,
    load_hand_entity
)

from .event_utils import (
    EVENT_CARDS,
    handle_event_card_discard
)
from .validation import validate_event_play, validate_extra_data_for_event
from .effects import (
    effect_cards_off_the_table,
    effect_another_victim,
    effect_look_into_ashes,
    effect_and_then_there_was_one_more,
    effect_delay_murderer_escape,
    effect_early_train_to_paddington,
    effect_card_trade,
    effect_point_your_suspicions,
    effect_dead_card_folly
)

manager = ConnectionManager()


async def orchestrate_event(
    player_id: int,
    game_id: int,
    event_card_name: str,
    extra_data: dict[str, Any],
    session: AsyncSession
) -> dict[str, Any]:
    """
    Orquestador principal para ejecutar el efecto de una carta de evento.
    
    Flujo:
    1. Cargar entidades (game, player, hand)
    2. Validar condiciones generales
    3. Validar extra_data según tipo de evento
    4. Ejecutar efecto específico
    5. Manejar descarte/remoción de la carta
    6. Rellenar mano (SOLO si jugador especifica draw_source)
    7. Commit y broadcast
    
    Args:
        player_id: ID del jugador que juega el evento
        game_id: ID de la partida
        event_card_name: Nombre de la carta de evento
        extra_data: Datos adicionales según el evento
        session: AsyncSession de SQLAlchemy
        draw_source: OPCIONAL - Fuente para rellenar ('deck', 'draft', o ambos)
        draft_index: OPCIONAL - Índice del draft si se usa draft
    
    Returns:
        dict con el resultado del efecto aplicado
    
    Raises:
        GameError: Si alguna validación falla o el evento no es válido
    """
    # 1. Cargar entidades
    game = await load_game_entity(game_id, session)
    player = await load_player_entity(player_id, session)
    hand = await load_hand_entity(player_id, game_id, session)
    
    # 2. Validar carta de evento
    if event_card_name not in EVENT_CARDS:
        raise GameError(
            f"Carta de evento '{event_card_name}' no es válida",
            code=400
        )
    
    # 3. Validaciones generales
    validate_event_play(game, player, hand, event_card_name, extra_data)
    
    # 4. Validaciones específicas de extra_data
    validate_extra_data_for_event(event_card_name, extra_data)
    
    # 5. Dispatcher: ejecutar efecto específico
    effect_result = await dispatch_event_effect(
        event_card_name=event_card_name,
        game=game,
        player=player,
        hand=hand,
        extra_data=extra_data,
        session=session
    )
    
    # 6. Manejar descarte de la carta de evento
    # Para cartas de múltiples fases, solo NO descartar en la fase inicial del jugador activo
    is_two_phase_card_phase1 = (
        (event_card_name == "Look into the ashes" and effect_result.get("phase") == "selection")
        or (event_card_name == "Delay the murderer's escape!" and effect_result.get("phase") == "selection")
        or (event_card_name == "Dead Card Folly" and effect_result.get("phase") == "selecting_cards")
    )
    
    # Point your Suspicions: Descartar SOLO en la fase "voting" (primera vez), NO en waiting_for_votes
    is_pys_initial_play = (
        event_card_name == "Point your Suspicions" and 
        effect_result.get("phase") == "voting"
    )
    
    is_pys_intermediate_phase = (
        event_card_name == "Point your Suspicions" and 
        effect_result.get("phase") in ("waiting_for_votes", "reveal_secret")
    )
    
    # Descartar la carta SOLO si:
    # - NO es fase 1 de cartas de dos fases (Look into ashes, Delay, Dead Card Folly)
    # - O SI es Point your Suspicions en fase "voting" (primera jugada)
    # - Pero NO si es Point your Suspicions en fases intermedias
    should_discard = (not is_two_phase_card_phase1 and not is_pys_intermediate_phase) or is_pys_initial_play
    
    if should_discard:
        discard_info = handle_event_card_discard(event_card_name, hand, game)
        
        # Jugar un evento cuenta como acción principal → cambiar fase a "discard_and_end_turn"
        game.turn_phase = "discard_and_end_turn"
        safe_flag_modified(game, "turn_phase")
        
        # Permitir que el jugador reponga su mano hasta 6 cartas
        needed = 6 - len(hand.cards)
        if needed > 0:
            set_cartas_por_levantar(game, player.id, needed)
    else:
        # Fase 1: no descartar, solo consultar
        discard_info = {
            "card_discarded": False,
            "message": "Carta aún en mano. Completa la selección para finalizar el evento."
        }
    
    # 7. Commit a la base de datos
    await session.commit()
    
    # 8. Broadcast del evento a los jugadores (usando manager.broadcast directamente como play_orchestrator)
    message = {
        "event": "event_played",
        "type": "event_played",
        "player_id": player.id,
        "player_name": player.name,
        "event_card_name": event_card_name,
        "effect": effect_result
    }
    await manager.broadcast(game.id, message)
    
    # 8b. Dead Card Folly ya envía su propio broadcast desde el efecto, como los detectives
    # No necesitamos broadcast adicional aquí
    
    # 9. Retornar resultado combinado
    return {
        "success": True,
        "message": f"Evento '{event_card_name}' jugado exitosamente",
        "event_card_name": event_card_name,
        "effect_applied": effect_result,
        "current_hand_size": len(hand.cards),
        **discard_info
    }


async def dispatch_event_effect(
    event_card_name: str,
    game: Game,
    player: Player,
    hand: Hand,
    extra_data: dict[str, Any],
    session: AsyncSession
) -> dict[str, Any]:
    """
    Dispatcher que delega al efecto específico según la carta de evento.
    
    Args:
        event_card_name: Nombre de la carta de evento
        game: Instancia del juego
        player: Jugador que ejecuta el evento
        hand: Mano del jugador
        extra_data: Datos adicionales
        session: AsyncSession
    
    Returns:
        dict con el resultado del efecto
    
    Raises:
        GameError: Si el evento no está implementado
    """
    # Mapeo de eventos a funciones de efectos
    effect_handlers = {
        "Cards off the table": lambda: effect_cards_off_the_table(
            game, player, extra_data, session
        ),
        "Another Victim": lambda: effect_another_victim(
            game, player, extra_data, session, hand=hand
        ),
        "Look into the ashes": lambda: effect_look_into_ashes(
            game, hand, extra_data
        ),
        "And then there was one more...": lambda: effect_and_then_there_was_one_more(
            game, extra_data, session
        ),
        "Delay the murderer's escape!": lambda: effect_delay_murderer_escape(
            game, extra_data
        ),
        "Early train to Paddington": lambda: effect_early_train_to_paddington(
            game
        ),
        "Card Trade": lambda: effect_card_trade(
            game, player, hand, extra_data, session
        ),
        "Point your Suspicions": lambda: effect_point_your_suspicions(
            game, player, extra_data, session
        ),
        "Dead Card Folly": lambda: effect_dead_card_folly(
            game, player, extra_data, session
        ),
    }
    
    handler = effect_handlers.get(event_card_name)
    if not handler:
        raise GameError(
            f"Efecto para '{event_card_name}' no implementado",
            code=501
        )
    
    return await handler()


async def broadcast_event_played(
    game_id: str,
    player_id: int,
    player_name: str,
    event_card_name: str,
    effect_result: dict[str, Any]
) -> None:
    """
    Broadcast del evento jugado a todos los jugadores de la partida.
    
    Args:
        game_id: ID de la partida
        player_id: ID del jugador que jugó el evento
        player_name: Nombre del jugador que jugó el evento
        event_card_name: Nombre de la carta de evento
        effect_result: Resultado del efecto aplicado
    """
    message = {
        "event": "event_played",
        "type": "event_played",
        "player_id": player_id,
        "player_name": player_name,
        "event_card_name": event_card_name,
        "effect": effect_result
    }
    
    await manager.broadcast(str(game_id), message)
