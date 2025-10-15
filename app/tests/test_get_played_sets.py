# pylint: disable=missing-function-docstring, wrong-import-position, unused-import

import sys
import os
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from app.services.exceptions import GameError
from app.models.game_model import Game
from app.services.game_service import get_played_sets_logic

@pytest.mark.asyncio
async def test_get_played_sets_success():
    #ver sets jugados durante la partida de forma exitosa
    
    game = Game(id = "game1", started = True, played_sets=[
                                        {"cards": ["Hercule Poirot", "Hercule Poirot", "Harley Quin Wildcard"]},
                                            {"cards": ["Miss Marple", "Miss Marple", "Miss Marple"]}])
    
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result
    
    response = await get_played_sets_logic ("game1", mock_session)
    assert response["game_id"] == "game1"
    assert response["played_sets"][0]["cards"]  == ["Hercule Poirot", "Hercule Poirot", "Harley Quin Wildcard"]
    assert response["played_sets"][1]["cards"]  == ["Miss Marple", "Miss Marple", "Miss Marple"]
    
#---------------------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_played_sets_no_sets():
    # no hay sets jugados en esta partida
    game_ = Game(id="game1", started=True, played_sets=[])

    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = game_
    mock_session.execute.return_value = mock_result

    response = await get_played_sets_logic("game1", mock_session)

    assert response == {"game_id": "game1", "played_sets": []}
    
#-----------------------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_played_sets_game_not_found():
    # la partida no existe
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = None
    mock_session.execute.return_value = mock_result

    with pytest.raises(GameError) as e:
        await get_played_sets_logic("game1", mock_session)

    assert e.value.code == 404
    assert "partida no encontrada" in str(e.value).lower()

#-------------------------------------------------------------------------------------------------------------------------------