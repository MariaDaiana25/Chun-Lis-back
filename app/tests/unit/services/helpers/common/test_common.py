"""
Tests para las utilidades comunes compartidas entre helpers.
"""
import pytest
from unittest.mock import MagicMock, AsyncMock

from app.services.helpers.common import (
    load_game_entity,
    load_player_entity,
    load_hand_entity,
    validate_player_turn,
    validate_cards_in_hand,
    discard_card_from_hand
)
from app.services.exceptions import GameError


# =====================================================================
# TESTS - ENTITY LOADERS
# =====================================================================

@pytest.mark.asyncio
async def test_load_game_entity_success():
    """load_game_entity debe retornar la partida cuando existe."""
    # Arrange
    mock_session = AsyncMock()
    mock_game = MagicMock()
    mock_session.get = AsyncMock(return_value=mock_game)
    
    # Act
    result = await load_game_entity(123, mock_session)
    
    # Assert
    assert result == mock_game
    mock_session.get.assert_awaited_once()


@pytest.mark.asyncio
async def test_load_game_entity_not_found():
    """load_game_entity debe lanzar GameError si la partida no existe."""
    # Arrange
    mock_session = AsyncMock()
    mock_session.get = AsyncMock(return_value=None)
    
    # Act & Assert
    with pytest.raises(GameError) as exc:
        await load_game_entity(999, mock_session)
    
    assert "no encontrada" in str(exc.value).lower()
    assert exc.value.code == 404


@pytest.mark.asyncio
async def test_load_player_entity_success():
    """load_player_entity debe retornar el jugador cuando existe."""
    # Arrange
    mock_session = AsyncMock()
    mock_player = MagicMock()
    mock_session.get = AsyncMock(return_value=mock_player)
    
    # Act
    result = await load_player_entity(1, mock_session)
    
    # Assert
    assert result == mock_player


@pytest.mark.asyncio
async def test_load_player_entity_not_found():
    """load_player_entity debe lanzar GameError si el jugador no existe."""
    # Arrange
    mock_session = AsyncMock()
    mock_session.get = AsyncMock(return_value=None)
    
    # Act & Assert
    with pytest.raises(GameError) as exc:
        await load_player_entity(999, mock_session)
    
    assert "no encontrado" in str(exc.value).lower()
    assert exc.value.code == 404


@pytest.mark.asyncio
async def test_load_hand_entity_success():
    """load_hand_entity debe retornar la mano cuando existe."""
    # Arrange
    mock_session = AsyncMock()
    mock_hand = MagicMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = mock_hand
    mock_session.execute = AsyncMock(return_value=mock_result)
    
    # Act
    result = await load_hand_entity(1, 123, mock_session)
    
    # Assert
    assert result == mock_hand
    mock_session.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_load_hand_entity_not_found():
    """load_hand_entity debe lanzar GameError si la mano no existe."""
    # Arrange
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = None
    mock_session.execute = AsyncMock(return_value=mock_result)
    
    # Act & Assert
    with pytest.raises(GameError) as exc:
        await load_hand_entity(1, 999, mock_session)
    
    assert "mano no encontrada" in str(exc.value).lower()
    assert exc.value.code == 404


# =====================================================================
# TESTS - VALIDATORS
# =====================================================================

def test_validate_player_turn_success():
    """validate_player_turn debe pasar cuando es el turno del jugador."""
    # Arrange
    game = MagicMock()
    game.turn_order = ["Alice", "Bob"]
    game.current_turn_index = 0
    
    player = MagicMock()
    player.name = "Alice"
    
    # Act & Assert (no debe lanzar excepción)
    validate_player_turn(game, player)


def test_validate_player_turn_not_your_turn():
    """validate_player_turn debe fallar cuando NO es el turno del jugador."""
    # Arrange
    game = MagicMock()
    game.turn_order = ["Alice", "Bob"]
    game.current_turn_index = 1  # Turno de Bob
    
    player = MagicMock()
    player.name = "Alice"
    
    # Act & Assert
    with pytest.raises(GameError) as exc:
        validate_player_turn(game, player)
    
    assert "no es tu turno" in str(exc.value).lower()
    assert exc.value.code == 403


def test_validate_player_turn_no_turn_order():
    """validate_player_turn debe fallar si no hay orden de turnos."""
    # Arrange
    game = MagicMock()
    game.turn_order = []
    
    player = MagicMock()
    player.name = "Alice"
    
    # Act & Assert
    with pytest.raises(GameError) as exc:
        validate_player_turn(game, player)
    
    assert "orden de turnos no establecido" in str(exc.value).lower()
    assert exc.value.code == 400


def test_validate_cards_in_hand_success():
    """validate_cards_in_hand debe pasar cuando todas las cartas están en la mano."""
    # Arrange
    hand = MagicMock()
    hand.cards = ["Miss Marple", "Hercule Poirot", "Another Victim"]
    
    # Act & Assert (no debe lanzar excepción)
    validate_cards_in_hand(hand, ["Miss Marple", "Hercule Poirot"])


def test_validate_cards_in_hand_card_not_found():
    """validate_cards_in_hand debe fallar si alguna carta no está en la mano."""
    # Arrange
    hand = MagicMock()
    hand.cards = ["Miss Marple"]
    
    # Act & Assert
    with pytest.raises(GameError) as exc:
        validate_cards_in_hand(hand, ["Miss Marple", "Hercule Poirot"])
    
    assert "no posees" in str(exc.value).lower()
    assert "Hercule Poirot" in str(exc.value)
    assert exc.value.code == 400


# =====================================================================
# TESTS - UTILS
# =====================================================================

def test_discard_card_from_hand_normal_discard():
    """discard_card_from_hand debe mover la carta de la mano al discard_pile."""
    # Arrange
    hand = MagicMock()
    hand.cards = ["Miss Marple", "Hercule Poirot"]
    
    game = MagicMock()
    game.discard_pile = []
    
    # Act
    discard_card_from_hand(hand, game, "Miss Marple", remove_from_game=False)
    
    # Assert
    assert "Miss Marple" in game.discard_pile
    assert "Miss Marple" not in hand.cards  # Removida de la mano


def test_discard_card_from_hand_remove_from_game():
    """discard_card_from_hand con remove_from_game=True NO debe añadir al discard_pile."""
    # Arrange
    hand = MagicMock()
    hand.cards = ["Early train to Paddington"]
    
    game = MagicMock()
    game.discard_pile = []
    
    # Act
    discard_card_from_hand(hand, game, "Early train to Paddington", remove_from_game=True)
    
    # Assert
    assert "Early train to Paddington" not in hand.cards  # Removida de la mano
    assert len(game.discard_pile) == 0  # NO se añadió al descarte


def test_discard_card_from_hand_creates_discard_pile_if_none():
    """discard_card_from_hand debe crear discard_pile si es None."""
    # Arrange
    hand = MagicMock()
    hand.cards = ["Miss Marple"]
    
    game = MagicMock()
    game.discard_pile = None
    
    # Act
    discard_card_from_hand(hand, game, "Miss Marple", remove_from_game=False)
    
    # Assert
    assert game.discard_pile is not None
    assert "Miss Marple" in game.discard_pile
