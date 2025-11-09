"""
Tests unitarios para el orchestrator de steal_set.

Siguiendo la guía de Writing Pretty Code:
- Patrón AAA (Arrange, Act, Assert)
- Tests claros y descriptivos
- Uso de mocks para aislar dependencias
- Fixtures para preparar escenarios comunes

Este archivo testea el ORCHESTRATOR (capa media):
- orchestrate_steal_set() de app/services/helpers/steal/steal_orchestrator.py

Para tests del SERVICE LAYER ver:
- app/tests/unit/game/test_steal_set.py (testea game_service.steal_set_logic)
"""
import pytest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.helpers.steal import orchestrate_steal_set, perform_steal
from app.services.exceptions import GameError
from app.schemas.schemas import StealSetRequest


# =====================================================================
# FIXTURES Y HELPERS
# =====================================================================

def make_player(player_id: int, name: str, game_id: str):
    """Factory para crear un mock de Player."""
    player = MagicMock()
    player.id = player_id
    player.name = name
    player.game_id = game_id
    return player


def make_hand(player_id: int, game_id: str, cards: list[str]):
    """Factory para crear un mock de Hand."""
    hand = MagicMock()
    hand.player_id = player_id
    hand.game_id = game_id
    hand.cards = cards.copy()  # Usar copia para evitar mutaciones
    return hand


def make_game(game_id: str, started: bool = True, players: list = None):
    """Factory para crear un mock de Game."""
    game = MagicMock()
    game.id = game_id
    game.started = started
    game.finished = False
    game.players = players or []
    game.turn_order = [p.name for p in (players or [])]
    game.current_turn_index = 0
    game.turn_phase = "main_action"
    game.deck = ["C1", "C2", "C3", "C4", "C5", "C6"]
    game.discard_pile = []
    game.played_sets = []
    game.table_cards = []
    return game


def setup_session_mocks(mock_session, game, player, hand, target_player=None):
    """
    Helper para configurar mocks de session correctamente.
    
    Args:
        mock_session: AsyncSession mockeada
        game: Mock del juego
        player: Mock del jugador que roba
        hand: Mock de la mano
        target_player: Mock del jugador objetivo (opcional)
    """
    # session.execute se llama para Game y Hand
    mock_game_result = MagicMock()
    mock_game_result.scalars.return_value.first.return_value = game
    
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand
    
    mock_session.execute = AsyncMock(side_effect=[mock_game_result, mock_hand_result])
    
    # session.get se llama para Player (primero player, luego target_player)
    if target_player:
        mock_session.get = AsyncMock(side_effect=[player, target_player])
    else:
        mock_session.get = AsyncMock(return_value=player)
    
    # session operations
    mock_session.commit = AsyncMock()
    mock_session.refresh = AsyncMock()
    mock_session.rollback = AsyncMock()


@pytest.fixture
def mock_session():
    """Fixture que crea una AsyncSession mockeada."""
    session = AsyncMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.rollback = AsyncMock()
    return session


@pytest.fixture
def steal_setup(mock_session):
    """
    Fixture que prepara un escenario básico de robo:
    - 2 jugadores (Alice roba, Bob es objetivo)
    - Mano con "Another Victim"
    - Juego con un set jugado por Bob
    """
    player = make_player(1, "Alice", "game-123")
    target = make_player(2, "Bob", "game-123")
    hand = make_hand(1, "game-123", ["Another Victim", "Card1", "Card2"])
    game = make_game("game-123", started=True, players=[player, target])
    
    # Set jugado por Bob
    game.played_sets = [{
        "player_id": 2,
        "player_name": "Bob",
        "type": "Hercule Poirot",
        "cards": ["Hercule Poirot", "Hercule Poirot"]
    }]
    
    setup_session_mocks(mock_session, game, player, hand, target)
    
    return {
        "player": player,
        "target": target,
        "hand": hand,
        "game": game,
        "session": mock_session
    }


# =====================================================================
# TESTS - ROBO EXITOSO
# =====================================================================

@pytest.mark.asyncio
@patch('app.services.helpers.steal.steal_orchestrator.manager.broadcast')
async def test_orchestrate_steal_set_steals_set_successfully(mock_broadcast, steal_setup):
    """orchestrate_steal_set debe robar un set exitosamente y hacer broadcast."""
    # Arrange
    setup = steal_setup
    request = StealSetRequest(
        player_id=1,
        target_player_id=2,
        set_index=0
    )
    
    # Act
    response = await orchestrate_steal_set(setup["session"], "game-123", request)
    
    # Assert
    assert response.success is True
    assert "robado exitosamente" in response.message.lower()
    assert setup["game"].played_sets[0]["player_id"] == 1  # Ahora es de Alice
    assert setup["game"].played_sets[0]["player_name"] == "Alice"
    assert setup["game"].played_sets[0].get("stolen") is True
    assert setup["game"].played_sets[0].get("stolen_from") == 2
    
    # Verificar broadcast
    mock_broadcast.assert_awaited_once()
    call_args = mock_broadcast.call_args[0]
    assert call_args[0] == "game-123"
    assert call_args[1]["event"] == "set_stolen"
    assert call_args[1]["action"] == "set_stolen"


@pytest.mark.asyncio
@patch('app.services.helpers.steal.steal_orchestrator.manager.broadcast')
async def test_orchestrate_steal_set_removes_another_victim_from_hand(mock_broadcast, steal_setup):
    """orchestrate_steal_set debe remover 'Another Victim' de la mano."""
    # Arrange
    setup = steal_setup
    request = StealSetRequest(
        player_id=1,
        target_player_id=2,
        set_index=0
    )
    
    initial_hand_size = len(setup["hand"].cards)
    
    # Act
    await orchestrate_steal_set(setup["session"], "game-123", request)
    
    # Assert
    assert "Another Victim" not in setup["hand"].cards
    assert len(setup["hand"].cards) < initial_hand_size


# =====================================================================
# TESTS - VALIDACIONES
# =====================================================================

@pytest.mark.asyncio
async def test_orchestrate_steal_set_fails_without_another_victim(mock_session):
    """orchestrate_steal_set debe fallar si no tienes 'Another Victim'."""
    # Arrange
    player = make_player(1, "Alice", "game-123")
    target = make_player(2, "Bob", "game-123")
    hand = make_hand(1, "game-123", ["Card1", "Card2"])  # Sin "Another Victim"
    game = make_game("game-123", started=True, players=[player, target])
    
    game.played_sets = [{
        "player_id": 2,
        "player_name": "Bob",
        "type": "Hercule Poirot",
        "cards": ["Hercule Poirot", "Hercule Poirot"]
    }]
    
    setup_session_mocks(mock_session, game, player, hand, target)
    
    request = StealSetRequest(
        player_id=1,
        target_player_id=2,
        set_index=0
    )
    
    # Act & Assert
    with pytest.raises(GameError) as exc:
        await orchestrate_steal_set(mock_session, "game-123", request)
    
    assert "another victim" in str(exc.value).lower()


@pytest.mark.asyncio
async def test_orchestrate_steal_set_fails_if_game_not_started(mock_session):
    """orchestrate_steal_set debe fallar si la partida no ha comenzado."""
    # Arrange
    player = make_player(1, "Alice", "game-123")
    target = make_player(2, "Bob", "game-123")
    hand = make_hand(1, "game-123", ["Another Victim", "Card1"])
    game = make_game("game-123", started=False, players=[player, target])
    
    setup_session_mocks(mock_session, game, player, hand, target)
    
    request = StealSetRequest(
        player_id=1,
        target_player_id=2,
        set_index=0
    )
    
    # Act & Assert
    with pytest.raises(GameError) as exc:
        await orchestrate_steal_set(mock_session, "game-123", request)
    
    assert "no ha comenzado" in str(exc.value).lower() or "not started" in str(exc.value).lower()


@pytest.mark.asyncio
async def test_orchestrate_steal_set_fails_if_set_index_out_of_range(mock_session):
    """orchestrate_steal_set debe fallar si el índice del set es inválido."""
    # Arrange
    player = make_player(1, "Alice", "game-123")
    target = make_player(2, "Bob", "game-123")
    hand = make_hand(1, "game-123", ["Another Victim", "Card1"])
    game = make_game("game-123", started=True, players=[player, target])
    
    game.played_sets = [{
        "player_id": 2,
        "player_name": "Bob",
        "type": "Hercule Poirot",
        "cards": ["Hercule Poirot", "Hercule Poirot"]
    }]
    
    setup_session_mocks(mock_session, game, player, hand, target)
    
    request = StealSetRequest(
        player_id=1,
        target_player_id=2,
        set_index=999  # Índice fuera de rango
    )
    
    # Act & Assert
    with pytest.raises(GameError) as exc:
        await orchestrate_steal_set(mock_session, "game-123", request)
    
    assert "índice" in str(exc.value).lower() or "index" in str(exc.value).lower()


@pytest.mark.asyncio
async def test_orchestrate_steal_set_fails_if_stealing_own_set(mock_session):
    """orchestrate_steal_set debe fallar si intentas robar tu propio set."""
    # Arrange
    player = make_player(1, "Alice", "game-123")
    target = make_player(2, "Bob", "game-123")
    hand = make_hand(1, "game-123", ["Another Victim", "Card1"])
    game = make_game("game-123", started=True, players=[player, target])
    
    # Set jugado por Alice (mismo jugador que intenta robar)
    game.played_sets = [{
        "player_id": 1,
        "player_name": "Alice",
        "type": "Hercule Poirot",
        "cards": ["Hercule Poirot", "Hercule Poirot"]
    }]
    
    setup_session_mocks(mock_session, game, player, hand, target)
    
    request = StealSetRequest(
        player_id=1,
        target_player_id=2,
        set_index=0
    )
    
    # Act & Assert
    with pytest.raises(GameError) as exc:
        await orchestrate_steal_set(mock_session, "game-123", request)
    
    assert "pertenece" in str(exc.value).lower() or "cannot steal" in str(exc.value).lower()


@pytest.mark.asyncio
async def test_orchestrate_steal_set_fails_if_not_players_turn(mock_session):
    """orchestrate_steal_set debe fallar si no es el turno del jugador."""
    # Arrange
    player = make_player(1, "Alice", "game-123")
    target = make_player(2, "Bob", "game-123")
    hand = make_hand(1, "game-123", ["Another Victim", "Card1"])
    game = make_game("game-123", started=True, players=[player, target])
    game.current_turn_index = 1  # Es turno de Bob
    
    game.played_sets = [{
        "player_id": 2,
        "player_name": "Bob",
        "type": "Hercule Poirot",
        "cards": ["Hercule Poirot", "Hercule Poirot"]
    }]
    
    setup_session_mocks(mock_session, game, player, hand, target)
    
    request = StealSetRequest(
        player_id=1,
        target_player_id=2,
        set_index=0
    )
    
    # Act & Assert
    with pytest.raises(GameError) as exc:
        await orchestrate_steal_set(mock_session, "game-123", request)
    
    assert "turno" in str(exc.value).lower()


# =====================================================================
# TESTS - perform_steal (función auxiliar)
# =====================================================================

@pytest.mark.asyncio
async def test_perform_steal_transfers_ownership_and_applies_effects():
    """perform_steal debe transferir propiedad del set y aplicar efectos de Another Victim."""
    # Arrange
    game = SimpleNamespace(
        id="g1",
        played_sets=[{"player_id": 1, "player_name": "alice", "cards": ["A"], "type": "pair"}],
        table_cards=None,
        current_turn_index=5,
    )
    player = SimpleNamespace(id=2, name="bob")
    target_player = SimpleNamespace(id=1, name="alice")
    hand = SimpleNamespace(cards=["Another Victim", "c1", "c2", "c3", "c4", "c5"])
    
    # Act
    res = await perform_steal(game, hand, player, target_player, set_index=0, 
                             preferred_source=None, draft_index=None, session=None)
    
    # Assert
    # 1. Set cambió de dueño
    assert game.played_sets[0]["player_id"] == player.id
    assert game.played_sets[0]["player_name"] == "bob"
    assert game.played_sets[0].get("stolen") is True
    assert game.played_sets[0].get("stolen_from") == target_player.id
    
    # 2. Another Victim removida de la mano
    assert "Another Victim" not in hand.cards
    
    # 3. Carta registrada en table_cards
    assert isinstance(game.table_cards, list)
    assert any(tc.get("card") == "Another Victim" and tc.get("player_id") == player.id 
              for tc in game.table_cards)
    
    # 4. Fase cambiada
    assert game.turn_phase == "discard_and_end_turn"
    
    # 5. No se dibujaron cartas (sin session/preferred_source)
    assert res["drawn"] == []
