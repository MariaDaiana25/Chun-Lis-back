import pytest
from unittest.mock import AsyncMock, MagicMock
from app.services.helpers.events.devious import play_social_faux_pas_logic
from app.models.game_model import Game
from app.models.player_model import Player
from app.services.exceptions import GameError
from app.schemas.card_schema import SocialFauxPasRequest, SocialFauxPasResponse

@pytest.mark.asyncio
async def test_play_social_faux_pas_success():
    game = Game(id="game1", started=True, turn_order=["Fulano"], current_turn_index=0)
    player = Player(id=1, name="Fulano", game_id="game1")
    target = Player(id=2, name="Mengano", game_id="game1")
    game.secretos_por_jugador = {"2": ["Secret1", "Secret2"]}

    request = SocialFauxPasRequest(game_id="game1", player_id=1, target_id=2, social_faux_pas_id="card123")

    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result

    async def mock_get(model, id):
        if id == 1: return player
        if id == 2: return target
        return None
    mock_session.get.side_effect = mock_get

    response = await play_social_faux_pas_logic(request, mock_session)

    assert response.success is True
    assert response.player_id == 1
    assert response.target_id == 2
    assert response.revealed_card_id == "Secret1"

#---------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_play_social_faux_pas_target_no_secrets():
    game = Game(id="game1", started=True, turn_order=["Fulano"], current_turn_index=0)
    player = Player(id=1, name="Fulano", game_id="game1")
    target = Player(id=2, name="Mengano", game_id="game1")
    game.secretos_por_jugador = {"2": []}

    request = SocialFauxPasRequest(game_id="game1", player_id=1, target_id=2, social_faux_pas_id="card123")

    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result

    async def mock_get(model, id):
        if id == 1: return player
        if id == 2: return target
        return None
    mock_session.get.side_effect = mock_get

    with pytest.raises(GameError) as e:
        await play_social_faux_pas_logic(request, mock_session)
    assert e.value.code == 400
    assert "no tiene más cartas" in str(e.value).lower()
