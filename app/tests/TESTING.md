# TESTING — Guía Simple

Esta guía explica cómo están organizados los tests y dónde poner nuevos tests.

---

## ¿Por qué hay 2 carpetas de tests?

Porque nuestro código tiene **2 niveles**:

### Nivel 1: Servicios principales
**Archivos:** `event_service.py`, `game_service.py`, `secret_logic.py`  
**Qué hacen:** Funciones "grandes" que coordinan todo (DB + WebSockets)  
**Tests van en:** `unit/<nombre>/`

Ejemplos:
- `event_service.py` → tests en `unit/events/`
- `game_service.py` → tests en `unit/game/`
- `secret_logic.py` → tests en `unit/secret/`

### Nivel 2: Orchestrators
**Funciones:** `orchestrate_event()`, `orchestrate_play_set()`, `orchestrate_steal_set()`  
**Qué hacen:** Funciones "internas" que hacen la lógica (sin DB ni WebSockets)  
**Tests van en:** `unit/services/helpers/<modulo>/`

Ejemplos:
- `orchestrate_event()` → tests en `unit/services/helpers/events/`
- `orchestrate_play_set()` → tests en `unit/services/helpers/play/`
- `orchestrate_steal_set()` → tests en `unit/services/helpers/steal/`


---

## ¿Por qué hay 2 carpetas "events"?

- `unit/events/` → testea `event_service.py` (servicio principal)
- `unit/services/helpers/events/` → testea `orchestrate_event()` (orchestrator)

Lo mismo para play, steal, etc. **Cada nivel tiene su carpeta.**

---

## Estructura actual

```
app/tests/unit/
├── events/              ← Testea event_service.py
├── game/                ← Testea game_service.py  
├── hand/                ← Testea hand_service.py
├── secret/              ← Testea secret_logic.py
└── services/helpers/    ← Testea orchestrators
    ├── events/          ← orchestrate_event()
    ├── play/            ← orchestrate_play_set()
    └── steal/           ← orchestrate_steal_set()
```

**Total:** 27 tests orchestrators + 19 service layer = ~46 tests ✅

---

## Cómo escribir un test

Usamos el patrón **AAA** (Arrange, Act, Assert):

```python
def test_orchestrate_play_set_success(session, make_player, make_game, make_hand):
    """Testea que orchestrate_play_set funciona."""
    
    # ===== ARRANGE ===== (preparar)
    player = make_player("Alice", 1)
    game = make_game(game_id=100, player_ids=[1, 2])
    hand = make_hand(player_id=1, cards=[...])
    
    # ===== ACT ===== (ejecutar)
    result = orchestrate_play_set(session, game, player, hand, [10, 11])
    
    # ===== ASSERT ===== (verificar)
    assert result["success"] is True
```

**Helpers disponibles** (en `conftest.py`):
- `player_factory()` - Factory para crear players
- `game_factory()` - Factory para crear games
- `hand_factory()` - Factory para crear hands
- `session` - Mock de SQLAlchemy session

**Factories** (en `mocks/factories.py`):
- `make_player(id, name, game_id)` - Crea mock de Player
- `make_game(id, players, started)` - Crea mock de Game
- `make_hand(player_id, cards)` - Crea mock de Hand

**Estructura según Writing Pretty Code:**
```
tests/
├── conftest.py       ← Fixtures con @pytest.fixture
├── mocks/            ← Funciones helper (factories)
│   ├── factories.py  ← make_player, make_game, make_hand
│   └── helpers.py    ← setup_session_mocks, etc.
└── unit/
    └── ...tests...
```

---

## Guía rápida

**¿Dónde pongo mi test?**
1. ¿Testeas un archivo `.py` de services? → `unit/<nombre>/`
2. ¿Testeas una función `orchestrate_*`? → `unit/services/helpers/<modulo>/`

**Checklist:**
- ✅ Patrón AAA con comentarios
- ✅ Usar factories (`make_player`, `make_game`, etc.)
- ✅ Nombre: `test_<funcion>_<caso>`
- ✅ Mockear DB y WebSockets

**Referencias:**
- [Writing Pretty Code](https://writingprettycode.com)
- [pytest fixtures](https://docs.pytest.org/en/stable/fixture.html)

