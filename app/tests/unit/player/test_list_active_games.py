import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.exceptions import GameError
from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand
from app.schemas.schemas import ActiveGameRequest, ActiveGameResponse, ActiveGameInfo
from app.services.player_service import list_active_games_logic

@pytest.mark.asyncio
async def test_list_active_games_success():
    #Listar partidas activas de manera exitosa
    player = Player(id=1, name="Fulano", birthdate="2000-01-01")
    
    game_1 = Game(id="game_1", started=True, finished=False, max_players=4, 
                  turn_order=["Fulano", "Mengano"], current_turn_index=0)
    game_1.players = [player]
    
    game_2 = Game(id="game_2", started=False, finished=False, max_players=4, 
                  turn_order=["Fulano", "Mengano"], current_turn_index=0)
    game_2.players = [player]
    
    mock_session = AsyncMock()
    mock_session.get.return_value = player
    
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [game_1, game_2]
    mock_session.execute.return_value = mock_result
    
    request = ActiveGameRequest(player_id=1)
    
    response = await list_active_games_logic(request, mock_session)
    
    ids = [g.game_id for g in response.active_games]
    assert "game_1" in ids and "game_2" in ids

    started_states = {g.game_id: g.status for g in response.active_games}
    assert started_states["game_1"] is True
    assert started_states["game_2"] is False

    turn_holders = {g.game_id: g.actual_player_turn for g in response.active_games}
    assert turn_holders["game_1"] == "Fulano"
    assert turn_holders["game_2"] == "Fulano"
    
#----------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_list_active_games_player_not_exist():
    #Listar partidas activas pero el jugador no existe
    request = ActiveGameRequest(player_id=1)
    
    mock_session = AsyncMock()
    mock_session.get.return_value = None
    
    with pytest.raises(GameError) as e:
        await list_active_games_logic(request, mock_session)

    assert e.value.code == 404
    assert "no encontrado" in str(e.value).lower()
    
#------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_list_active_games_other_player_games():
    #Listar partidas activas pero el jugador intenta acceder a la lista de otro jugador
    request = ActiveGameRequest(player_id=1)
    
    player = Player(id=2, name="Mengano", birthdate="2000-01-01", game_id="game_1")
    
    mock_session = AsyncMock()
    mock_session.get.return_value = player
    
    with pytest.raises(GameError) as e:
        await list_active_games_logic(request, mock_session)

    assert e.value.code == 403
    assert "no coincide" in str(e.value).lower()
    
#-------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_list_active_games_finished_game():
    #Listar partidas activas pero el jugador sigue conectado en una partida finalzada
    player = Player(id=1, name="Fulano", birthdate="2000-01-01")

    game = Game(
        id="game_1",
        started=True,
        finished=True,
        max_players=4,
        turn_order=["Fulano"],
        current_turn_index=0
    )
    game.players = [player]
    player.game_id = "game_1"

    mock_session = AsyncMock()
    mock_session.get.return_value = player

    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [game]
    mock_session.execute.return_value = mock_result

    request = ActiveGameRequest(player_id=1)

    with pytest.raises(GameError) as e:
        await list_active_games_logic(request, mock_session)

    assert e.value.code == 503
    assert "finalizada" in str(e.value).lower()
