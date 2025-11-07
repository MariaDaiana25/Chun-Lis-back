# Refactorización y Modularización Chun-Lis-back

## Resumen
Este documento describe los principales cambios y la arquitectura resultante tras la refactorización profunda de la lógica de jugadas y robos de sets.

## Objetivos de la refactorización

- **Modularidad máxima**: Separar helpers puros, orquestadores y lógica de negocio.

- **Centralización de lógica**: Toda la lógica de jugadas y robos reside en servicios y orquestadores asíncronos.

- **Eliminación de duplicidad**: Helpers duplicados y funciones obsoletas fueron eliminados.

- **Asincronía real**: Orquestadores y flujos críticos migrados a async.

- **Código limpio**: Imports locales, rutas correctas, sin ciclos ni referencias innecesarias.

## Estructura principal
- `services/helpers/play_set_helpers.py`: Orquestador asíncrono de jugadas de set (`orchestrate_play_set`), helpers de alto nivel y función `replenish_hand_async`.

- `services/helpers/steal_set_helpers.py`: Orquestador asíncrono de robo de set (`orchestrate_steal_set`).

- `services/helpers/play/play_set_utils.py`: Helpers puros y utilitarios para jugadas de set.

- `services/helpers/validation/validation_helpers.py`: Validaciones centralizadas para jugadas y robos.

- `services/helpers/effects/card_effects.py`: Efectos especiales de cartas.

- `services/game_service.py`: Expone funciones `play_set_logic` y `steal_set_logic`, que delegan en los orquestadores.

## Principales flujos

- **Jugar un set**: `play_set_logic` → `orchestrate_play_set` → helpers/validaciones → commit/broadcast.

- **Robar un set**: `steal_set_logic` → `orchestrate_steal_set` → helpers/validaciones/efectos → commit/broadcast.

- **Reposición de mano**: `replenish_hand_async` maneja la lógica asíncrona de reponer cartas tras jugadas/robos.

## Criterio de implementación:
- Imports locales para evitar ciclos.
- Separación estricta de helpers puros y lógica de negocio.
- Código asíncrono donde corresponde.
- Eliminación de código muerto y duplicado.
- Estructura de carpetas profesional y escalable.

## Estado final
- Backend probado y funcionando en Swagger.
- Lógica centralizada, modular y lista para producción.
