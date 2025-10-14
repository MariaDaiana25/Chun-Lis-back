import pytest
from unittest.mock import AsyncMock, MagicMock
from app.services.game_service import finish_game_logic
from app.models.game_model import Game

from app.models.player_model import Player
from app.models.hand_model import Hand

@pytest.mark.asyncio
@pytest.mark.parametrize("num_jugadores, asesino_id, expected_winner", [
    (2, 1, "Jugador1"),
    (3, 2, "Jugador2"),
    (4, 3, "Jugador3"),
    (5, 4, "Jugador4"),
    (6, 5, "Jugador5"),
])

async def test_finish_game_logic(num_jugadores, asesino_id, expected_winner):
    # Inicialización: jugadores, mazo vacío y reparto de secretos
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


    # Crear manos asociadas a los jugadores (usando el modelo real Hand)
    manos = []
    for jugador in jugadores:
        hand = Hand(game_id="test_game", player_id=jugador.id)
        manos.append(hand)

    mock_session = AsyncMock()
    mock_result_game = MagicMock()
    mock_result_game.scalars.return_value.first.return_value = game

    # Simula la consulta a la base de datos para obtener los jugadores y manos de la partida
    mock_result_players = MagicMock()
    mock_result_players.scalars.return_value.all.return_value = jugadores
    mock_result_hands = MagicMock()
    mock_result_hands.scalars.return_value.all.return_value = manos

    def execute_side_effect(query):
        # Para select(Player) y select(Hand) ORM
        if hasattr(query, 'column_descriptions'):
            entities = [d['entity'] for d in query.column_descriptions if d['entity']]
            if any(getattr(e, '__name__', '') == 'Player' for e in entities):
                return mock_result_players
            if any(getattr(e, '__name__', '') == 'Hand' for e in entities):
                return mock_result_hands
        # Fallback para selects por string
        if hasattr(query, 'where') and 'Player' in str(query):
            return mock_result_players
        if hasattr(query, 'where') and 'Hand' in str(query):
            return mock_result_hands
        return mock_result_game
    mock_session.execute.side_effect = execute_side_effect

    # El asesino es el jugador con id = asesino_id
    mock_session.get.return_value = next(j for j in jugadores if j.id == asesino_id)        
    mock_session.delete = AsyncMock()

    result = await finish_game_logic("test_game", mock_session)
    assert result["winner"] == expected_winner
    assert result["reason"] == "The Murderer Escapes!"
    assert result["success"] is True
    assert f"ganador: {expected_winner.lower()}" in result["message"].lower()
    # Se llamó a session.delete con la partida
    mock_session.delete.assert_awaited_with(game)
    # Verificar que las manos fueron eliminadas (se llama a delete para cada mano)
    
    for hand in manos:
        mock_session.delete.assert_any_await(hand)

    # Verificar que todos los jugadores quedan desvinculados de la partida
    for jugador in jugadores:
        assert jugador.game_id is None

