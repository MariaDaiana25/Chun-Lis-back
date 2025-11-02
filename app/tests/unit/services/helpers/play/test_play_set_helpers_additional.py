import pytest
from unittest.mock import MagicMock

from app.tests.mocks.play_set_factories import make_player, make_hand, make_game
from app.services.helpers.play.play_set_helpers import (
    process_existing_set,
    replenish_hand_async,
)
from app.schemas.schemas import PlaySetRequest
from app.services.exceptions import GameError


@pytest.mark.asyncio
async def test_process_existing_set_raises_when_no_played_sets():
    player = make_player(1, "P1", "g1")
    hand = make_hand(1, "g1", cards=["C1", "C2", "C3", "C4", "C5", "C6"]) 
    game = make_game("g1", players=[player], deck=[], played_sets=[])
    request = PlaySetRequest(game_id=game.id, player_id=player.id, card_ids=["X"])

    with pytest.raises(GameError) as excinfo:
        await process_existing_set(game, hand, player, request, non_jokers=["X"], jokers=[], target_idx=0, session=None)

    assert excinfo.value.code == 409


@pytest.mark.asyncio
async def test_process_existing_set_invalid_target_idx_raises():
    player = make_player(1, "P1", "g1")
    hand = make_hand(1, "g1", cards=["C1"]) 
    target_set = {"type": "Mr Satterthwaite", "player_id": player.id, "cards": []}
    game = make_game("g1", players=[player], deck=[], played_sets=[target_set])
    request = PlaySetRequest(game_id=game.id, player_id=player.id, card_ids=["X"]) 

    with pytest.raises(GameError) as excinfo:
        await process_existing_set(game, hand, player, request, non_jokers=["X"], jokers=[], target_idx=5, session=None)

    assert excinfo.value.code == 409


@pytest.mark.asyncio
async def test_process_existing_set_rejects_jokers():
    player = make_player(1, "P1", "g1")
    hand = make_hand(1, "g1", cards=["C1"]) 
    target_set = {"type": "Mr Satterthwaite", "player_id": player.id, "cards": []}
    game = make_game("g1", players=[player], deck=[], played_sets=[target_set])
    request = PlaySetRequest(game_id=game.id, player_id=player.id, card_ids=["JOKER"]) 

    with pytest.raises(GameError) as excinfo:
        await process_existing_set(game, hand, player, request, non_jokers=[], jokers=["JOKER"], target_idx=0, session=None)

    assert excinfo.value.code == 400


@pytest.mark.asyncio
async def test_process_existing_set_add_to_own_set_invalid_type_raises():
    player = make_player(1, "P1", "g1")
    hand = make_hand(1, "g1", cards=["A", "B", "C", "D", "E", "F"]) 
    target_set = {"type": "Hercule Poirot", "player_id": player.id, "cards": ["Hercule Poirot"]}
    game = make_game("g1", players=[player], deck=[], played_sets=[target_set])
    request = PlaySetRequest(game_id=game.id, player_id=player.id, card_ids=["Miss Marple"]) 

    with pytest.raises(GameError) as excinfo:
        await process_existing_set(game, hand, player, request, non_jokers=["Miss Marple"], jokers=[], target_idx=0, session=None)

    assert excinfo.value.code == 400


@pytest.mark.asyncio
async def test_process_existing_set_tommy_tuppence_compatibility(monkeypatch):
    # owner adds Tuppence to a Tommy set - should be allowed
    player = make_player(1, "P1", "g1")
    hand = make_hand(1, "g1", cards=["Tuppence Beresford", "C2", "C3", "C4", "C5", "C6"]) 
    target_set = {"type": "Tommy Beresford", "player_id": player.id, "cards": ["Tommy Beresford"]}
    game = make_game("g1", players=[player], deck=[], played_sets=[target_set])
    request = PlaySetRequest(game_id=game.id, player_id=player.id, card_ids=["Tuppence Beresford"]) 

    # patch add_cards_to_own_set to perform predictable mutation
    def fake_add_cards(game_arg, hand_arg, t_set, card_ids):
        t_set["cards"].extend(card_ids)
        for c in card_ids:
            try:
                hand_arg.cards.remove(c)
            except ValueError:
                pass

    monkeypatch.setattr("app.services.helpers.play.play_set_helpers.add_cards_to_own_set", fake_add_cards)

    result = await process_existing_set(game, hand, player, request, non_jokers=["Tuppence Beresford"], jokers=[], target_idx=0, session=None)

    assert result["action"] == "add_to_own_set"
    assert "Tuppence Beresford" in target_set["cards"]


@pytest.mark.asyncio
async def test_replenish_hand_async_deck_only(monkeypatch):
    calls = {"n": 0}

    async def fake_draw_from_deck(game_id, req, session):
        calls["n"] += 1
        m = MagicMock()
        m.added_card = f"deck_card_{calls['n']}"
        return m

    monkeypatch.setattr("app.services.helpers.play.play_set_helpers.draw_from_deck", fake_draw_from_deck)

    drawn = await replenish_hand_async("g1", 1, session=None, needed=3, preferred_source=None)

    assert drawn == ["deck_card_1", "deck_card_2", "deck_card_3"]


@pytest.mark.asyncio
async def test_replenish_hand_async_draft_only(monkeypatch):
    calls = {"n": 0}

    async def fake_take_from_draft(req, session):
        calls["n"] += 1
        m = MagicMock()
        m.taken_card = f"draft_card_{calls['n']}"
        return m

    monkeypatch.setattr("app.services.game_service.take_card_from_draft_logic", fake_take_from_draft)

    drawn = await replenish_hand_async("g1", 1, session=None, needed=2, preferred_source='draft', draft_indexes=[0, 1])

    assert drawn == ["draft_card_1", "draft_card_2"]
