import pytest
from unittest.mock import AsyncMock, MagicMock
from app.services.game_service import take_card_from_draft_logic, end_turn_logic
from app.schemas.schemas import TakeDraftCardRequest, EndTurnRequest
from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand

@pytest.mark.asyncio
async def test_draft_action_and_end_turn_flow():
    # Se inicia el test: juego, jugador y mano listos.
    game = Game(id="game1", started=True, max_players=4, deck=["C1", "C2", "C3", "C4"], draft_deck=["D1", "D2", "D3"], turn_phase="main_action", turn_order=["Ana"], current_turn_index=0)
    player = Player(id=1, name="Ana", game_id="game1")
    hand = Hand(id=1, player_id=1, game_id="game1", cards=["A", "B", "C", "D", "E"])
    game.players = [player]

    # Mock session
    mock_session = AsyncMock()
    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = game
    mock_result_hand = MagicMock()
    mock_result_hand.scalars.return_value.first.return_value = hand
    mock_session.execute.side_effect = [mock_result_game, mock_result_hand]
    mock_session.get.return_value = player
    mock_session.commit = AsyncMock()
    mock_session.add = MagicMock()

    # Se levanta del draft
    draft_request = TakeDraftCardRequest(player_id=1, game_id="game1", draft_index=0)
    response = await take_card_from_draft_logic(draft_request, mock_session)
    assert response.taken_card == "D1"
    assert game.turn_phase == "discard_and_end_turn"
    assert len(hand.cards) == 6

    # Se simula descarte antes de terminar el turno
    game.discard_pile = ["descartada"]
    
    # Terminar turno (debería avanzar el turno)
    end_turn_request = EndTurnRequest(player_id=1, game_id="game1")
    mock_session.execute.side_effect = [mock_result_game, mock_result_hand]
    end_response = await end_turn_logic(end_turn_request, mock_session)
    assert end_response.success is True
    assert game.turn_phase == "main_action"

@pytest.mark.asyncio
async def test_draft_action_hand_limit():
    # Se inicia el test: juego y jugador con 6 cartas
    game = Game(id="game2", started=True, max_players=4, deck=["C1", "C2", "C3"], draft_deck=["D1", "D2", "D3"], turn_phase="main_action", turn_order=["Ana"], current_turn_index=0)
    player = Player(id=1, name="Ana", game_id="game2")
    hand = Hand(id=1, player_id=1, game_id="game2", cards=["A", "B", "C", "D", "E", "F"])
    game.players = [player]

    mock_session = AsyncMock()
    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = game
    mock_result_hand = MagicMock()
    mock_result_hand.scalars.return_value.first.return_value = hand
    mock_session.execute.side_effect = [mock_result_game, mock_result_hand]
    mock_session.get.return_value = player
    mock_session.commit = AsyncMock()
    mock_session.add = MagicMock()

    draft_request = TakeDraftCardRequest(player_id=1, game_id="game2", draft_index=0)
    with pytest.raises(Exception) as exc_info:
        await take_card_from_draft_logic(draft_request, mock_session)
    assert "No puedes tomar una carta del draft porque tu mano ya tiene 6 cartas" in str(exc_info.value)
