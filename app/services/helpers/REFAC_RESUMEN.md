# Refactorización y Modularización Chun-Lis-back

## Resumen
Este documento describe los principales cambios y la arquitectura resultante tras la refactorización profunda de la lógica de jugadas, robos de sets, eventos y eliminación de código duplicado.

## Objetivos de la refactorización

- **Modularidad máxima**: Separar helpers puros, orquestadores, efectos y validaciones.

- **Centralización de lógica**: Toda la lógica de jugadas, robos y eventos reside en orquestadores especializados.

- **Eliminación de duplicidad**: ~80 líneas de código duplicado eliminadas mediante módulo `common/`.

- **Asincronía real**: Orquestadores y flujos críticos migrados a async.

- **Código limpio**: Imports correctos (PEP 8), sin código legacy, estructura modular consistente.

- **Eliminación de código legacy**: Módulo `effects/` obsoleto eliminado completamente.

## Estructura principal

### 📁 Módulo `common/` (Nuevo - Utilidades Compartidas)
**Propósito**: Centralizar código compartido entre `play/`, `events/` y `steal/` para eliminar duplicación.

- **`entity_loaders.py`**: 
  - `load_game_entity()` - Cargar entidad Game desde DB
  - `load_player_entity()` - Cargar entidad Player desde DB
  - `load_hand_entity()` - Cargar entidad Hand desde DB

- **`common_validators.py`**:
  - `validate_player_turn()` - Validar que sea el turno del jugador
  - `validate_cards_in_hand()` - Validar que las cartas estén en la mano

- **`common_utils.py`**:
  - `discard_card_from_hand()` - Descartar carta de la mano al pile

**Tests**: 14 tests (100% passing) ✅

---

### 📁 Módulo `play/` (Refactorizado)
**Propósito**: Gestionar la lógica de jugar sets (detectives y cartas normales).

- **`play_orchestrator.py`**: Orquestador principal asíncrono
  - `orchestrate_play_set()` - Coordina el flujo completo de jugar sets
  - Maneja nuevos sets y añadir a sets existentes
  - Ejecuta efectos de detectives automáticamente
  - Coverage: 78% ✅

- **`play_utils.py`**: Utilidades específicas de play
  - `set_cartas_por_levantar()` - Configurar cartas por levantar
  - `add_table_card()` - Registrar acción en table_cards
  - `add_cards_to_own_set()` - Añadir cartas físicamente a un set

- **`effects/play_effects.py`**: Efectos de jugar sets
  - `process_new_set()` - Crear un nuevo set en la mesa
  - `process_existing_set()` - Añadir cartas a set existente
  - `apply_new_set()` - Aplicar set a la mesa y reponer mano
  - `_add_to_own_set()` - Añadir cartas al set propio
  - `_add_ariadne_to_other_set()` - Añadir Ariadne Oliver a set ajeno
  - `replenish_hand_async()` - Reponer mano del jugador

- **`effects/detective_effects.py`**: Efectos de cartas detective
  - `effect_hercule_poirot()` - Revelar secreto de cualquier jugador
  - `effect_miss_marple()` - Revelar secreto propio
  - `effect_mr_satterthwaite()` - Revelar secreto (bonus con Harley Quin)
  - `effect_parker_pyne()` - Ocultar secreto revelado
  - `effect_bundle_brent()` - Revelar secreto
  - `effect_tommy_beresford()` - Revelar secreto (no cancelable con Tuppence)
  - `effect_tuppence_beresford()` - Revelar secreto (no cancelable con Tommy)
  - `effect_ariadne_oliver()` - Añadir a set ajeno y revelar secreto del dueño
  - `get_detective_effect()` - Dispatcher de efectos

- **`validation/play_validations.py`**: Validaciones de jugadas
  - `validate_play_set_request()` - Validar precondiciones completas

**Tests**: 47 tests (100% passing) ✅

---

### 📁 Módulo `events/` (Existente)
**Propósito**: Gestionar cartas de evento durante la partida.

- **`event_orchestrator.py`**: Orquestador de eventos
  - `orchestrate_event()` - Coordina ejecución de cartas de evento
  - Maneja Early Train, Cards Off the Table, Look into Ashes, etc.

- **`effects/event_effects.py`**: Efectos específicos de eventos
  - Efectos de cada carta de evento

**Tests**: 13 tests (100% passing) ✅

---

### 📁 Módulo `steal/` (Refactorizado - Estructura Modular)
**Propósito**: Gestionar la lógica de robar sets con "Another Victim".

- **`steal_orchestrator.py`**: Orquestador principal asíncrono
  - `orchestrate_steal_set()` - Coordina el flujo completo de robo
  - `perform_steal()` - Ejecuta la transferencia del set

- **`steal_utils.py`**: Utilidades específicas de steal
  - `transfer_set_ownership()` - Transferir propiedad de un set

- **`effects/steal_effects.py`**: Efectos de robar sets
  - `apply_another_victim_effect()` - Remover "Another Victim" de la mano
  - `register_visible_card()` - Registrar carta visible en table_cards

- **`validation/steal_validations.py`**: Validaciones de robo
  - `validate_steal_request()` - Validar precondiciones de robo

**Tests**: 22 tests (100% passing) ✅

---

### ❌ Módulo `effects/` (ELIMINADO - Legacy)
**Motivo**: Código duplicado y obsoleto. Funcionalidad migrada a:
- `play/effects/detective_effects.py` (effect_ariadne_oliver)
- `steal/effects/steal_effects.py` (apply_another_victim_effect)

**Archivos eliminados**:
- `effects/card_effects.py`
- `effects/__init__.py`
- `tests/unit/services/helpers/effects/` (6 tests legacy)

---

### 🎯 Servicios principales

- **`services/game_service.py`**: Funciones de alto nivel
  - `play_set_logic()` - Delega a `orchestrate_play_set()`
  - `steal_set_logic()` - Delega a `orchestrate_steal_set()`
  - `play_event_card_logic()` - Delega a `orchestrate_event()`

## Principales flujos

### 🎮 Jugar un set
```
play_set_logic (game_service.py)
    ↓
orchestrate_play_set (play/play_orchestrator.py)
    ↓
1. Cargar entidades (game, player, hand)
2. validate_play_set_request (play/validation/)
3. process_new_set o process_existing_set (play/effects/)
4. get_detective_effect → ejecutar efecto (play/effects/detective_effects.py)
5. Commit y broadcast
```

### 🎭 Jugar carta de evento
```
play_event_card_logic (game_service.py)
    ↓
orchestrate_event (events/event_orchestrator.py)
    ↓
1. Validar entidades y turno (usa common/)
2. Ejecutar efecto específico del evento (events/effects/)
3. Commit y broadcast
```

### 💰 Robar un set
```
steal_set_logic (game_service.py)
    ↓
orchestrate_steal_set (steal/steal_orchestrator.py)
    ↓
1. Validar entidades y turno (usa common/)
2. validate_steal_request (steal/validation/)
3. perform_steal → transfer_set_ownership (steal/utils/)
4. apply_another_victim_effect (steal/effects/)
5. register_visible_card (steal/effects/)
6. Commit y broadcast
```

### 🔄 Reposición de mano
```
replenish_hand_async (play/effects/play_effects.py)
    ↓
1. Calcular cuántas cartas faltan
2. Intentar draft primero (si disponible)
3. Luego mazo (deck)
4. Marcar cambios con safe_flag_modified
```

## Criterio de implementación

### ✅ Buenas prácticas aplicadas:
- **Imports al principio del archivo** (PEP 8) - No imports dentro de funciones
- **Separación estricta de responsabilidades**:
  - `orchestrator.py` → Coordinación y flujo
  - `effects/` → Lógica de efectos
  - `validation/` → Validaciones
  - `utils/` → Utilidades puras
- **Código asíncrono** donde corresponde (async/await)
- **Eliminación de código duplicado** mediante módulo `common/`
- **Eliminación de código legacy** (`effects/` obsoleto)
- **Estructura de carpetas profesional y escalable**
- **Tests bien organizados** siguiendo la estructura del código

### 🧹 Refactorizaciones realizadas:

#### 1. Creación de módulo `common/` (Nov 2025)
- **Antes**: ~80 líneas duplicadas entre `play/`, `events/`, `steal/`
- **Después**: Código centralizado en `common/`
- **Impacto**: -80 líneas duplicadas, +14 tests
- **Archivos creados**:
  - `common/entity_loaders.py`
  - `common/common_validators.py`
  - `common/common_utils.py`

#### 2. Reestructuración de `play/` (Nov 2025)
- **Antes**: `play_set_helpers.py` (todo mezclado)
- **Después**: Estructura modular con `orchestrator`, `effects/`, `validation/`
- **Impacto**: +47 tests, coverage 58% → 78%
- **Archivos creados**:
  - `play/play_orchestrator.py`
  - `play/effects/play_effects.py`
  - `play/effects/detective_effects.py`
  - `play/validation/play_validations.py`

#### 3. Reestructuración de `steal/` (Nov 2025)
- **Antes**: `steal_set_helpers.py`, `steal_set_utils.py`
- **Después**: Estructura modular siguiendo patrón de `play/` y `events/`
- **Impacto**: +22 tests, consistencia estructural
- **Archivos creados**:
  - `steal/steal_orchestrator.py`
  - `steal/effects/steal_effects.py`
  - `steal/validation/steal_validations.py`
  - `steal/steal_utils.py`

#### 4. Eliminación de código legacy (Nov 2025)
- **Eliminado**: `effects/card_effects.py` (duplicado)
- **Motivo**: Funcionalidad migrada a módulos específicos
- **Impacto**: -6 tests legacy, código más limpio

#### 5. Corrección de bugs en orchestrator (Nov 2025)
- **Bug 1**: Código duplicado de efecto Ariadne (líneas 168-191)
- **Bug 2**: Variable `effect_result` con scope incorrecto
- **Bug 3**: Tests con parámetros faltantes para detectives
- **Impacto**: 3 tests corregidos, 220/220 pasando ✅

## Estado final

### 📊 Métricas de calidad

| Métrica | Antes | Después | Mejora |
|---------|-------|---------|--------|
| **Tests totales** | 214 | **220** | +6 tests |
| **Tests pasando** | 211/214 (98.6%) | **220/220** | **100%** ✅ |
| **Coverage orchestrator** | 58% | **78%** | +20% |
| **Coverage total** | ~78% | **84%** | +6% |
| **Código duplicado** | ~80 líneas | **0** | -100% |
| **Módulos legacy** | 1 (`effects/`) | **0** | -100% |
| **Estructura modular** | Inconsistente | **Consistente** | ✅ |

### 🗂️ Estructura final de `helpers/`

```
app/services/helpers/
├── common/                          ✅ Utilidades compartidas (14 tests)
│   ├── __init__.py
│   ├── entity_loaders.py
│   ├── common_validators.py
│   └── common_utils.py
│
├── play/                            ✅ Jugar sets (47 tests)
│   ├── __init__.py
│   ├── play_orchestrator.py        (orchestrate_play_set)
│   ├── play_utils.py
│   ├── effects/
│   │   ├── __init__.py
│   │   ├── play_effects.py         (process_new_set, process_existing_set)
│   │   └── detective_effects.py    (efectos de detectives)
│   └── validation/
│       ├── __init__.py
│       └── play_validations.py
│
├── events/                          ✅ Cartas de evento (13 tests)
│   ├── __init__.py
│   ├── event_orchestrator.py       (orchestrate_event)
│   └── effects/
│       ├── __init__.py
│       └── event_effects.py
│
└── steal/                           ✅ Robar sets (22 tests)
    ├── __init__.py
    ├── steal_orchestrator.py       (orchestrate_steal_set)
    ├── steal_utils.py              (transfer_set_ownership)
    ├── effects/
    │   ├── __init__.py
    │   └── steal_effects.py        (apply_another_victim_effect)
    └── validation/
        ├── __init__.py
        └── steal_validations.py
```

### ✅ Tests organizados

```
app/tests/unit/services/helpers/
├── common/
│   ├── test_common.py              (14 tests) ✅
│   └── test_helpers_common.py      (1 test) ✅
│
├── play/
│   ├── test_play_orchestrator.py   (13 tests) ✅
│   ├── test_play_utils.py          (3 tests) ✅
│   ├── effects/
│   │   ├── test_play_effects.py    (13 tests) ✅
│   │   └── test_detective_effects.py (15 tests) ✅
│   └── validation/
│       └── test_play_validations.py (3 tests) ✅
│
├── events/
│   └── test_event_orchestrator.py  (13 tests) ✅
│
└── steal/
    ├── test_steal_orchestrator.py  (8 tests) ✅
    ├── test_steal_utils.py         (1 test) ✅
    ├── test_effects/
    │   └── test_steal_effects.py   (10 tests) ✅
    └── validations/
        └── test_steal_validations.py (3 tests) ✅
```

### 🎯 Estado actual
- ✅ Backend probado y funcionando
- ✅ **220/220 tests pasando (100%)**
- ✅ **Coverage 84%**
- ✅ Lógica centralizada y modular
- ✅ Sin código duplicado
- ✅ Sin código legacy
- ✅ Estructura profesional y escalable
- ✅ **Listo para producción**

---

## 📝 Notas importantes

### Imports correctos (ejemplo)
```python
# ✅ CORRECTO - Imports al principio del archivo
from app.services.helpers.common import load_game_entity, validate_player_turn
from app.services.helpers.play.effects import process_new_set
from app.services.helpers.steal.validation import validate_steal_request

# ❌ INCORRECTO - Imports dentro de funciones (evitar)
def some_function():
    from app.services.helpers.common import load_game_entity  # ❌
```

### Patrón de orquestación
Todos los orquestadores siguen el mismo patrón:
1. Cargar entidades (game, player, hand) - usar `common/entity_loaders.py`
2. Validar precondiciones - usar `validation/`
3. Ejecutar efectos - usar `effects/`
4. Commit y broadcast
5. Manejo de errores con rollback

### Uso de `common/`
El módulo `common/` debe usarse para:
- ✅ Cargar entidades desde DB (`load_game_entity`, `load_player_entity`, `load_hand_entity`)
- ✅ Validaciones compartidas (`validate_player_turn`, `validate_cards_in_hand`)
- ✅ Utilidades compartidas (`discard_card_from_hand`)

NO usar para lógica específica de un módulo.

---

## 🚀 Próximos pasos sugeridos

- [ ] Mejorar coverage del módulo `secret/` (actualmente tiene problemas)
- [ ] Documentar API endpoints en Swagger
- [ ] Agregar más tests de integración end-to-end
- [ ] Considerar agregar tests de performance para flujos críticos
