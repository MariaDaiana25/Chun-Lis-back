# Refactorización de la estructura play/

## Motivación
Reorganizar la carpeta `play/` siguiendo el mismo patrón limpio y organizado de `events/` para mejorar la mantenibilidad y claridad del código.

## Cambios realizados

### Estructura anterior ❌
```
play/
├── play_set_helpers.py    # Todo mezclado (validaciones, efectos, orquestación)
└── play_set_utils.py       # Utilidades
```

### Estructura nueva ✅
```
play/
├── play_orchestrator.py              # Coordinador principal (orchestrate_play_set)
├── play_utils.py                      # Utilidades comunes (set_cartas_por_levantar, add_table_card, etc.)
├── effects/
│   ├── __init__.py
│   └── play_effects.py                # Efectos de jugar sets (process_new_set, process_existing_set, etc.)
└── validation/
    ├── __init__.py
    └── play_validations.py            # Validaciones (validate_play_set_request)
```

## Archivos modificados

### Archivos nuevos creados:
1. **play_orchestrator.py** - Orquestador principal que coordina todo el flujo
2. **play/effects/play_effects.py** - Lógica de efectos (aplicar sets, añadir cartas, Ariadne, etc.)
3. **play/validation/play_validations.py** - Validaciones centralizadas
4. **play/effects/__init__.py** - Exports de effects
5. **play/validation/__init__.py** - Exports de validations

### Archivos renombrados:
- `play_set_utils.py` → `play_utils.py`

### Archivos eliminados:
- `play_set_helpers.py` (funcionalidad distribuida en orchestrator y effects)

### Archivos actualizados (imports):
- `app/services/game_service.py`
- `app/services/helpers/steal/steal_set_helpers.py`
- `app/services/helpers/events/event_orchestrator.py`
- `app/tests/unit/services/helpers/play/test_play_set_utils.py`
- `app/tests/unit/services/helpers/play/test_play_orchestrator.py`
- `app/tests/unit/services/helpers/play/test_play_set_helpers.py`
- `app/tests/unit/services/helpers/play/test_play_set_helpers_additional.py`

## Responsabilidades clarificadas

### play_orchestrator.py
- Coordina el flujo completo de jugar un set
- Carga entidades (game, player, hand)
- Delega validaciones y efectos
- Maneja commits, rollbacks y broadcast

### effects/play_effects.py
- `process_new_set()` - Crear un nuevo set
- `process_existing_set()` - Añadir a set existente
- `apply_new_set()` - Aplicar un set a la mesa
- `_add_to_own_set()` - Añadir cartas al set propio
- `_add_ariadne_to_other_set()` - Añadir Ariadne a set ajeno
- `_replenish_hand_async()` - Reponer mano del jugador

### validation/play_validations.py
- `validate_play_set_request()` - Validar precondiciones (turno, cartas, etc.)

### play_utils.py
- `set_cartas_por_levantar()` - Configurar cartas por levantar
- `add_table_card()` - Registrar acción en table_cards
- `add_cards_to_own_set()` - Añadir cartas físicamente a un set

## Beneficios

✅ **Separación de responsabilidades clara**
✅ **Código más fácil de mantener y testear**
✅ **Consistencia con la estructura de `events/`**
✅ **Más fácil encontrar código específico**
✅ **Mejor modularidad**

## Próximos pasos sugeridos

- [ ] Ejecutar tests para verificar que todo funciona
- [ ] Actualizar documentación si existe
- [ ] Aplicar el mismo patrón a `steal/` si es necesario
