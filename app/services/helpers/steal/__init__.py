"""
Módulo para robar sets (Another Victim).

Estructura:
- steal_orchestrator.py: Orquestador principal (orchestrate_steal_set, perform_steal)
- steal_utils.py: Utilidades de transferencia de propiedad
- validation/: Validaciones específicas de robo
- effects/: Efectos específicos de Another Victim

Uso desde otros módulos:
    from app.services.helpers.steal import orchestrate_steal_set
"""
from .steal_orchestrator import orchestrate_steal_set, perform_steal
from .steal_utils import transfer_set_ownership
from .validation import validate_steal_request
from .effects import apply_another_victim_effect, register_visible_card

__all__ = [
    'orchestrate_steal_set',
    'perform_steal',
    'transfer_set_ownership',
    'validate_steal_request',
    'apply_another_victim_effect',
    'register_visible_card'
]
