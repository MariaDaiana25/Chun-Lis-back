import pytest
from types import SimpleNamespace
from unittest.mock import MagicMock

from app.services.helpers.steal.steal_set_helpers import perform_steal


@pytest.mark.asyncio
async def test_perform_steal_no_replenish():
    # Juego con un set que pertenece originalmente a target
    game = SimpleNamespace(
        id="g1",
        played_sets=[{"player_id": 1, "player_name": "alice", "cards": ["A"], "type": "pair"}],
        table_cards=None,
        current_turn_index=5,
    )

    player = SimpleNamespace(id=2, name="bob")
    target_player = SimpleNamespace(id=1, name="alice")

    # Mano ya completa (6 cartas) para evitar repuesto automático
    hand = SimpleNamespace(cards=["c1", "c2", "c3", "c4", "c5", "c6"])

    # Llamada: sin session, sin preferred_source -> no intentará reponer
    res = await perform_steal(game, hand, player, target_player, set_index=0, preferred_source=None, draft_index=None, session=None)

    # No se dibujó nada
    assert res["drawn"] == []

    # Se añadió entrada en table_cards
    assert isinstance(game.table_cards, list)
    assert any(tc.get("card") == "Another Victim" and tc.get("player_id") == player.id for tc in game.table_cards)

    # Cambió la fase del juego
    assert getattr(game, "turn_phase", None) == "discard_and_end_turn"

    # El set ahora debería pertenecer al nuevo player
    assert game.played_sets[0]["player_id"] == player.id
