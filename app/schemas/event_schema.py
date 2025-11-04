from pydantic import BaseModel, Field
from typing import Optional, List, Any, Union


class PlayEventRequest(BaseModel):
    """Request para jugar una carta de evento."""
    player_id: int = Field(..., description="ID del jugador que juega el evento")
    game_id: str = Field(..., description="ID de la partida")
    event_card_name: str = Field(..., description="Nombre de la carta de evento a jugar")
    extra_data: Optional[dict[str, Any]] = Field(
        None, 
        description="Datos adicionales según el evento (target_player_id, card_selection, etc.)"
    )


class PlayEventResponse(BaseModel):
    """Response después de jugar un evento."""
    success: bool
    message: str
    event_card_name: str
    effect_applied: dict[str, Any] = Field(
        default_factory=dict,
        description="Detalles del efecto aplicado"
    )
    current_hand_size: int = Field(
        default=0,
        description="Cantidad de cartas en mano después del evento"
    )
