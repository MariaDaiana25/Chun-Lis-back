"""
Tests unitarios para el orchestrator de play_set.

Siguiendo la guía de Writing Pretty Code:
- Patrón AAA (Arrange, Act, Assert)
- Tests claros y descriptivos
- Uso de mocks para aislar dependencias
- Fixtures compartidas en conftest.py (patrón events/)

Este archivo testea el ORCHESTRATOR (capa media):
- orchestrate_play_set() de app/services/helpers/play/play_set_helpers.py

Para tests del SERVICE LAYER ver:
- app/tests/unit/game/test_play_set.py (testea game_service.play_set_logic)
"""
import pytest
from unittest.mock import patch

from app.services.helpers.play.play_orchestrator import orchestrate_play_set
from app.services.exceptions import GameError
from app.schemas.schemas import PlaySetRequest
from app.tests.mocks.factories import make_player, make_hand, make_game
from app.tests.unit.services.helpers.play.conftest import setup_session_mocks


# =====================================================================
# TESTS - CREAR NUEVO SET
# =====================================================================

@pytest.mark.asyncio
@patch('app.services.helpers.play.play_orchestrator.manager.broadcast')
async def test_orchestrate_play_set_creates_new_set(mock_broadcast, basic_setup):
    """orchestrate_play_set debe crear un nuevo set y hacer broadcast."""
    # Arrange
    setup = basic_setup
    request = PlaySetRequest(
        game_id="game-123",
        player_id=1,
        card_ids=["Miss Marple", "Miss Marple", "Miss Marple"],  # 3 cartas mínimo
        effect_target_player_id=2,  # Efecto de detective requiere target
        effect_secret_index=0  # Índice del secreto a revelar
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
    # Debe incluir el efecto de detective
    assert "detective_effect" in call_args[1]


@pytest.mark.asyncio
@patch('app.services.helpers.play.play_orchestrator.manager.broadcast')
async def test_orchestrate_play_set_with_joker(mock_broadcast, basic_setup):
    """orchestrate_play_set debe aceptar comodines en sets nuevos."""
    # Arrange
    setup = basic_setup
    setup["hand"].cards = ["Hercule Poirot", "Hercule Poirot", "Harley Quin Wildcard", "Card4"]
    
    request = PlaySetRequest(
        game_id="game-123",
        player_id=1,
        card_ids=["Hercule Poirot", "Hercule Poirot", "Harley Quin Wildcard"],  # 3 cartas
        effect_target_player_id=2,  # Efecto de detective requiere target
        effect_secret_index=0  # Índice del secreto a revelar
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
@patch('app.services.helpers.play.play_orchestrator.manager.broadcast')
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


# =====================================================================
# TESTS - EFECTOS ESPECIALES (HARLEY QUIN, TOMMY+TUPPENCE)
# =====================================================================

@pytest.mark.asyncio
@patch('app.services.helpers.play.play_orchestrator.manager.broadcast')
async def test_orchestrate_play_set_harley_quin_bonus_with_satterthwaite(mock_broadcast, basic_setup):
    """orchestrate_play_set debe aplicar bonus de Harley Quin cuando Mr Satterthwaite está en sets existentes."""
    # Arrange
    setup = basic_setup
    setup["hand"].cards = ["Mr Satterthwaite", "Mr Satterthwaite", "Mr Satterthwaite", "Card4"]
    
    # Setup: ya existe un set con Harley Quin
    setup["game"].played_sets = [{
        "player_id": 1,
        "player_name": "Alice",
        "type": "Miss Marple",
        "cards": ["Miss Marple", "Miss Marple", "Harley Quin Wildcard"]
    }]
    
    # Revelar un secreto del jugador 2 para que Satterthwaite lo agregue a sus propios secretos
    setup["game"].revealed_secrets = {"2": [0]}
    
    request = PlaySetRequest(
        game_id="game-123",
        player_id=1,
        card_ids=["Mr Satterthwaite", "Mr Satterthwaite", "Mr Satterthwaite"],
        effect_target_player_id=2,
        effect_secret_index=0
    )
    
    # Act
    response = await orchestrate_play_set(setup["session"], request)
    
    # Assert
    assert response.success is True
    # Verificar broadcast con harley_quin_bonus
    call_args = mock_broadcast.call_args[0]
    broadcast_data = call_args[1]
    assert "detective_effect" in broadcast_data
    # El efecto de Satterthwaite debe indicar harley_quin_bonus = True
    assert broadcast_data["detective_effect"].get("harley_quin_bonus") is True


@pytest.mark.asyncio
@patch('app.services.helpers.play.play_orchestrator.manager.broadcast')
async def test_orchestrate_play_set_tommy_beresford_not_cancelable_with_tuppence(mock_broadcast, basic_setup):
    """orchestrate_play_set: Tommy Beresford no es cancelable cuando Tuppence ya está jugada."""
    # Arrange
    setup = basic_setup
    setup["hand"].cards = ["Tommy Beresford", "Tommy Beresford", "Tommy Beresford", "Card4"]
    
    # Setup: Tuppence ya está en los sets jugados
    setup["game"].played_sets = [{
        "player_id": 1,
        "player_name": "Alice",
        "type": "Tuppence Beresford",
        "cards": ["Tuppence Beresford", "Tuppence Beresford"]
    }]
    
    request = PlaySetRequest(
        game_id="game-123",
        player_id=1,
        card_ids=["Tommy Beresford", "Tommy Beresford", "Tommy Beresford"],
        effect_target_player_id=2,
        effect_secret_index=0
    )
    
    # Act
    response = await orchestrate_play_set(setup["session"], request)
    
    # Assert
    assert response.success is True
    # Verificar broadcast indica que NO es cancelable (está dentro de detective_effect)
    call_args = mock_broadcast.call_args[0]
    broadcast_data = call_args[1]
    assert "detective_effect" in broadcast_data
    assert broadcast_data["detective_effect"]["is_cancelable"] is False


@pytest.mark.asyncio
@patch('app.services.helpers.play.play_orchestrator.manager.broadcast')
async def test_orchestrate_play_set_tuppence_beresford_not_cancelable_with_tommy(mock_broadcast, basic_setup):
    """orchestrate_play_set: Tuppence Beresford no es cancelable cuando Tommy ya está jugado."""
    # Arrange
    setup = basic_setup
    setup["hand"].cards = ["Tuppence Beresford", "Tuppence Beresford", "Tuppence Beresford", "Card4"]
    
    # Setup: Tommy ya está en los sets jugados
    setup["game"].played_sets = [{
        "player_id": 1,
        "player_name": "Alice",
        "type": "Tommy Beresford",
        "cards": ["Tommy Beresford", "Tommy Beresford"]
    }]
    
    request = PlaySetRequest(
        game_id="game-123",
        player_id=1,
        card_ids=["Tuppence Beresford", "Tuppence Beresford", "Tuppence Beresford"],
        effect_target_player_id=2,
        effect_secret_index=0
    )
    
    # Act
    response = await orchestrate_play_set(setup["session"], request)
    
    # Assert
    assert response.success is True
    # Verificar broadcast indica que NO es cancelable (está dentro de detective_effect)
    call_args = mock_broadcast.call_args[0]
    broadcast_data = call_args[1]
    assert "detective_effect" in broadcast_data
    assert broadcast_data["detective_effect"]["is_cancelable"] is False


@pytest.mark.asyncio
@patch('app.services.helpers.play.play_orchestrator.manager.broadcast')
async def test_orchestrate_play_set_tommy_is_cancelable_without_tuppence(mock_broadcast, basic_setup):
    """orchestrate_play_set: Tommy Beresford SÍ es cancelable cuando Tuppence NO está jugada."""
    # Arrange
    setup = basic_setup
    setup["hand"].cards = ["Tommy Beresford", "Tommy Beresford", "Tommy Beresford", "Card4"]
    
    # NO hay sets de Tuppence
    setup["game"].played_sets = []
    
    request = PlaySetRequest(
        game_id="game-123",
        player_id=1,
        card_ids=["Tommy Beresford", "Tommy Beresford", "Tommy Beresford"],
        effect_target_player_id=2,
        effect_secret_index=0
    )
    
    # Act
    response = await orchestrate_play_set(setup["session"], request)
    
    # Assert
    assert response.success is True
    # Verificar broadcast indica que SÍ es cancelable (está dentro de detective_effect)
    call_args = mock_broadcast.call_args[0]
    broadcast_data = call_args[1]
    assert "detective_effect" in broadcast_data
    assert broadcast_data["detective_effect"]["is_cancelable"] is True


# =====================================================================
# TESTS - ERROR HANDLING Y ROLLBACK
# =====================================================================

@pytest.mark.asyncio
async def test_orchestrate_play_set_ariadne_requires_effect_params(basic_setup):
    """orchestrate_play_set debe validar params requeridos para Ariadne Oliver al agregar a otro set."""
    # Arrange
    setup = basic_setup
    setup["hand"].cards = ["Ariadne Oliver", "Card2", "Card3"]
    setup["game"].played_sets = [{
        "player_id": 2,  # Set de OTRO jugador
        "player_name": "Bob",
        "type": "Miss Marple",
        "cards": ["Miss Marple", "Miss Marple"]
    }]
    
    # Request SIN effect_target_player_id (requerido para Ariadne)
    request = PlaySetRequest(
        game_id="game-123",
        player_id=1,
        card_ids=["Ariadne Oliver"],
        target_set_index=0
        # Falta: effect_target_player_id y effect_secret_index
    )
    
    # Act & Assert
    with pytest.raises(GameError) as exc:
        await orchestrate_play_set(setup["session"], request)
    
    assert "ariadne" in str(exc.value).lower() and "requiere" in str(exc.value).lower()


@pytest.mark.asyncio
@patch('app.services.helpers.play.play_orchestrator.manager.broadcast')
async def test_orchestrate_play_set_broadcast_includes_detective_effect(mock_broadcast, basic_setup):
    """orchestrate_play_set debe incluir detective_effect en el broadcast cuando hay efecto."""
    # Arrange
    setup = basic_setup
    setup["hand"].cards = ["Hercule Poirot", "Hercule Poirot", "Hercule Poirot", "Card4"]
    
    request = PlaySetRequest(
        game_id="game-123",
        player_id=1,
        card_ids=["Hercule Poirot", "Hercule Poirot", "Hercule Poirot"],
        effect_target_player_id=2,
        effect_secret_index=0
    )
    
    # Act
    response = await orchestrate_play_set(setup["session"], request)
    
    # Assert
    assert response.success is True
    mock_broadcast.assert_awaited_once()
    call_args = mock_broadcast.call_args[0]
    broadcast_data = call_args[1]
    # Debe incluir detective_effect con la info del secreto revelado
    assert "detective_effect" in broadcast_data
    assert broadcast_data["detective_effect"] is not None
