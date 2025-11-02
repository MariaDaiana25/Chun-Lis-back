import pytest
from types import SimpleNamespace

from app.services.helpers.steal.steal_set_utils import transfer_set_ownership


def make_game_with_set():
    return SimpleNamespace(
        played_sets=[{
            "player_id": 1,
            "player_name": "alice",
            "cards": ["A", "B"],
            "type": "pair",
        }],
        current_turn_index=3,
    )


def test_transfer_set_ownership_changes_owner():
    game = make_game_with_set()
    original_player = SimpleNamespace(id=1, name="alice")
    new_player = SimpleNamespace(id=2, name="bob")

    result = transfer_set_ownership(game, 0, new_player, original_player)

    assert result is game.played_sets[0]
    assert result["player_id"] == new_player.id
    assert result["player_name"] == new_player.name
    assert result["stolen"] is True
    assert result["stolen_from"] == original_player.id
    assert result["stolen_from_name"] == original_player.name
    assert "stolen_at" in result
    assert "usable_from_turn" in result
