"""
Módulo de jugadas de sets para el juego.

Estructura:
- effects/: Efectos de jugar sets y detectives
- validation/: Validadores para jugadas
- play_orchestrator.py: Orquestador principal
- play_utils.py: Utilidades comunes

Exporta la función principal `orchestrate_play_set` como punto de entrada único.
"""
from .play_orchestrator import orchestrate_play_set

__all__ = [
    "orchestrate_play_set"
]
