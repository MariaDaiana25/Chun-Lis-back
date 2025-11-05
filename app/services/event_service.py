"""
Servicio para manejar la lógica de las cartas de evento.

Este servicio actúa como PROXY hacia el módulo helpers.events refactorizado.
La lógica real está en:
- app/services/helpers/events/event_orchestrator.py (orquestador principal)
- app/services/helpers/events/effects/ (6 efectos individuales)
- app/services/helpers/events/validation/ (validadores)
- app/services/helpers/events/event_utils.py (utilidades comunes)
"""
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.event_schema import PlayEventRequest, PlayEventResponse
from app.services.helpers.events import orchestrate_event


async def play_event_card_logic(
    request: PlayEventRequest, 
    session: AsyncSession
) -> PlayEventResponse:
    """
    Punto de entrada para jugar una carta de evento.
    
    Delega toda la lógica al orquestador refactorizado en helpers.events.
    
    Args:
        request: PlayEventRequest con player_id, game_id, event_card_name, extra_data, draw_source, draft_index
        session: AsyncSession de SQLAlchemy
    
    Returns:
        PlayEventResponse con el resultado del efecto aplicado
    
    Raises:
        GameError: Si alguna validación falla
    """
    # Normalizar extra_data (si viene None, convertir a dict vacío)
    extra_data = request.extra_data if request.extra_data is not None else {}
    
    # Delegar al orquestador
    result = await orchestrate_event(
        player_id=request.player_id,
        game_id=request.game_id,
        event_card_name=request.event_card_name,
        extra_data=extra_data,
        session=session
    )
    
    # Convertir a schema de respuesta
    return PlayEventResponse(
        success=result["success"],
        message=result["message"],
        event_card_name=result["event_card_name"],
        effect_applied=result["effect_applied"],
        current_hand_size=result.get("current_hand_size", 0)
    )
