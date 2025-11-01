TESTING.md
````markdown
TESTING.md
============

Guía rápida de testing para este repositorio
-------------------------------------------

Esta guía resume las convenciones que seguimos para los tests en este proyecto, adaptadas de "Writing Pretty Code — Testing" y aplicadas al código existente.

Principios clave
- Fixtures reutilizables (poner en `app/tests/conftest.py`). Ejemplo: `game_and_hand` para crear una partida, jugador y mano.
- Tests unitarios rápidos en `app/tests/unit/`. Tests de integración (BD, websockets reales) en `app/tests/integration/` o marcados con `@pytest.mark.integration`.
- Evitar `@patch` como decorador en la definición de la prueba. En su lugar usar `with patch(...)` dentro del test o fixtures/context managers reutilizables.
- No comprobar mensajes literales salvo cuando la semántica exacta del mensaje es parte del contrato; preferir comprobaciones estructurales (estado del juego, sets, listas, flags).
- Crear mocks/factories reutilizables para objetos de prueba en `app/tests/mocks/`.

Cómo correr los tests (entorno Windows / PowerShell)

1. Activar el virtualenv:

```powershell
.\venv\Scripts\Activate.ps1
```

2. Instalar dependencias (si no están en el venv):

```powershell
python -m pip install -r requirements.txt
```

3. Ejecutar todos los tests:

```powershell
python -m pytest -q
```

4. Ejecutar un solo archivo o test:

```powershell
python -m pytest -q app/tests/unit/test_play_set.py
python -m pytest -q app/tests/unit/test_play_set.py::test_play_set_logic_creates_set_and_refills_hand
```

Convenciones de tests (ejemplos)

- Fixtures: declarar fixtures compactas en `app/tests/conftest.py`. Ejemplo: `game_and_hand` devuelve un dict con `session`, `game`, `hand`, `player`.
- Parches: para prevenir side-effects en websockets usa `with patch("app.utils.websockets_manager.manager.broadcast"):` dentro del test o usa el helper `patch_broadcast()` (ver `app/tests/mocks/broadcast_mocks.py`).
- Factories: usar `app/tests/mocks/play_set_factories.py` para crear jugadores/manos/partidas con valores deterministas (ids fijos, `cartas_por_levantar` inicializado, etc.).
- Aserciones: evita comparar strings exactos en excepciones; en su lugar: `with pytest.raises(GameError):` y/o `assert "comodines" in str(excinfo.value).lower()` cuando el texto sea relevante.

Buenas prácticas antes de commitear

- Ejecuta `pytest` localmente y asegúrate de que los tests unit pasen.
- Haz commits pequeños por lote de tests refactorizados (p.ej. "tests(play_set): refactor usando fixture game_and_hand").
- Añade tests nuevos siguiendo las mismas fixtures y mocks.

Notas sobre integración con el repo 'codigo-bonito'

Hemos adaptado la convención de `testing/` del repo de referencia manteniendo los tests dentro de `app/tests/` (menos riesgos en imports). La estructura actual recomendada es:

- app/tests/
  - unit/            # tests rápidos, puros, usan mocks
  - integration/     # tests que tocan DB o redes (larga duración)
  - mocks/           # factories y mocks reutilizables
  - conftest.py      # fixtures globales

Patrón para mocks de websockets

Preferimos parchear el broadcast dentro del test con un context manager:

```python
from unittest.mock import patch

async def test_algo(game_and_hand):
    session = game_and_hand['session']
    with patch('app.utils.websockets_manager.manager.broadcast') as mock_broadcast:
        # ejecutar lógica que llama a manager.broadcast
        result = await play_set_logic(request, session)
        mock_broadcast.assert_called()
```

O usar el helper `app/tests/mocks/broadcast_mocks.py` para evitar repetir la ruta del patch.

Marcadores (markers)

Usar `@pytest.mark.integration` para marcar tests de integración. En CI, puede separarse la ejecución de unit/integration.

Cómo ejecutar tests localmente (PowerShell)

Instalar dependencias (si usas venv):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install pytest pytest-asyncio
```

Ejecutar todos los tests:

```powershell
python -m pytest -q
```

Ejecutar tests unit:

```powershell
python -m pytest -q app/tests/unit
```

Ejecutar integration tests (requiere setear la variable de entorno):

```powershell
$env:RUN_INTEGRATION = "1"
python -m pytest -q app/tests/integration
Remove-Item Env:RUN_INTEGRATION
```

Buenas prácticas para nuevos tests

- Reusar fixtures de `conftest.py` (ej. `game_and_hand`) en lugar de replicar setups.
- Parchear side-effects con context managers y asertar sobre el mock cuando sea relevante.
- Mantener tests pequeños, deterministas y rápidos; si un test requiere la base de datos real o redes, marcarlo como integración.

Siguientes pasos sugeridos

1. Documentar las convenciones actuales (hecho en este archivo).
2. Migrar tests por lotes a `app/tests/unit/` o `app/tests/integration/` según correspondan (3–5 tests por lote).
3. (Opcional) Añadir Makefile/targets similares al repo "codigo-bonito" para ejecutar unit/integration/e2e.

Contacto

Si querés, puedo aplicar la migración del resto de tests (por ejemplo mover `test_steal_set.py` a integration) y validar la suite completa. Dame OK y lo hago.
