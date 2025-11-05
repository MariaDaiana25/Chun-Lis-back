"""
Tests para event_service.play_event_card_logic()

Estos tests verifican la capa de servicio de eventos (service layer).
Para tests del orchestrator, ver: tests/unit/services/helpers/events/test_event_orchestrator.py
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.schemas.event_schema import PlayEventRequest, PlayEventResponse
from app.services.event_service import play_event_card_logic
from app.services.exceptions import GameError


@pytest.mark.asyncio
async def test_play_event_card_logic_calls_orchestrate_event():
    """El service layer debe delegar correctamente al orchestrator."""
    # Arrange
    mock_session = AsyncMock()
    request = PlayEventRequest(
        player_id=1,
        game_id="game-123",
        event_card_name="Early train to Paddington",
        extra_data={}
    )
    
    mock_result = {
        "success": True,
        "message": "Evento aplicado correctamente",
        "event_card_name": "Early train to Paddington",
        "effect_applied": {"cards_moved": 6}
    }
    
    # Act
    with patch('app.services.event_service.orchestrate_event', new_callable=AsyncMock) as mock_orchestrate:
        mock_orchestrate.return_value = mock_result
        
        response = await play_event_card_logic(request, mock_session)
    
    # Assert
    mock_orchestrate.assert_awaited_once_with(
        player_id=1,
        game_id="game-123",
        event_card_name="Early train to Paddington",
        extra_data={},
        session=mock_session
    )
    assert isinstance(response, PlayEventResponse)
    assert response.success is True


@pytest.mark.asyncio
async def test_play_event_card_logic_normalizes_none_extra_data():
    """El service layer debe convertir extra_data=None a dict vacío."""
    # Arrange
    mock_session = AsyncMock()
    request = PlayEventRequest(
        player_id=1,
        game_id="game-123",
        event_card_name="Early train to Paddington",
        extra_data=None  # None en lugar de {}
    )
    
    mock_result = {
        "success": True,
        "message": "Evento aplicado correctamente",
        "event_card_name": "Early train to Paddington",
        "effect_applied": {}
    }
    
    # Act
    with patch('app.services.event_service.orchestrate_event', new_callable=AsyncMock) as mock_orchestrate:
        mock_orchestrate.return_value = mock_result
        
        await play_event_card_logic(request, mock_session)
    
    # Assert - verificar que pasó {} en lugar de None
    call_kwargs = mock_orchestrate.call_args.kwargs
    assert call_kwargs["extra_data"] == {}


@pytest.mark.asyncio
async def test_play_event_card_logic_propagates_game_error():
    """El service layer debe propagar GameError del orchestrator."""
    # Arrange
    mock_session = AsyncMock()
    request = PlayEventRequest(
        player_id=1,
        game_id="game-123",
        event_card_name="Early train to Paddington",
        extra_data={}
    )
    
    # Act & Assert
    with patch('app.services.event_service.orchestrate_event', new_callable=AsyncMock) as mock_orchestrate:
        mock_orchestrate.side_effect = GameError("Partida no encontrada", code=404)
        
        with pytest.raises(GameError) as exc:
            await play_event_card_logic(request, mock_session)
        
        assert "no encontrada" in str(exc.value).lower()
