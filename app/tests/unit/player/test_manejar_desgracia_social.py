import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.exceptions import GameError
from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand
from app.schemas.schemas import SocialDisgraceRequest, SocialDisgraceResponse
from app.services.game_service import manage_social_disgrace_logic

@pytest.mark.asyncio
async def test_enter_social_disgrace_success():
    #Entrar en el estado de desgracia social de manera exitosa
    game = Game(id="game1", started=True, max_players=4, secretos_por_jugador={"1": []})
    player = Player(id=1, name="Fulano", game_id="game1", is_in_social_disgrace=False)
    
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.get.return_value = player
    
    request = SocialDisgraceRequest(game_id="game1", player_id=1, card_played= None)
    response = await manage_social_disgrace_logic("Enter", request, mock_session)
    
    assert response.social_disgrace == True
    assert response.player_id == 1
    
#-----------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_exit_social_disgrace_success():
    #Salir del estado de desgracia social de manera exitosa
    game = Game(id="game1", started=True, max_players=4, secretos_por_jugador={"1": ["SomeSecret"]})
    player = Player(id=1, name="Fulano", game_id="game1", is_in_social_disgrace=True)
    
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.get.return_value = player
    
    request = SocialDisgraceRequest(game_id="game1", player_id=1, card_played= None)
    response = await manage_social_disgrace_logic("Exit", request, mock_session)
    
    assert response.social_disgrace == False
    assert response.player_id == 1
    
#-----------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_play_social_disgrace_success():
    #Jugar en el estado de desgracia social de manera exitosa
    game = Game(id="game1", started=True, max_players=4, secretos_por_jugador={"1": ["SomeSecret"]})
    player = Player(id=1, name="Fulano", game_id="game1", is_in_social_disgrace=True)
    
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.get.return_value = player
    
    request = SocialDisgraceRequest(game_id="game1", player_id=1, card_played= "Not So Fast")
    response = await manage_social_disgrace_logic("Play", request, mock_session)
    
    assert response.social_disgrace == True
    assert response.player_id == 1
    
#-----------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_already_in_social_disgrace():
    #Entrar en el estado de desgracia social falla porque ya estaba en la misma
    game = Game(id="game1", started=True, max_players=4, secretos_por_jugador={"1": ["SomeSecret"]})
    player = Player(id=1, name="Fulano", game_id="game1", is_in_social_disgrace=True)
    
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.get.return_value = player
    
    request = SocialDisgraceRequest(game_id="game1", player_id=1, card_played= None)
    
    with pytest.raises(GameError) as e:
        await manage_social_disgrace_logic("Enter", request, mock_session)

    assert e.value.code == 409
    assert "está en desgracia social" in str(e.value).lower()
    
#-----------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_secrets_in_social_disgrace():
    #Entrar en el estado de desgracia social falla porque tiene secretos
    game = Game(id="game1", started=True, max_players=4, secretos_por_jugador={"1": ["SomeSecret"]})
    player = Player(id=1, name="Fulano", game_id="game1", is_in_social_disgrace=False)
    
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.get.return_value = player
    
    request = SocialDisgraceRequest(game_id="game1", player_id=1, card_played= None)
    
    with pytest.raises(GameError) as e:
        await manage_social_disgrace_logic("Enter", request, mock_session)

    assert e.value.code == 422
    assert "no puedes entrar" in str(e.value).lower()
    
#-----------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_already_no_social_disgrace():
    #Salir del estado de desgracia social falla porque no estaba en desgracia social
    game = Game(id="game1", started=True, max_players=4, secretos_por_jugador={"1": []})
    player = Player(id=1, name="Fulano", game_id="game1", is_in_social_disgrace=False)
    
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.get.return_value = player
    
    request = SocialDisgraceRequest(game_id="game1", player_id=1, card_played= None)
    
    with pytest.raises(GameError) as e:
        await manage_social_disgrace_logic("Exit", request, mock_session)

    assert e.value.code == 409
    assert "no está en desgracia social" in str(e.value).lower()
    
#-----------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_no_secrets_social_disgrace():
    #Salir del estado de desgracia social falla porque no tiene secretos
    game = Game(id="game1", started=True, max_players=4, secretos_por_jugador={"1": []})
    player = Player(id=1, name="Fulano", game_id="game1", is_in_social_disgrace=True)
    
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.get.return_value = player
    
    request = SocialDisgraceRequest(game_id="game1", player_id=1, card_played= None)
    
    with pytest.raises(GameError) as e:
        await manage_social_disgrace_logic("Exit", request, mock_session)

    assert e.value.code == 422
    assert "no puedes salir" in str(e.value).lower()
    
#-----------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_social_disgrace_accomplice():
    #Salir del estado de desgracia social falla porque eres complice 
    game = Game(id="game1", started=True, max_players=4, secretos_por_jugador={"1": ["Accomplice"]})
    player = Player(id=1, name="Fulano", game_id="game1", is_in_social_disgrace=True)
    
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.get.return_value = player
    
    request = SocialDisgraceRequest(game_id="game1", player_id=1, card_played= None)
    
    with pytest.raises(GameError) as e:
        await manage_social_disgrace_logic("Exit", request, mock_session)

    assert e.value.code == 422
    assert "cómplice" in str(e.value).lower()
    

#-----------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_play_no_social_disgrace_success():
    #Jugar en el estado de desgracia social falla porque no estaba en desgracia
    game = Game(id="game1", started=True, max_players=4, secretos_por_jugador={"1": ["SomeSecret"]})
    player = Player(id=1, name="Fulano", game_id="game1", is_in_social_disgrace=False)
    
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.get.return_value = player
    
    request = SocialDisgraceRequest(game_id="game1", player_id=1, card_played= "Not So Fast")
    
    with pytest.raises(GameError) as e:
        await manage_social_disgrace_logic("Play", request, mock_session)

    assert e.value.code == 422
    assert "no está en desgracia social" in str(e.value).lower()
    
#-----------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_play_random_card_in_social_disgrace_success():
    #Jugar en el estado de desgracia social falla porque juega una carta que no era Not So Fast
    game = Game(id="game1", started=True, max_players=4, secretos_por_jugador={"1": ["SomeSecret"]})
    player = Player(id=1, name="Fulano", game_id="game1", is_in_social_disgrace=True)
    
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    mock_session.get.return_value = player
    
    request = SocialDisgraceRequest(game_id="game1", player_id=1, card_played= "Random")
    
    with pytest.raises(GameError) as e:
        await manage_social_disgrace_logic("Play", request, mock_session)

    assert e.value.code == 409
    assert "no puedes jugar esta carta" in str(e.value).lower()