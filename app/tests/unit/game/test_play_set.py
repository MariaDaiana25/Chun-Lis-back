import sys
import os
from app.utils.sqlalchemy_safe import safe_flag_modified
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.schemas.schemas import PlaySetRequest
from app.services.game_service import play_set_logic
from app.services.exceptions import GameError
from app.models.game_model import Game
from app.models.hand_model import Hand
from app.models.player_model import Player


@pytest.mark.asyncio
async def test_play_set_logic_creates_set_and_refills_hand(game_and_hand):
    session = game_and_hand["session"]
    game = game_and_hand["game"]
    hand = game_and_hand["hand"]
    player = game_and_hand["player"]

    # Preparar mano y mazo
    hand.cards = ["Mr Satterthwaite", "Harley Quin Wildcard", "Card1", "Card2", "Card3", "Card4"]
    game.deck = ["Card5", "Card6", "Card7", "Card8"]
    game.played_sets = []
    game.players = [player]
    game.turn_order = [player.name]
    game.current_turn_index = 0
    
    # Agregar secretos al jugador para que el efecto de Mr Satterthwaite funcione
    player.secrets = ["Secret1", "Secret2", "Secret3"]
    player.revealed_secrets = []
    game.secretos_por_jugador = {str(player.id): ["Secret1", "Secret2", "Secret3"]}
    game.revealed_secrets = {}

    session.get = AsyncMock(return_value=player)

    request = PlaySetRequest(
        game_id=game.id,
        player_id=player.id,
        card_ids=["Mr Satterthwaite", "Harley Quin Wildcard"],
        effect_target_player_id=player.id,
        effect_secret_index=0,
    )

    from unittest.mock import patch
    with patch("app.utils.websockets_manager.manager.broadcast") as mock_broadcast:
        response = await play_set_logic(request, session)

    # Se debe emitir un evento de broadcast al jugar el set
    mock_broadcast.assert_awaited()

    assert response.success is True
    assert response.message in ("Set jugado correctamente", "Set jugado") or "set" in response.message.lower()
    # Verificar que las cartas jugadas ya no estén en la mano y que se haya registrado el set
    assert "Mr Satterthwaite" not in response.player_hand
    assert "Harley Quin Wildcard" not in response.player_hand
    assert any(s.get("type") == "Mr Satterthwaite" for s in response.played_sets)

@pytest.mark.asyncio
async def test_play_set_logic_error_only_jokers(game_and_hand):
    session = game_and_hand["session"]
    game = game_and_hand["game"]
    hand = game_and_hand["hand"]
    player = game_and_hand["player"]

    # Configurar mano con solo comodines en la jugada solicitada
    hand.cards = ["Harley Quin Wildcard", "Harley Quin Wildcard", "Card1", "Card2", "Card3", "Card4"]

    request = PlaySetRequest(
        game_id=game.id,
        player_id=player.id,
        card_ids=["Harley Quin Wildcard", "Harley Quin Wildcard"],
    )

    from unittest.mock import patch
    with patch("app.utils.websockets_manager.manager.broadcast") as mock_broadcast:
        with pytest.raises(GameError) as excinfo:
            await play_set_logic(request, session)

    # En caso de error no debería haberse hecho broadcast
    mock_broadcast.assert_not_awaited()

    assert "comodines" in str(excinfo.value).lower()

@pytest.mark.asyncio
async def test_play_set_logic_error_card_not_in_hand(game_and_hand):
    session = game_and_hand["session"]
    game = game_and_hand["game"]
    hand = game_and_hand["hand"]
    player = game_and_hand["player"]

    # Mano que no contiene Harley Quin Wildcard
    hand.cards = ["Mr Satterthwaite", "Card1", "Card2", "Card3", "Card4", "Card5"]

    request = PlaySetRequest(
        game_id=game.id,
        player_id=player.id,
        card_ids=["Mr Satterthwaite", "Harley Quin Wildcard"],
    )

    from unittest.mock import patch
    with patch("app.utils.websockets_manager.manager.broadcast"):
        with pytest.raises(GameError) as excinfo:
            await play_set_logic(request, session)

    assert "no posees la carta" in str(excinfo.value).lower()

@pytest.mark.asyncio
async def test_play_set_logic_error_player_not_in_game(game_and_hand):
    session = game_and_hand["session"]
    game = game_and_hand["game"]
    hand = game_and_hand["hand"]
    player = game_and_hand["player"]

    # Eliminar jugador de la partida y simular session.get devolviendo None
    game.players = []
    session.get = AsyncMock(return_value=None)

    request = PlaySetRequest(
        game_id=game.id,
        player_id=player.id,
        card_ids=["Mr Satterthwaite"],
    )

    from unittest.mock import patch
    with patch("app.utils.websockets_manager.manager.broadcast"):
        with pytest.raises(GameError):
            await play_set_logic(request, session)

@pytest.mark.asyncio
async def test_play_set_logic_error_game_not_started(game_and_hand):
    session = game_and_hand["session"]
    game = game_and_hand["game"]
    hand = game_and_hand["hand"]
    player = game_and_hand["player"]

    # Forzar partida no iniciada
    game.started = False
    game.status = "created"
    game.players = [player]
    session.get = AsyncMock(return_value=player)

    request = PlaySetRequest(
        game_id=game.id,
        player_id=player.id,
        card_ids=["Mr Satterthwaite"],
    )

    from unittest.mock import patch
    with patch("app.utils.websockets_manager.manager.broadcast"):
        with pytest.raises(GameError):
            await play_set_logic(request, session)

@pytest.mark.asyncio
async def test_play_set_logic_add_card_to_own_set(game_and_hand):
    session = game_and_hand["session"]
    game = game_and_hand["game"]
    hand = game_and_hand["hand"]
    player = game_and_hand["player"]

    # Preparar set propio existente
    game.played_sets = [{"type": "Mr Satterthwaite", "player_id": player.id, "cards": ["Mr Satterthwaite"]}]
    hand.cards = ["Mr Satterthwaite", "Card1", "Card2", "Card3", "Card4", "Card5"]
    game.players = [player]
    game.turn_order = [player.name]
    game.current_turn_index = 0

    session.get = AsyncMock(return_value=player)

    request = PlaySetRequest(
        game_id=game.id,
        player_id=player.id,
        card_ids=["Mr Satterthwaite"],
        target_set_index=0,
    )

    from unittest.mock import patch
    with patch("app.utils.websockets_manager.manager.broadcast") as mock_broadcast:
        response = await play_set_logic(request, session)

    # Verificar que se emitió un broadcast
    mock_broadcast.assert_awaited()

    assert response.success is True
    assert response.message == "Cartas añadidas a tu set"
    assert "Mr Satterthwaite" not in response.player_hand
    assert any("Mr Satterthwaite" in s.get("cards", []) for s in response.played_sets)

@pytest.mark.asyncio
async def test_play_set_logic_error_add_joker_to_existing_set(game_and_hand):
    session = game_and_hand["session"]
    game = game_and_hand["game"]
    hand = game_and_hand["hand"]
    player = game_and_hand["player"]

    player_name = player.name
    # Preparar mano con joker y set existente propio
    hand.cards = ["Harley Quin Wildcard", "Card1", "Card2", "Card3", "Card4", "Card5"]
    game.played_sets = [{"type": "Mr Satterthwaite", "player_id": player.id, "cards": ["Mr Satterthwaite"]}]
    game.players = [player]
    game.turn_order = [player_name]
    game.current_turn_index = 0

    session.get = AsyncMock(return_value=player)

    request = PlaySetRequest(
        game_id=game.id,
        player_id=player.id,
        card_ids=["Harley Quin Wildcard"],
        target_set_index=0,
    )

    from unittest.mock import patch
    with patch("app.utils.websockets_manager.manager.broadcast") as mock_broadcast:
        with pytest.raises(GameError) as excinfo:
            await play_set_logic(request, session)

    # No debe emitir broadcast ante error
    mock_broadcast.assert_not_awaited()

    assert "comodines" in str(excinfo.value).lower()

@pytest.mark.asyncio
async def test_play_set_logic_error_add_to_nonexistent_set(game_and_hand):
    session = game_and_hand["session"]
    game = game_and_hand["game"]
    hand = game_and_hand["hand"]
    player = game_and_hand["player"]

    # No hay sets en la mesa
    game.played_sets = []
    hand.cards = ["Mr Satterthwaite", "Card1", "Card2", "Card3", "Card4", "Card5"]
    game.players = [player]
    game.turn_order = [player.name]
    game.current_turn_index = 0

    request = PlaySetRequest(
        game_id=game.id,
        player_id=player.id,
        card_ids=["Mr Satterthwaite"],
        target_set_index=1,
    )

    from unittest.mock import patch
    with patch("app.utils.websockets_manager.manager.broadcast"):
        with pytest.raises(GameError):
            await play_set_logic(request, session)

@pytest.mark.asyncio
async def test_play_set_logic_add_ariadne_to_other_player_set(game_and_hand):
    session = game_and_hand["session"]
    game = game_and_hand["game"]
    hand = game_and_hand["hand"]
    player = game_and_hand["player"]

    # Ajustar ids: el fixture crea player id=1, lo cambiamos a 2 y añadimos otro jugador
    other_player = MagicMock(spec=Player)
    other_player.id = 1
    other_player.name = "otro"
    other_player.game_id = game.id
    other_player.secrets = ["Secret1", "Secret2", "Secret3"]
    other_player.revealed_secrets = []

    player.id = 2
    player.name = "Player2"
    player.game_id = game.id
    player.secrets = ["SecretA", "SecretB", "SecretC"]
    player.revealed_secrets = []
    hand.player_id = player.id
    hand.cards = ["Ariadne Oliver", "Card1", "Card2", "Card3", "Card4", "Card5"]

    game.players = [player, other_player]
    game.played_sets = [{
        "player_id": other_player.id,
        "player_name": other_player.name,
        "cards": ["Miss Marple", "Miss Marple", "Miss Marple"],
        "type": "Miss Marple",
    }]
    game.turn_order = [player.name, other_player.name]
    game.current_turn_index = 0

    # Inicializar secretos_por_jugador y revealed_secrets para ambos jugadores
    game.secretos_por_jugador = {
        str(other_player.id): other_player.secrets,
        str(player.id): player.secrets,
    }
    game.revealed_secrets = {
        str(other_player.id): [],
        str(player.id): [],
    }

    # Mock de session.get para devolver el jugador correcto según el id
    async def session_get_side_effect(model, id):
        if id == player.id:
            return player
        elif id == other_player.id:
            return other_player
        return None
    session.get = AsyncMock(side_effect=session_get_side_effect)

    request = PlaySetRequest(
        game_id=game.id,
        player_id=player.id,
        card_ids=["Ariadne Oliver"],
        target_set_index=0,
        effect_target_player_id=other_player.id,
        effect_secret_index=0,
    )

    with patch("app.utils.websockets_manager.manager.broadcast"):
        response = await play_set_logic(request, session)

    assert response.success is True
    assert response.message == "Ariadne añadida al set"
    assert "Ariadne Oliver" not in response.player_hand
    assert any("Ariadne Oliver" in s.get("cards", []) for s in response.played_sets)

@pytest.mark.asyncio
async def test_play_set_logic_add_tommy_to_own_tuppence_set(game_and_hand):
    session = game_and_hand["session"]
    game = game_and_hand["game"]
    hand = game_and_hand["hand"]
    player = game_and_hand["player"]

    # Preparar set propio de Tuppence
    game.played_sets = [{
        "player_id": player.id,
        "player_name": player.name,
        "cards": ["Tuppence Beresford", "Tuppence Beresford"],
        "type": "Tuppence Beresford",
    }]
    hand.cards = ["Tommy Beresford", "Card1", "Card2", "Card3", "Card4", "Card5"]
    game.players = [player]
    game.turn_order = [player.name]
    game.current_turn_index = 0

    session.get = AsyncMock(return_value=player)

    request = PlaySetRequest(
        game_id=game.id,
        player_id=player.id,
        card_ids=["Tommy Beresford"],
        target_set_index=0,
    )

    from unittest.mock import patch
    with patch("app.utils.websockets_manager.manager.broadcast"):
        response = await play_set_logic(request, session)

    assert response.success is True
    assert response.message == "Cartas añadidas a tu set"
    assert "Tommy Beresford" not in response.player_hand
    assert any("Tommy Beresford" in s.get("cards", []) for s in response.played_sets)

@pytest.mark.asyncio
async def test_play_set_logic_error_not_players_turn(game_and_hand):
    session = game_and_hand["session"]
    game = game_and_hand["game"]
    hand = game_and_hand["hand"]
    player = game_and_hand["player"]

    # Simular que es el turno de otro jugador
    other = MagicMock(spec=Player)
    other.id = 999
    other.name = "OtroJugador"
    other.game_id = game.id

    game.players = [other, player]
    game.turn_order = [other.name, player.name]
    game.current_turn_index = 0  # turno de 'other'
    hand.cards = ["Mr Satterthwaite", "Card1", "Card2", "Card3", "Card4", "Card5"]

    session.get = AsyncMock(return_value=player)

    request = PlaySetRequest(
        game_id=game.id,
        player_id=player.id,
        card_ids=["Mr Satterthwaite"],
    )

    from unittest.mock import patch
    with patch("app.utils.websockets_manager.manager.broadcast"):
        with pytest.raises(GameError) as excinfo:
            await play_set_logic(request, session)

    assert "no es tu turno" in str(excinfo.value).lower()
