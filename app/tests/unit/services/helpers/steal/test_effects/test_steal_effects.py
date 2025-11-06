"""
Tests para efectos específicos de robo de sets (Another Victim).

Testea:
- apply_another_victim_effect: Remueve carta de mano y descarta
- register_visible_card: Registra carta en table_cards
"""
import pytest
from types import SimpleNamespace
from unittest.mock import patch, MagicMock

from app.services.helpers.steal.effects import (
    apply_another_victim_effect,
    register_visible_card
)


# =====================================================================
# TESTS - apply_another_victim_effect
# =====================================================================

def test_apply_another_victim_effect_removes_card_from_hand():
    """apply_another_victim_effect debe remover 'Another Victim' de la mano."""
    # Arrange
    hand = SimpleNamespace(cards=["Another Victim", "Card1", "Card2"])
    game = SimpleNamespace(discard_pile=["OldCard"])
    player = SimpleNamespace(id=1, name="Alice")
    
    # Act
    with patch('app.services.helpers.steal.effects.steal_effects.safe_flag_modified'):
        apply_another_victim_effect(game, hand, player)
    
    # Assert
    assert "Another Victim" not in hand.cards
    assert len(hand.cards) == 2
    assert hand.cards == ["Card1", "Card2"]


def test_apply_another_victim_effect_adds_to_discard_pile():
    """apply_another_victim_effect debe agregar la carta a discard_pile."""
    # Arrange
    hand = SimpleNamespace(cards=["Another Victim", "Card1"])
    game = SimpleNamespace(discard_pile=["OldCard"])
    player = SimpleNamespace(id=1, name="Alice")
    
    # Act
    with patch('app.services.helpers.steal.effects.steal_effects.safe_flag_modified'):
        apply_another_victim_effect(game, hand, player)
    
    # Assert
    assert "Another Victim" in game.discard_pile
    assert game.discard_pile == ["OldCard", "Another Victim"]


def test_apply_another_victim_effect_creates_discard_pile_if_none():
    """apply_another_victim_effect debe crear discard_pile si no existe."""
    # Arrange
    hand = SimpleNamespace(cards=["Another Victim", "Card1"])
    game = SimpleNamespace(discard_pile=None)
    player = SimpleNamespace(id=1, name="Alice")
    
    # Act
    with patch('app.services.helpers.steal.effects.steal_effects.safe_flag_modified'):
        apply_another_victim_effect(game, hand, player)
    
    # Assert
    assert hasattr(game, 'discard_pile')
    assert game.discard_pile is not None
    assert game.discard_pile == ["Another Victim"]


def test_apply_another_victim_effect_calls_safe_flag_modified():
    """apply_another_victim_effect debe marcar hand y game como modificados."""
    # Arrange
    hand = SimpleNamespace(cards=["Another Victim"])
    game = SimpleNamespace(discard_pile=[])
    player = SimpleNamespace(id=1, name="Alice")
    
    # Act
    with patch('app.services.helpers.steal.effects.steal_effects.safe_flag_modified') as mock_safe:
        apply_another_victim_effect(game, hand, player)
    
    # Assert
    assert mock_safe.call_count == 2
    # Primera llamada: hand.cards
    mock_safe.assert_any_call(hand, "cards")
    # Segunda llamada: game.discard_pile
    mock_safe.assert_any_call(game, "discard_pile")


def test_apply_another_victim_effect_handles_card_not_in_hand():
    """apply_another_victim_effect debe manejar el caso donde la carta no está en la mano."""
    # Arrange
    hand = SimpleNamespace(cards=["Card1", "Card2"])  # No tiene Another Victim
    game = SimpleNamespace(discard_pile=[])
    player = SimpleNamespace(id=1, name="Alice")
    
    # Act
    with patch('app.services.helpers.steal.effects.steal_effects.safe_flag_modified'):
        apply_another_victim_effect(game, hand, player)
    
    # Assert - No debería crashear, solo descarta
    assert "Another Victim" in game.discard_pile
    assert hand.cards == ["Card1", "Card2"]


# =====================================================================
# TESTS - register_visible_card
# =====================================================================

def test_register_visible_card_adds_to_table_cards():
    """register_visible_card debe agregar entrada a table_cards."""
    # Arrange
    game = SimpleNamespace(table_cards=[])
    player = SimpleNamespace(id=1, name="Alice")
    
    # Act
    with patch('app.services.helpers.steal.effects.steal_effects.safe_flag_modified'):
        register_visible_card(game, player)
    
    # Assert
    assert len(game.table_cards) == 1
    assert game.table_cards[0]["card"] == "Another Victim"
    assert game.table_cards[0]["player_id"] == 1
    assert game.table_cards[0]["player_name"] == "Alice"
    assert "played_at" in game.table_cards[0]


def test_register_visible_card_creates_table_cards_if_none():
    """register_visible_card debe crear table_cards si no existe."""
    # Arrange
    game = SimpleNamespace(table_cards=None)
    player = SimpleNamespace(id=2, name="Bob")
    
    # Act
    with patch('app.services.helpers.steal.effects.steal_effects.safe_flag_modified'):
        register_visible_card(game, player)
    
    # Assert
    assert hasattr(game, 'table_cards')
    assert game.table_cards is not None
    assert len(game.table_cards) == 1


def test_register_visible_card_appends_to_existing_table_cards():
    """register_visible_card debe agregar a table_cards existente."""
    # Arrange
    game = SimpleNamespace(table_cards=[
        {"card": "Old Card", "player_id": 999, "player_name": "Other", "played_at": "2024-01-01"}
    ])
    player = SimpleNamespace(id=3, name="Charlie")
    
    # Act
    with patch('app.services.helpers.steal.effects.steal_effects.safe_flag_modified'):
        register_visible_card(game, player)
    
    # Assert
    assert len(game.table_cards) == 2
    assert game.table_cards[0]["card"] == "Old Card"
    assert game.table_cards[1]["card"] == "Another Victim"
    assert game.table_cards[1]["player_name"] == "Charlie"


def test_register_visible_card_calls_safe_flag_modified():
    """register_visible_card debe marcar game.table_cards como modificado."""
    # Arrange
    game = SimpleNamespace(table_cards=[])
    player = SimpleNamespace(id=1, name="Alice")
    
    # Act
    with patch('app.services.helpers.steal.effects.steal_effects.safe_flag_modified') as mock_safe:
        register_visible_card(game, player)
    
    # Assert
    # Se llama 2 veces: una al crear/verificar, otra al append
    assert mock_safe.call_count >= 1
    mock_safe.assert_any_call(game, "table_cards")


def test_register_visible_card_includes_timestamp():
    """register_visible_card debe incluir timestamp ISO con 'Z'."""
    # Arrange
    game = SimpleNamespace(table_cards=[])
    player = SimpleNamespace(id=1, name="Alice")
    
    # Act
    with patch('app.services.helpers.steal.effects.steal_effects.safe_flag_modified'):
        register_visible_card(game, player)
    
    # Assert
    played_at = game.table_cards[0]["played_at"]
    assert isinstance(played_at, str)
    assert played_at.endswith("Z")  # Formato ISO UTC
    assert "T" in played_at  # Formato ISO tiene 'T' entre fecha y hora
