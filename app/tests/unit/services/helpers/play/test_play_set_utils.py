"""
Tests unitarios para `play_set_utils`.

"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.services.helpers.play import play_set_utils


def test_set_cartas_por_levantar_creates_entry_and_calls_safe(monkeypatch):
    game = SimpleNamespace()
    mock_safe = MagicMock()
    monkeypatch.setattr(play_set_utils, "safe_flag_modified", mock_safe)

    play_set_utils.set_cartas_por_levantar(game, 42, 3)

    assert hasattr(game, "cartas_por_levantar")
    assert game.cartas_por_levantar["42"] == 3
    mock_safe.assert_called_with(game, "cartas_por_levantar")


def test_add_table_card_creates_entry_and_sets_fields(monkeypatch):
    game = SimpleNamespace()
    player = SimpleNamespace(id=7, name="juan")
    mock_safe = MagicMock()
    monkeypatch.setattr(play_set_utils, "safe_flag_modified", mock_safe)

    # llamar sin table_cards previo y con set_index
    play_set_utils.add_table_card(game, action="played_set", player=player, set_index=1)

    assert isinstance(game.table_cards, list)
    entry = game.table_cards[-1]
    assert entry["action"] == "played_set"
    assert entry["player_id"] == player.id
    assert entry["player_name"] == player.name
    assert entry["set_index"] == 1
    assert "played_at" in entry
    # safe_flag_modified debería haberse llamado al menos una vez
    assert mock_safe.call_count >= 1

    # llamar con card
    play_set_utils.add_table_card(game, action=None, player=player, card="X")
    entry2 = game.table_cards[-1]
    assert entry2.get("card") == "X"


def test_add_cards_to_own_set_moves_cards_and_marks(monkeypatch):
    game = SimpleNamespace()
    hand = SimpleNamespace(cards=["A", "B", "C"])
    target_set = {"cards": ["Z"], "player_id": 1}
    mock_safe = MagicMock()
    monkeypatch.setattr(play_set_utils, "safe_flag_modified", mock_safe)

    play_set_utils.add_cards_to_own_set(game, hand, target_set, ["A", "X"])

    # 'A' estaba en la mano y debe haberse movido; 'X' no estaba (se ignora)
    assert "A" not in hand.cards
    assert "A" in target_set["cards"]
    assert "A" in game.discard_pile
    # Se marcaron modificaciones en hand y game
    mock_safe.assert_any_call(hand, "cards")
    mock_safe.assert_any_call(game, "discard_pile")
