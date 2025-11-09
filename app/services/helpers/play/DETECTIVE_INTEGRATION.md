# Integración de Efectos de Detective

## Resumen

Se integró completamente el sistema de efectos de detective en el flujo de jugar sets. Ahora cuando un jugador juega un set de detective, el efecto correspondiente se ejecuta automáticamente.

## Cambios Realizados

### 1. Schema Actualizado (`schemas.py`)

Se agregaron campos opcionales a `PlaySetRequest`:

```python
class PlaySetRequest(BaseModel):
    player_id: int
    game_id: str | None = None
    card_ids: list[str]
    target_set_index: int | None = None
    
    # Nuevos campos para efectos de detective
    effect_target_player_id: int | None = None  # Jugador objetivo del efecto
    effect_secret_index: int | None = None      # Índice del secreto a revelar/ocultar
```

### 2. Orchestrator Actualizado (`play_orchestrator.py`)

#### Flujo para Sets Nuevos:
1. Procesa el set normalmente con `process_new_set()`
2. **Detecta si es carta de detective** con `get_detective_effect(first_type)`
3. Si tiene efecto:
   - Valida que se enviaron `effect_target_player_id` y `effect_secret_index`
   - **Detecta mecánicas especiales**:
     - **Harley Quin bonus** (para Mr Satterthwaite)
     - **Tommy + Tuppence juntos** (no cancelable)
   - Ejecuta el efecto correspondiente
   - Marca `revealed_secrets` y `secretos_por_jugador` como modificados
4. Broadcast incluye `detective_effect` con el resultado

#### Flujo para Ariadne Oliver:
1. Procesa `add_ariadne_to_other` con `process_existing_set()`
2. **Detecta que es Ariadne** por el `action` retornado
3. Valida que se envió `effect_secret_index`
4. Identifica al dueño del set objetivo
5. Ejecuta `effect_ariadne_oliver()` para revelar secreto del dueño
6. Broadcast incluye `detective_effect`

## Uso desde el Frontend

### Jugar Set de Detective (Nuevo Set)

```javascript
// Ejemplo: Jugar Hercule Poirot revelando secreto 0 del jugador 2
POST /game/{game_id}/play/set
{
  "player_id": 1,
  "card_ids": ["Hercule Poirot", "Hercule Poirot", "Hercule Poirot"],
  "effect_target_player_id": 2,      // Jugador cuyo secreto se revela
  "effect_secret_index": 0           // Índice del secreto (0, 1, 2, etc.)
}

// Response:
{
  "success": true,
  "message": "Set jugado correctamente",
  "player_hand": [...],
  "played_sets": [...]
}

// Broadcast recibido:
{
  "event": "set_played",
  "game_id": "game_123",
  "player_id": 1,
  "player_name": "Alice",
  "cards": ["Hercule Poirot", "Hercule Poirot", "Hercule Poirot"],
  "set_type": "Hercule Poirot",
  "action": "new_set",
  "detective_effect": {
    "effect": "hercule_poirot",
    "player_id": 1,
    "target_player_id": 2,
    "secret_revealed": { "type": "Secreto ABC", "value": 5 },
    "secret_index": 0
  }
}
```

### Jugar Ariadne Oliver (Añadir a Set Ajeno)

```javascript
POST /game/{game_id}/play/set
{
  "player_id": 1,
  "card_ids": ["Ariadne Oliver"],
  "target_set_index": 3,             // Set del jugador objetivo
  "effect_secret_index": 1           // Índice del secreto del dueño a revelar
}

// Broadcast recibido:
{
  "event": "set_added_by_ariadne",
  "game_id": "game_123",
  "player_id": 1,
  "player_name": "Alice",
  "target_set_index": 3,
  "cards": ["Ariadne Oliver"],
  "action": "add_ariadne_to_other",
  "detective_effect": {
    "effect": "ariadne_oliver",
    "player_id": 1,
    "target_player_id": 4,
    "target_set_index": 3,
    "secret_revealed": { "type": "Secreto XYZ", "value": 3 },
    "secret_index": 1
  }
}
```

## Efectos Implementados y sus Mecánicas

### 1. Hercule Poirot / Miss Marple
- **Efecto**: Revelar secreto elegido por quien juega
- **Request**: `effect_target_player_id` + `effect_secret_index`

### 2. Mr Satterthwaite
- **Efecto**: Revelar secreto elegido por jugador objetivo
- **Bonus**: Si tienes Harley Quin en tus sets, añades el secreto revelado a tus secretos
- **Detección automática**: El orchestrator busca Harley Quin en tus sets
- **Request**: `effect_target_player_id` + `effect_secret_index`

### 3. Parker Pyne
- **Efecto**: Voltear secreto revelado boca abajo (ocultar)
- **Bonus**: Si el jugador queda sin secretos revelados, puede remover desgracia social
- **Request**: `effect_target_player_id` + `effect_secret_index` (debe estar revelado)

### 4. Lady Eileen "Bundle" Brent
- **Efecto**: Revelar secreto
- **Especial**: Puede cancelarse con "Not so fast" (devuelve set a mano)
- **Request**: `effect_target_player_id` + `effect_secret_index`
- ⚠️ **Nota**: Lógica de "Not so fast" pendiente de implementar

### 5. Tommy Beresford / Tuppence Beresford
- **Efecto**: Revelar secreto
- **Especial**: Si Tommy y Tuppence están juntos en tus sets, NO es cancelable con "Not so fast"
- **Detección automática**: El orchestrator busca ambos en tus sets
- **Request**: `effect_target_player_id` + `effect_secret_index`
- **Response incluye**: `has_partner: true/false`, `is_cancelable: true/false`

### 6. Ariadne Oliver
- **Efecto**: Añadir a set de otro jugador + revelar secreto del dueño
- **Request**: `target_set_index` + `effect_secret_index`
- **Nota**: `effect_target_player_id` NO se envía (se calcula automáticamente del set)

## Estructura de `detective_effect` en Broadcast

Todos los broadcasts incluyen la estructura base:

```javascript
{
  "detective_effect": {
    "effect": "nombre_efecto",           // "hercule_poirot", "parker_pyne", etc.
    "player_id": 1,                      // Quien ejecuta el efecto
    "target_player_id": 2,               // Jugador afectado
    "secret_index": 0,                   // Índice del secreto
    "secret_revealed": { ... },          // Datos del secreto (si se revela)
    
    // Campos específicos según la carta:
    "harley_quin_bonus": true,           // Solo Satterthwaite
    "has_partner": true,                 // Solo Tommy/Tuppence
    "is_cancelable": false,              // Solo Tommy/Tuppence
    "can_remove_disgrace": true,         // Solo Parker Pyne
    "target_set_index": 3                // Solo Ariadne
  }
}
```

## Validaciones Implementadas

1. **Cartas de detective sin efecto ejecutado**:
   - Error 400: "La carta {nombre} requiere especificar effect_target_player_id y effect_secret_index"

2. **Ariadne sin secreto**:
   - Error 400: "Ariadne Oliver requiere especificar effect_secret_index para revelar secreto"

3. **Errores en ejecución de efecto**:
   - Error 500: "Error al ejecutar efecto de {nombre}: {detalles}"

## Casos Especiales

### Harley Quin Wildcard
- **NO tiene efecto propio** (es comodín)
- Activa bonus de Mr Satterthwaite si está en tus sets
- Detección automática en orchestrator

### Tommy + Tuppence juntos
- Si ambos están en tus sets, el efecto NO es cancelable con "Not so fast"
- Detección automática en orchestrator
- Response incluye `is_cancelable: false`

### Parker Pyne remover desgracia
- Si el jugador objetivo queda sin secretos revelados, puede remover desgracia social
- Response incluye `can_remove_disgrace: true`
- ⚠️ **Nota**: Lógica de remover desgracia pendiente de implementar

## Pendientes

1. **Implementar "Not so fast"**: Carta de evento que cancela Bundle Brent (devuelve set a mano)
2. **Implementar remover desgracia social**: Bonus de Parker Pyne
3. **Tests**: Tests unitarios para cada efecto y casos especiales
4. **Documentación de schemas**: Agregar ejemplos a OpenAPI/Swagger

## Archivos Modificados

- `app/schemas/schemas.py`: Agregados campos `effect_target_player_id` y `effect_secret_index`
- `app/services/helpers/play/play_orchestrator.py`: Integración de efectos de detective
- `app/services/helpers/play/effects/detective_effects.py`: Implementación de 8 efectos (creado anteriormente)

## Testing Manual

### Flujo de testing:

1. **Crear partida** con 2+ jugadores
2. **Iniciar partida** para repartir secretos
3. **Jugar set de detective** con request completo:
   ```json
   {
     "player_id": 1,
     "card_ids": ["Hercule Poirot", "Hercule Poirot", "Hercule Poirot"],
     "effect_target_player_id": 2,
     "effect_secret_index": 0
   }
   ```
4. **Verificar broadcast** con `detective_effect`
5. **Verificar game state**: `revealed_secrets` debe tener el secreto revelado

### Test con Harley Quin (Satterthwaite):

1. Jugar set de Harley Quin primero
2. Jugar set de Mr Satterthwaite
3. Verificar `detective_effect.harley_quin_bonus: true`
4. Verificar `secretos_por_jugador` del jugador tiene el secreto añadido

### Test con Tommy + Tuppence:

1. Jugar set de Tommy primero
2. Jugar set de Tuppence después
3. Verificar `detective_effect.has_partner: true` y `is_cancelable: false`
