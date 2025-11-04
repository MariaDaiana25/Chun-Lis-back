"""
Router para las cartas de evento.

Endpoints:
- POST /game/{game_id}/events/play-event: Jugar una carta de evento
"""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_async_session
from app.schemas.event_schema import PlayEventRequest, PlayEventResponse
from app.services.event_service import play_event_card_logic

router = APIRouter()


@router.post(
    "/{game_id}/events/play-event",
    response_model=PlayEventResponse,
    summary="Jugar una carta de evento",
    description="""
    Permite a un jugador jugar una carta de evento durante su turno.
    
    **Cartas de evento disponibles:**
    
    1. **Cards off the table**: Elige un jugador que debe descartar todas sus cartas "Not so fast..."
       - `extra_data`: `{"target_player_id": int}`
    
    2. **Another Victim**: Roba un set de otro jugador
       - `extra_data`: `{"target_player_id": int, "set_index": int}`
    
    3. **Look into the ashes**: Mira las 5 cartas superiores del descarte y toma una
       - Sin `extra_data`: retorna las 5 cartas disponibles
       - Con `extra_data`: `{"card_selection": str}` para tomar la carta elegida
    
    4. **And then there was one more...**: Agrega un secreto revelado boca abajo a un jugador
       - `extra_data`: `{"secret_card": str, "target_player_id": int}`
    
    5. **Delay the murderer's escape!**: Mueve hasta 5 cartas del descarte al mazo
       - `extra_data`: `{"card_selection": [str, str, ...]}` (lista de hasta 5 cartas en orden)
    
    6. **Early train to Paddington**: Mueve 6 cartas del mazo al descarte
       - Sin `extra_data` necesario
    
    **Validaciones:**
    - La partida debe estar iniciada
    - Debe ser el turno del jugador
    - El jugador debe tener la carta en su mano
    - Debe estar en fase `main_action`
    """,
    responses={
        200: {"description": "Evento jugado exitosamente"},
        400: {"description": "Validación fallida (no es tu turno, carta no en mano, etc.)"},
        403: {"description": "No tienes permiso (no estás en la partida)"},
        404: {"description": "Partida, jugador o mano no encontrada"}
    }
)
async def play_event_card(
    game_id: str,
    request: PlayEventRequest,
    session: AsyncSession = Depends(get_async_session)
):
    """
    Jugar una carta de evento.
    
    El flujo general es:
    1. Validar que el jugador puede jugar el evento
    2. Ejecutar el efecto específico del evento
    3. Descartar la carta (o removerla del juego si aplica)
    4. Broadcast del evento a todos los jugadores
    """
    # Asegurar que game_id del path coincide con el del body
    if request.game_id != game_id:
        from app.services.exceptions import GameError
        raise GameError(
            f"game_id en URL ({game_id}) no coincide con game_id en body ({request.game_id})",
            code=400
        )
    
    return await play_event_card_logic(request, session)
