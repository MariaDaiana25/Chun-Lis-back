# pylint: disable=missing-function-docstring, wrong-import-position, unused-import

"""
Tests para la funcionalidad de tomar cartas del mazo en el juego.

Este test valida la funcionalidad de tomar cartas específicas del mazo (no necesariamente la superior).
No corresponde al endpoint principal de levantar la carta superior del mazo (se encuentra en test_draw_from_deck.py).
Se mantiene para cubrir reglas avanzadas o futuras variantes del juego donde se permita elegir cartas concretas.
"""

import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi import HTTPException

from app.schemas.card_schema import DrawCardRequest
from app.services.card_service import tomar_carta
from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand


@pytest.mark.asyncio
async def test_draw_card_success():
    #Tomar carta exitosamente 

    game_ = Game(id="game1", started=True, max_players=4, 
                 deck=["carta_1", "carta_2", "carta_3"], draw_cards=[])
    game_.players = [Player(id=1,name="Fulano", birthdate="2000-01-01", game_id="game1")]
    hand_ = Hand(id=1, player_id=1, game_id="game1", cards=[])

    request=DrawCardRequest(
        player_id=1,
        game_id="game1",
        card_ids=["carta_1"]
    )

    mock_session = AsyncMock()

    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = game_

    mock_result_hand = MagicMock()
    mock_result_hand.scalars.return_value.first.return_value = hand_

    mock_session.execute.side_effect = [mock_result_game, mock_result_hand]

    mock_session.get.return_value = game_.players[0]

    mock_session.commit = AsyncMock()
    mock_session.add = MagicMock()

    with patch("app.services.hand_service.manager.broadcast", new_callable=AsyncMock) as mock_broadcast:
        response = await tomar_carta(request, mock_session)

        assert response.player_id == 1
        assert "carta_1" in response.player_hand
        assert response.draw_cards == ["carta_1"]
        assert response.remaining_deck == 2

        mock_broadcast.assert_awaited_once_with("game1",{
            "event": "draw_cards",
            "game_id": "game1",
            "player_id": 1,
            "player_name": "Fulano",
            "card_ids": ["carta_1"],
            "cards_discarded_count": 1,
            "remaining_in_deck": 2
        })
    
#----------------------------------------------------------------------------------------------    
@pytest.mark.asyncio
async def test_draw_card_game_not_started():
    #la partida no ha comenzado

    game_ = Game(id="game1", started=False, max_players=4, 
                 deck=["carta_1", "carta_2", "carta_3"], draw_cards=[])
    game_.players = [Player(id=1,name="Fulano", birthdate="2000-01-01", game_id="game1")]
    hand_ = Hand(id=1, player_id=1, game_id="game1", cards=[])

    request=DrawCardRequest(
        player_id=1,
        game_id="game1",
        card_ids=["carta_1"]
    )

    mock_session = AsyncMock()

    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = game_

    mock_session.execute.return_value = mock_result_game
    mock_session.get.return_value = game_.players[0]

    mock_session.commit = AsyncMock()
    mock_session.add = MagicMock()

    with patch("app.services.hand_service.manager.broadcast", new_callable=AsyncMock):
        with pytest.raises(HTTPException) as e:
            await tomar_carta(request, mock_session)

    assert e.value.status_code == 400
    assert "no ha comenzado" in e.value.detail.lower()
    
#----------------------------------------------------------------------------------------------    

@pytest.mark.asyncio
async def test_draw_card_player_not_in_game():
    #El jugador no está en la partida

    game_ = Game(id="game1", started=True, max_players=4, 
                 deck=["carta_1", "carta_2", "carta_3"], draw_cards=[])
    game_.players = []
    hand_ = Hand(id=1, player_id=1, game_id="game1", cards=[])

    request=DrawCardRequest(
        player_id=1,
        game_id="game1",
        card_ids=["carta_1"]
    )

    mock_session = AsyncMock()

    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = game_

    mock_result_hand = MagicMock()
    mock_result_hand.scalars.return_value.first.return_value = hand_

    mock_session.execute.side_effect = [mock_result_game, mock_result_hand]

    mock_session.get.return_value = None

    with pytest.raises(HTTPException) as e:
        await tomar_carta(request, mock_session)

    assert e.value.status_code == 404
    assert "jugador" in e.value.detail.lower()


#-------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_draw_card_hand_not_found():
    #mano no encontrada

    game_ = Game(id="game1", started=True, max_players=4, 
                 deck=["carta_1", "carta_2", "carta_3"], draw_cards=[])
    game_.players = [Player(id=1,name="Fulano", birthdate="2000-01-01", game_id="game1")]

    request=DrawCardRequest(
        player_id=1,
        game_id="game1",
        card_ids=["carta_1"]
    )

    mock_session = AsyncMock()

    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = game_

    mock_result_hand = MagicMock()
    mock_result_hand.scalars.return_value.first.return_value = None

    mock_session.execute.side_effect = [mock_result_game, mock_result_hand]

    mock_session.get.return_value = game_.players[0]

    mock_session.commit = AsyncMock()
    mock_session.add = MagicMock()

    with pytest.raises(HTTPException) as e:
        await tomar_carta(request, mock_session)

    assert e.value.status_code == 404
    assert "mano no encontrada" in e.value.detail.lower()

#-------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_draw_card_take_at_least_one_card():
    #no toma cartas, debe tomar al menos una

    game_ = Game(id="game1", started=True, max_players=4, 
                 deck=["carta_1", "carta_2", "carta_3"], draw_cards=[])
    game_.players = [Player(id=1,name="Fulano", birthdate="2000-01-01", game_id="game1")]
    hand_ = Hand(id=1, player_id=1, game_id="game1", cards=[])

    request=DrawCardRequest(
        player_id=1,
        game_id="game1",
        card_ids=[]
    )

    mock_session = AsyncMock()

    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = game_

    mock_result_hand = MagicMock()
    mock_result_hand.scalars.return_value.first.return_value = hand_

    mock_session.execute.side_effect = [mock_result_game, mock_result_hand]

    mock_session.get.return_value = game_.players[0]

    mock_session.commit = AsyncMock()
    mock_session.add = MagicMock()

    with pytest.raises(HTTPException) as e:
        await tomar_carta(request, mock_session)

    assert e.value.status_code == 400
    assert "tomar" in e.value.detail.lower()

#-------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_draw_card_not_enought_cards():
    #sin suficientes cartas

    game_ = Game(id="game1", started=True, max_players=4, 
                 deck=["carta_1"], draw_cards=[])
    game_.players = [Player(id=1,name="Fulano", birthdate="2000-01-01", game_id="game1")]
    hand_ = Hand(id=1, player_id=1, game_id="game1", cards=[])

    request=DrawCardRequest(
        player_id=1,
        game_id="game1",
        card_ids=["carta_1", "carta_2"]
    )

    mock_session = AsyncMock()

    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = game_

    mock_result_hand = MagicMock()
    mock_result_hand.scalars.return_value.first.return_value = hand_

    mock_session.execute.side_effect = [mock_result_game, mock_result_hand]

    mock_session.get.return_value = game_.players[0]

    mock_session.commit = AsyncMock()
    mock_session.add = MagicMock()

    with pytest.raises(HTTPException) as e:
        await tomar_carta(request, mock_session)

    assert e.value.status_code == 400
    assert "suficientes" in e.value.detail.lower()

#-------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_draw_card_empty_deck():
    #el mazo está vacío

    game_ = Game(id="game1", started=True, max_players=4, 
                 deck=[], draw_cards=[])
    game_.players = [Player(id=1,name="Fulano", birthdate="2000-01-01", game_id="game1")]
    hand_ = Hand(id=1, player_id=1, game_id="game1", cards=[])

    request=DrawCardRequest(
        player_id=1,
        game_id="game1",
        card_ids=["carta_1"]
    )

    mock_session = AsyncMock()

    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = game_

    mock_result_hand = MagicMock()
    mock_result_hand.scalars.return_value.first.return_value = hand_

    mock_session.execute.side_effect = [mock_result_game, mock_result_hand]

    mock_session.get.return_value = game_.players[0]

    mock_session.commit = AsyncMock()
    mock_session.add = MagicMock()

    with pytest.raises(HTTPException) as e:
        await tomar_carta(request, mock_session)

    assert e.value.status_code == 400
    assert "sin suficientes cartas en el mazo" in e.value.detail.lower()