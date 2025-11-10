"""
Módulo de eventos para el juego.

Estructura:
- effects/: Efectos individuales de cada carta de evento
- validation/: Validadores para eventos
- event_orchestrator.py: Orquestador principal
- event_utils.py: Utilidades comunes (constantes, loaders, etc.)

Exporta la función principal `orchestrate_event` como punto de entrada único.
"""
from .event_orchestrator import orchestrate_event
from .event_utils import EVENT_CARDS, NOT_SO_FAST
from .devious import devious_notify_manager, play_blackmailed_logic, play_social_faux_pas_logic

__all__ = [
    "orchestrate_event",
    "EVENT_CARDS",
    "NOT_SO_FAST",
    "devious_notify_manager",
    "play_blackmailed_logic",
    "play_social_faux_pas_logic"
]
