"""
Tests unitarios para el orchestrator de play_set.

Siguiendo la guía de Writing Pretty Code:
- Patrón AAA (Arrange, Act, Assert)
- Tests claros y descriptivos
- Uso de mocks para aislar dependencias
- Fixtures para preparar escenarios comunes

Este archivo testea el ORCHESTRATOR (capa media):
- orchestrate_play_set() de app/services/helpers/play/play_set_helpers.py

Para tests del SERVICE LAYER ver:
- app/tests/unit/game/test_play_set.py (testea game_service.play_set_logic)
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.helpers.play.play_set_helpers import orchestrate_play_set
from app.services.exceptions import GameError
from app.schemas.schemas import PlaySetRequest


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
    game.deck = ["C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8"]
    game.discard_pile = []
    game.played_sets = []
    game.table_cards = []
    return game


def setup_session_mocks(mock_session, game, player, hand):
    """
    Helper para configurar mocks de session correctamente.
    
    Args:
        mock_session: AsyncSession mockeada
        game: Mock del juego
        player: Mock del jugador
        hand: Mock de la mano
    """
    # session.execute se llama para Game y Hand
    mock_game_result = MagicMock()
    mock_game_result.scalars.return_value.first.return_value = game
    
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand
    
    mock_session.execute = AsyncMock(side_effect=[mock_game_result, mock_hand_result])
    
    # session.get se llama para Player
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
def basic_setup(mock_session):
    """
    Fixture que prepara un escenario básico con:
    - 1 jugador
    - 1 mano con cartas
    - 1 juego iniciado
    """
    player = make_player(1, "Alice", "game-123")
    hand = make_hand(1, "game-123", ["Miss Marple", "Miss Marple", "Miss Marple", "Card4", "Card5"])
    game = make_game("game-123", started=True, players=[player])
    
    setup_session_mocks(mock_session, game, player, hand)
    
    return {
        "player": player,
        "hand": hand,
        "game": game,
        "session": mock_session
    }


# =====================================================================
# TESTS - CREAR NUEVO SET
# =====================================================================

@pytest.mark.asyncio
@patch('app.services.helpers.play.play_set_helpers.manager.broadcast')
async def test_orchestrate_play_set_creates_new_set(mock_broadcast, basic_setup):
    """orchestrate_play_set debe crear un nuevo set y hacer broadcast."""
    # Arrange
    setup = basic_setup
    request = PlaySetRequest(
        game_id="game-123",
        player_id=1,
        card_ids=["Miss Marple", "Miss Marple", "Miss Marple"]  # 3 cartas mínimo
    )
    
    initial_played_sets = len(setup["game"].played_sets)
    
    # Act
    response = await orchestrate_play_set(setup["session"], request)
    
    # Assert
    assert response.success is True
    assert "set jugado" in response.message.lower()
    assert len(setup["game"].played_sets) == initial_played_sets + 1
    
    # Verificar broadcast
    mock_broadcast.assert_awaited_once()
    call_args = mock_broadcast.call_args[0]
    assert call_args[0] == "game-123"
    assert call_args[1]["event"] == "set_played"
    assert call_args[1]["action"] == "new_set"


@pytest.mark.asyncio
@patch('app.services.helpers.play.play_set_helpers.manager.broadcast')
async def test_orchestrate_play_set_with_joker(mock_broadcast, basic_setup):
    """orchestrate_play_set debe aceptar comodines en sets nuevos."""
    # Arrange
    setup = basic_setup
    setup["hand"].cards = ["Hercule Poirot", "Hercule Poirot", "Harley Quin Wildcard", "Card4"]
    request = PlaySetRequest(
        game_id="game-123",
        player_id=1,
        card_ids=["Hercule Poirot", "Hercule Poirot", "Harley Quin Wildcard"]  # 3 cartas
    )
    
    # Act
    response = await orchestrate_play_set(setup["session"], request)
    
    # Assert
    assert response.success is True
    assert len(setup["game"].played_sets) == 1
    assert setup["game"].played_sets[0]["type"] == "Hercule Poirot"


@pytest.mark.asyncio
async def test_orchestrate_play_set_fails_with_only_jokers(basic_setup):
    """orchestrate_play_set debe fallar si el set solo tiene comodines."""
    # Arrange
    setup = basic_setup
    setup["hand"].cards = ["Harley Quin Wildcard", "Harley Quin Wildcard", "Harley Quin Wildcard", "Card4"]
    request = PlaySetRequest(
        game_id="game-123",
        player_id=1,
        card_ids=["Harley Quin Wildcard", "Harley Quin Wildcard", "Harley Quin Wildcard"]
    )
    
    # Act & Assert
    with pytest.raises(GameError) as exc:
        await orchestrate_play_set(setup["session"], request)
    
    assert "comodin" in str(exc.value).lower() or "joker" in str(exc.value).lower()


# =====================================================================
# TESTS - AGREGAR A SET EXISTENTE
# =====================================================================

@pytest.mark.asyncio
@patch('app.services.helpers.play.play_set_helpers.manager.broadcast')
async def test_orchestrate_play_set_adds_to_existing_set(mock_broadcast, basic_setup):
    """orchestrate_play_set debe agregar carta a un set existente."""
    # Arrange
    setup = basic_setup
    setup["hand"].cards = ["Miss Marple", "Card2", "Card3"]
    setup["game"].played_sets = [{
        "player_id": 1,
        "player_name": "Alice",
        "type": "Miss Marple",
        "cards": ["Miss Marple", "Miss Marple"]
    }]
    
    request = PlaySetRequest(
        game_id="game-123",
        player_id=1,
        card_ids=["Miss Marple"],
        target_set_index=0
    )
    
    # Act
    response = await orchestrate_play_set(setup["session"], request)
    
    # Assert
    assert response.success is True
    assert len(setup["game"].played_sets[0]["cards"]) == 3
    mock_broadcast.assert_awaited_once()


# =====================================================================
# TESTS - VALIDACIONES
# =====================================================================

@pytest.mark.asyncio
async def test_orchestrate_play_set_fails_if_card_not_in_hand(basic_setup):
    """orchestrate_play_set debe fallar si la carta no está en la mano."""
    # Arrange
    setup = basic_setup
    setup["hand"].cards = ["Other Card"]
    request = PlaySetRequest(
        game_id="game-123",
        player_id=1,
        card_ids=["Miss Marple", "Miss Marple", "Miss Marple"]
    )
    
    # Act & Assert
    with pytest.raises(GameError) as exc:
        await orchestrate_play_set(setup["session"], request)
    
    assert "posees" in str(exc.value).lower() or "not have" in str(exc.value).lower()


@pytest.mark.asyncio
async def test_orchestrate_play_set_fails_if_game_not_started(mock_session):
    """orchestrate_play_set debe fallar si la partida no tiene turn_order establecido."""
    # Arrange
    player = make_player(1, "Alice", "game-123")
    hand = make_hand(1, "game-123", ["Miss Marple", "Miss Marple", "Miss Marple", "Card4"])
    game = make_game("game-123", started=False, players=[player])
    game.turn_order = []  # Sin orden de turnos (juego no iniciado correctamente)
    
    setup_session_mocks(mock_session, game, player, hand)
    
    request = PlaySetRequest(
        game_id="game-123",
        player_id=1,
        card_ids=["Miss Marple", "Miss Marple", "Miss Marple"]
    )
    
    # Act & Assert
    with pytest.raises(GameError) as exc:
        await orchestrate_play_set(mock_session, request)
    
    assert "turno" in str(exc.value).lower() or "establecido" in str(exc.value).lower()


@pytest.mark.asyncio
async def test_orchestrate_play_set_fails_if_not_players_turn(mock_session):
    """orchestrate_play_set debe fallar si no es el turno del jugador."""
    # Arrange
    player1 = make_player(1, "Alice", "game-123")
    player2 = make_player(2, "Bob", "game-123")
    hand = make_hand(1, "game-123", ["Miss Marple", "Miss Marple", "Miss Marple", "Card4"])
    game = make_game("game-123", started=True, players=[player1, player2])
    game.current_turn_index = 1  # Es turno de Bob
    
    setup_session_mocks(mock_session, game, player1, hand)
    
    request = PlaySetRequest(
        game_id="game-123",
        player_id=1,
        card_ids=["Miss Marple", "Miss Marple", "Miss Marple"]
    )
    
    # Act & Assert
    with pytest.raises(GameError) as exc:
        await orchestrate_play_set(mock_session, request)
    
    assert "turno" in str(exc.value).lower()
