import pytest
from unittest.mock import AsyncMock, MagicMock
from app.services.game_service import finish_game_logic
from app.models.game_model import Game
from app.models.player_model import Player

@pytest.mark.asyncio
@pytest.mark.parametrize("num_jugadores, asesino_id, expected_winner", [
    (2, 1, "Jugador1"),
    (3, 2, "Jugador2"),
    (4, 3, "Jugador3"),
    (5, 4, "Jugador4"),
    (6, 5, "Jugador5"),
])
async def test_finish_game_logic(num_jugadores, asesino_id, expected_winner):

    # # Inicialización: jugadores, mazo vacío y reparto de secretos
    jugadores = [Player(id = i+1, name=f"Jugador{i+1}", game_id="test_game") for i in range(num_jugadores)]
    secretos_por_jugador = {}
    for jugador in jugadores:
        if jugador.id == asesino_id:
            secretos_por_jugador[jugador.id] = ["You're the Murderer!!"]
        else:
            secretos_por_jugador[jugador.id] = ["Secret"] * 3
    game = Game(id = "test_game", started=True, max_players=num_jugadores)
    game.deck = []  # Mazo principal vacío
    game.discard_pile = ["desc_1", "desc_2"]
    game.secretos_por_jugador = secretos_por_jugador
    game.players = jugadores

    mock_session = AsyncMock()
    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = game
    mock_session.execute.return_value = mock_result_game

    # El asesino es el jugador con id = asesino_id
    mock_session.get.return_value = next(j for j in jugadores if j.id == asesino_id)

    result = await finish_game_logic("test_game", mock_session)
    assert result["winner"] == expected_winner
    assert result["reason"] == "The Murderer Escapes!"
    assert game.finished is True

