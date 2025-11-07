"""
Efectos para jugar sets de cartas.
"""
from .play_effects import (
    process_new_set,
    process_existing_set,
    apply_new_set
)
from .detective_effects import (
    effect_hercule_poirot,
    effect_miss_marple,
    effect_mr_satterthwaite,
    effect_parker_pyne,
    effect_bundle_brent,
    effect_tommy_beresford,
    effect_tuppence_beresford,
    effect_ariadne_oliver,
    get_detective_effect,
    DETECTIVE_EFFECTS
)

__all__ = [
    'process_new_set',
    'process_existing_set',
    'apply_new_set',
    'effect_hercule_poirot',
    'effect_miss_marple',
    'effect_mr_satterthwaite',
    'effect_parker_pyne',
    'effect_bundle_brent',
    'effect_tommy_beresford',
    'effect_tuppence_beresford',
    'effect_ariadne_oliver',
    'get_detective_effect',
    'DETECTIVE_EFFECTS'
]
