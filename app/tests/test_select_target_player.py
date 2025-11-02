# pylint: disable=missing-function-docstring, wrong-import-position, unused-import

import sys
import os
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from app.services.exceptions import GameError
from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand
from app.schemas.schemas import SelectTargetRequest, SelectTargetResponse
from app.services.game_service import select_target_player_logic

@pytest.mark.asyncio
async def test_select_target_player_success():
    #seleccionar a otro jugador de la partida de forma exitosa
    
    game = Game(id="game1", started=True, max_players=4)
    
    player1 = Player(id=1, name="Fulano", birthdate="2000-01-01", game_id="game1")
    player2 = Player(id=2, name="Mengano", birthdate="2000-01-02", game_id="game1")
    
    game.players = [player1, player2]
    game.turn_order = ["Fulano", "Mengano"] 
    game.current_turn_index = 0  
    
    request = SelectTargetRequest( 
                game_id="game1",
                player_id=1,
                target_id=2
                )
    
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    
    async def mock_get(model, id):
        if model == Player:
            if id == 1:
                return player1
            elif id == 2:
                return player2
        return None
    
    mock_session.get.side_effect = mock_get
    
    response = await select_target_player_logic(request, mock_session)
    assert response.succes == True
    assert response.player_id == 1
    assert response.target_id == 2

#----------------------------------------------------------------------------------------------    
@pytest.mark.asyncio
async def test_select_target_player_game_not_found():
    # la partida no existe
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = None
    mock_session.execute.return_value = mock_result

    request = SelectTargetRequest( 
                game_id="game1",
                player_id=1,
                target_id=2
                )

    with pytest.raises(GameError) as e:
        await select_target_player_logic(request, mock_session)

    assert e.value.code == 404
    assert "partida no encontrada" in str(e.value).lower()
    

#----------------------------------------------------------------------------------------------     
@pytest.mark.asyncio
async def test_select_target_player_game_not_started():
    #la partida no ha comenzado

    game = Game(id="game1", started=False, max_players=4)
    
    player1 = Player(id=1, name="Fulano", birthdate="2000-01-01", game_id="game1")
    player2 = Player(id=2, name="Mengano", birthdate="2000-01-02", game_id="game1")
    
    game.players = [player1, player2]
    game.turn_order = ["Fulano", "Mengano"] 
    game.current_turn_index = 0  
    
    request = SelectTargetRequest( 
                game_id="game1",
                player_id=1,
                target_id=2
                )
    
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    
    async def mock_get(model, id):
        if model == Player:
            if id == 1:
                return player1
            elif id == 2:
                return player2
        return None
    
    mock_session.get.side_effect = mock_get
    
    with pytest.raises(GameError) as e:
        await select_target_player_logic(request, mock_session)

    assert e.value.code == 400
    assert "no ha comenzado" in str(e.value).lower()
    
#----------------------------------------------------------------------------------------------    

@pytest.mark.asyncio
async def test_select_target_player_player_not_found():
    #el jugador que selecciona no está en partida
    
    game = Game(id="game1", started=True, max_players=4)
    
    player1 = Player(id=1, name="Fulano", birthdate="2000-01-01", game_id="game1")
    player2 = Player(id=2, name="Mengano", birthdate="2000-01-02", game_id="game1")
    
    game.players = [player1, player2]
    game.turn_order = ["Fulano", "Mengano"] 
    game.current_turn_index = 0  
    
    request = SelectTargetRequest( 
                game_id="game1",
                player_id=3,
                target_id=2
                )
    
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    
    async def mock_get(model, id):
        if model == Player:
            if id == 1:
                return player1
            elif id == 2:
                return player2
        return None
    
    mock_session.get.side_effect = mock_get
    
    with pytest.raises(GameError) as e:
        await select_target_player_logic(request, mock_session)

    assert e.value.code == 404
    assert "no encontrado" in str(e.value).lower()

#-----------------------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_select_target_player_target_player_not_found():
    #el jugador que selecciona no está en partida
    
    game = Game(id="game1", started=True, max_players=4)
    
    player1 = Player(id=1, name="Fulano", birthdate="2000-01-01", game_id="game1")
    player2 = Player(id=2, name="Mengano", birthdate="2000-01-02", game_id="game1")
    
    game.players = [player1, player2]
    game.turn_order = ["Fulano", "Mengano"] 
    game.current_turn_index = 0  
    
    request = SelectTargetRequest( 
                game_id="game1",
                player_id=1,
                target_id=3
                )
    
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    
    async def mock_get(model, id):
        if model == Player:
            if id == 1:
                return player1
            elif id == 2:
                return player2
        return None
    
    mock_session.get.side_effect = mock_get
    
    with pytest.raises(GameError) as e:
        await select_target_player_logic(request, mock_session)

    assert e.value.code == 404
    assert "jugador (target)" in str(e.value).lower()
    

#-----------------------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_select_target_player_cannot_apply_self():
    #el jugador que es seleccionado no está en partida
    
    game = Game(id="game1", started=True, max_players=4)
    
    player1 = Player(id=1, name="Fulano", birthdate="2000-01-01", game_id="game1")
    player2 = Player(id=2, name="Mengano", birthdate="2000-01-02", game_id="game1")
    
    game.players = [player1, player2]
    game.turn_order = ["Fulano", "Mengano"] 
    game.current_turn_index = 0  
    
    request = SelectTargetRequest( 
                game_id="game1",
                player_id=1,
                target_id=1
                )
    
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    
    async def mock_get(model, id):
        if model == Player:
            if id == 1:
                return player1
            elif id == 2:
                return player2
        return None
    
    mock_session.get.side_effect = mock_get
    
    with pytest.raises(GameError) as e:
        await select_target_player_logic(request, mock_session)

    assert e.value.code == 400
    assert "contra ti" in str(e.value).lower()
    

#-----------------------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_select_target_player_not_turn():
    #el jugador que selecciona no tiene el turno
    
    game = Game(id="game1", started=True, max_players=4)
    
    player1 = Player(id=1, name="Fulano", birthdate="2000-01-01", game_id="game1")
    player2 = Player(id=2, name="Mengano", birthdate="2000-01-02", game_id="game1")
    
    game.players = [player1, player2]
    game.turn_order = ["Fulano", "Mengano"] 
    game.current_turn_index = 1  
    
    request = SelectTargetRequest( 
                game_id="game1",
                player_id=1,
                target_id=2
                )
    
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    
    async def mock_get(model, id):
        if model == Player:
            if id == 1:
                return player1
            elif id == 2:
                return player2
        return None
    
    mock_session.get.side_effect = mock_get
    
    with pytest.raises(GameError) as e:
        await select_target_player_logic(request, mock_session)

    assert e.value.code == 403
    assert "turno" in str(e.value).lower()