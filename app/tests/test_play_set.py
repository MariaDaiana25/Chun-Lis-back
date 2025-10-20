import sys
import os
from app.utils.sqlalchemy_safe import safe_flag_modified
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pytest
from unittest.mock import AsyncMock, MagicMock
from app.schemas.schemas import PlaySetRequest
from app.services.game_service import play_set_logic, GameError
from app.models.game_model import Game
from app.models.hand_model import Hand
from app.models.player_model import Player


# Caso correcto: el jugador crea un set válido y la mano se repone a 6 cartas
@pytest.mark.asyncio
async def test_play_set_logic_creates_set_and_refills_hand():
    session = AsyncMock()
    player_id = 1
    game_id = "game-123"
    initial_hand = ["Mr Satterthwaite", "Harley Quin Wildcard", "Card1", "Card2", "Card3", "Card4"]
    deck = ["Card5", "Card6", "Card7", "Card8"]

    # Simulación de la partida y su estado
    game = MagicMock(spec=Game)
    game.id = game_id
    game.status = "started"
    game.started = True
    game.played_sets = []
    game.deck = deck.copy()
    game.discard_pile = []
    game.players = [MagicMock(id=player_id, game_id=game_id)]
    player_name = "Player1"
    game.turn_order = [player_name]
    game.current_turn_index = 0

    # Simulación del jugador y su mano

    player = MagicMock(spec=Player)
    player.id = player_id
    player.game_id = game_id
    player.name = player_name
    hand = MagicMock(spec=Hand)
    hand.cards = initial_hand.copy()
    hand.player_id = player_id
    hand.game_id = game_id

    async def mock_select(statement, *args, **kwargs):
        class MockScalars:
            def first(self):
                if hasattr(statement, "column_descriptions"):
                    model = statement.column_descriptions[0]["type"]
                    if model is Game:
                        return game
                    elif model is Hand:
                        return hand
                return None
        class Result:
            def scalars(self):
                return MockScalars()
        return Result()
    session.execute.side_effect = mock_select
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.get = AsyncMock(return_value=player)

    request = PlaySetRequest(
        game_id=game_id,
        player_id=player_id,
        card_ids=["Mr Satterthwaite", "Harley Quin Wildcard"]
    )

    response = await play_set_logic(request, session)
    assert response.success is True
    assert response.message == "Set jugado correctamente"
    assert len(response.player_hand) == 6
    assert "Mr Satterthwaite" not in response.player_hand
    assert "Harley Quin Wildcard" not in response.player_hand
    assert len(response.played_sets) == 1
    assert response.played_sets[0]["type"] == "Mr Satterthwaite"
    assert response.played_sets[0]["player_id"] == player_id

# Caso de error: intenta crear un set solo con comodines, acá debe fallar debe fallar según las reglas del juego
@pytest.mark.asyncio
async def test_play_set_logic_error_only_jokers():
    session = AsyncMock()
    player_id = 1
    game_id = "game-123"
    initial_hand = ["Harley Quin Wildcard", "Harley Quin Wildcard", "Card1", "Card2", "Card3", "Card4"]
    deck = ["Card5", "Card6", "Card7", "Card8"]

    game = MagicMock(spec=Game)
    game.id = game_id
    game.status = "started"
    game.started = True
    game.played_sets = []
    game.deck = deck.copy()
    game.discard_pile = []
    game.players = [MagicMock(id=player_id, game_id=game_id)]
    player_name = "Player1"
    game.turn_order = [player_name]
    game.current_turn_index = 0

    # ------------------------------
    player = MagicMock(spec=Player)
    player.id = player_id
    player.game_id = game_id
    player.name = player_name
    hand = MagicMock(spec=Hand)
    hand.cards = initial_hand.copy()
    hand.player_id = player_id
    hand.game_id = game_id

    async def mock_select(statement, *args, **kwargs):
        class MockScalars:
            def first(self):
                if hasattr(statement, "column_descriptions"):
                    model = statement.column_descriptions[0]["type"]
                    if model is Game:
                        return game
                    elif model is Hand:
                        return hand
                return None
        class Result:
            def scalars(self):
                return MockScalars()
        return Result()
    session.execute.side_effect = mock_select
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.get = AsyncMock(return_value=player)

    request = PlaySetRequest(
        game_id=game_id,
        player_id=player_id,
        card_ids=["Harley Quin Wildcard", "Harley Quin Wildcard"]
    )

    with pytest.raises(GameError) as excinfo:
        await play_set_logic(request, session)
    assert "comodines" in str(excinfo.value).lower()

# Caso de error: el jugador intenta jugar cartas que no tiene en la mano
@pytest.mark.asyncio
async def test_play_set_logic_error_card_not_in_hand():
    session = AsyncMock()
    player_id = 1
    game_id = "game-123"
    initial_hand = ["Mr Satterthwaite", "Card1", "Card2", "Card3", "Card4", "Card5"]
    deck = ["Card6", "Card7", "Card8"]

    game = MagicMock(spec=Game)
    game.id = game_id
    game.status = "started"
    game.started = True
    game.played_sets = []
    game.deck = deck.copy()
    game.discard_pile = []
    game.players = [MagicMock(id=player_id, game_id=game_id)]
    player_name = "Player1"
    game.turn_order = [player_name]
    game.current_turn_index = 0

    # -----------------------------
    player = MagicMock(spec=Player)
    player.id = player_id
    player.game_id = game_id
    player.name = player_name
    hand = MagicMock(spec=Hand)
    hand.cards = initial_hand.copy()
    hand.player_id = player_id
    hand.game_id = game_id

    async def mock_select(statement, *args, **kwargs):
        class MockScalars:
            def first(self):
                if hasattr(statement, "column_descriptions"):
                    model = statement.column_descriptions[0]["type"]
                    if model is Game:
                        return game
                    elif model is Hand:
                        return hand
                return None
        class Result:
            def scalars(self):
                return MockScalars()
        return Result()
    session.execute.side_effect = mock_select
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.get = AsyncMock(return_value=player)

    request = PlaySetRequest(
        game_id=game_id,
        player_id=player_id,
        card_ids=["Mr Satterthwaite", "Harley Quin Wildcard"]
    )

    with pytest.raises(GameError) as excinfo:
        await play_set_logic(request, session)
    assert "no posees la carta" in str(excinfo.value).lower()

# Caso de error: el jugador no está en la partida
@pytest.mark.asyncio
async def test_play_set_logic_error_player_not_in_game():
    session = AsyncMock()
    player_id = 1
    game_id = "game-123"
    initial_hand = ["Mr Satterthwaite", "Card1", "Card2", "Card3", "Card4", "Card5"]
    deck = ["Card6", "Card7", "Card8"]

    game = MagicMock(spec=Game)
    game.id = game_id
    game.status = "started"
    game.started = True
    game.played_sets = []
    game.deck = deck.copy()
    game.discard_pile = []
    game.players = []
    hand = MagicMock(spec=Hand)
    hand.cards = initial_hand.copy()
    hand.player_id = player_id
    hand.game_id = game_id

    async def mock_select(statement, *args, **kwargs):
        class MockScalars:
            def first(self):
                if hasattr(statement, "column_descriptions"):
                    model = statement.column_descriptions[0]["type"]
                    if model is Game:
                        return game
                    elif model is Hand:
                        return hand
                return None
        class Result:
            def scalars(self):
                return MockScalars()
        return Result()
    session.execute.side_effect = mock_select
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    
    # Jugador no está en la partida
    session.get = AsyncMock(return_value=None)

    request = PlaySetRequest(
        game_id=game_id,
        player_id=player_id,
        card_ids=["Mr Satterthwaite"]
    )

    with pytest.raises(GameError) as excinfo:
        await play_set_logic(request, session)
    assert "jugador no está en la partida" in str(excinfo.value).lower()

# Caso de error: la partida no está iniciada
@pytest.mark.asyncio
async def test_play_set_logic_error_game_not_started():
    session = AsyncMock()
    player_id = 1
    game_id = "game-123"
    initial_hand = ["Mr Satterthwaite", "Card1", "Card2", "Card3", "Card4", "Card5"]
    deck = ["Card6", "Card7", "Card8"]

    game = MagicMock(spec=Game)
    game.id = game_id
    game.status = "created"
    game.started = False
    game.played_sets = []
    game.deck = deck.copy()
    game.discard_pile = []
    game.players = [MagicMock(id=player_id, game_id=game_id)]
    hand = MagicMock(spec=Hand)
    hand.cards = initial_hand.copy()
    hand.player_id = player_id
    hand.game_id = game_id

    async def mock_select(statement, *args, **kwargs):
        class MockScalars:
            def first(self):
                if hasattr(statement, "column_descriptions"):
                    model = statement.column_descriptions[0]["type"]
                    if model is Game:
                        return game
                    elif model is Hand:
                        return hand
                return None
        class Result:
            def scalars(self):
                return MockScalars()
        return Result()
    session.execute.side_effect = mock_select
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    player = MagicMock(spec=Player)
    player.id = player_id
    player.game_id = game_id
    session.get = AsyncMock(return_value=player)

    request = PlaySetRequest(
        game_id=game_id,
        player_id=player_id,
        card_ids=["Mr Satterthwaite"]
    )

    with pytest.raises(GameError) as excinfo:
        await play_set_logic(request, session)
    assert "no ha comenzado" in str(excinfo.value).lower()

# Caso correcto: el jugador añade una carta válida a un set propio existente
@pytest.mark.asyncio
async def test_play_set_logic_add_card_to_own_set():
    session = AsyncMock()
    player_id = 1
    game_id = "game-123"
    initial_hand = ["Mr Satterthwaite", "Card1", "Card2", "Card3", "Card4", "Card5"]
    deck = ["Card6", "Card7", "Card8"]
    played_sets = [{"type": "Mr Satterthwaite", "player_id": player_id, "cards": ["Mr Satterthwaite"]}]
    game = MagicMock(spec=Game)
    game.id = game_id
    game.status = "started"
    game.started = True
    game.played_sets = played_sets.copy()
    game.deck = deck.copy()
    game.discard_pile = []
    game.players = [MagicMock(id=player_id, game_id=game_id)]
    player_name = "Player1"
    game.turn_order = [player_name]
    game.current_turn_index = 0

    # ------------------------------
    player = MagicMock(spec=Player)
    player.id = player_id
    player.game_id = game_id
    player.name = player_name
    hand = MagicMock(spec=Hand)
    hand.cards = initial_hand.copy()
    hand.player_id = player_id
    hand.game_id = game_id

    async def mock_select(statement, *args, **kwargs):
        class MockScalars:
            def first(self):
                if hasattr(statement, "column_descriptions"):
                    model = statement.column_descriptions[0]["type"]
                    if model is Game:
                        return game
                    elif model is Hand:
                        return hand
                return None
        class Result:
            def scalars(self):
                return MockScalars()
        return Result()
    session.execute.side_effect = mock_select
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.get = AsyncMock(return_value=player)

    request = PlaySetRequest(
        game_id=game_id,
        player_id=player_id,
        card_ids=["Mr Satterthwaite"],
        target_set_index=0
    )

    response = await play_set_logic(request, session)
    assert response.success is True
    assert response.message == "Cartas añadidas a tu set"
    assert "Mr Satterthwaite" not in response.player_hand
    assert len(response.player_hand) == 6
    assert len(response.played_sets) == 1
    assert response.played_sets[0]["type"] == "Mr Satterthwaite"
    assert response.played_sets[0]["player_id"] == player_id
    assert len(response.played_sets[0]["cards"]) == 2

# Caso de error: intenta añadir Harley Quin a un set existente (no permitido)
@pytest.mark.asyncio
async def test_play_set_logic_error_add_joker_to_existing_set():
    session = AsyncMock()
    player_id = 1
    game_id = "game-123"
    initial_hand = ["Harley Quin Wildcard", "Card1", "Card2", "Card3", "Card4", "Card5"]
    deck = ["Card6", "Card7", "Card8"]
    played_sets = [{"type": "Mr Satterthwaite", "player_id": player_id, "cards": ["Mr Satterthwaite"]}]
    
    game = MagicMock(spec=Game)
    game.id = game_id
    game.status = "started"
    game.started = True
    game.played_sets = played_sets.copy()
    game.deck = deck.copy()
    game.discard_pile = []
    game.players = [MagicMock(id=player_id, game_id=game_id)]
    player_name = "Player1"
    game.turn_order = [player_name]
    game.current_turn_index = 0

    # ------------------------------
    player = MagicMock(spec=Player)
    player.id = player_id
    player.game_id = game_id
    player.name = player_name
    hand = MagicMock(spec=Hand)
    hand.cards = initial_hand.copy()
    hand.player_id = player_id
    hand.game_id = game_id

    async def mock_select(statement, *args, **kwargs):
        class MockScalars:
            def first(self):
                if hasattr(statement, "column_descriptions"):
                    model = statement.column_descriptions[0]["type"]
                    if model is Game:
                        return game
                    elif model is Hand:
                        return hand
                return None
        class Result:
            def scalars(self):
                return MockScalars()
        return Result()
    session.execute.side_effect = mock_select
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.get = AsyncMock(return_value=player)

    request = PlaySetRequest(
        game_id=game_id,
        player_id=player_id,
        card_ids=["Harley Quin Wildcard"],
        target_set_index=0
    )

    with pytest.raises(GameError) as excinfo:
        await play_set_logic(request, session)
    assert "comodines" in str(excinfo.value).lower()

# Caso de error: intenta añadir a un set inexistente (índice fuera de rango)
@pytest.mark.asyncio
async def test_play_set_logic_error_add_to_nonexistent_set():
    session = AsyncMock()
    player_id = 1
    game_id = "game-123"
    initial_hand = ["Mr Satterthwaite", "Card1", "Card2", "Card3", "Card4", "Card5"]
    deck = ["Card6", "Card7", "Card8"]
    played_sets = []
    
    game = MagicMock(spec=Game)
    game.id = game_id
    game.status = "started"
    game.started = True
    game.played_sets = played_sets.copy()
    game.deck = deck.copy()
    game.discard_pile = []
    game.players = [MagicMock(id=player_id, game_id=game_id)]
    player_name = "Player1"
    game.turn_order = [player_name]
    game.current_turn_index = 0

    # ------------------------------
    player = MagicMock(spec=Player)
    player.id = player_id
    player.game_id = game_id
    player.name = player_name
    hand = MagicMock(spec=Hand)
    hand.cards = initial_hand.copy()
    hand.player_id = player_id
    hand.game_id = game_id

    async def mock_select(statement, *args, **kwargs):
        class MockScalars:
            def first(self):
                if hasattr(statement, "column_descriptions"):
                    model = statement.column_descriptions[0]["type"]
                    if model is Game:
                        return game
                    elif model is Hand:
                        return hand
                return None
        class Result:
            def scalars(self):
                return MockScalars()
        return Result()
    session.execute.side_effect = mock_select
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.get = AsyncMock(return_value=player)

    request = PlaySetRequest(
        game_id=game_id,
        player_id=player_id,
        card_ids=["Mr Satterthwaite"],
        target_set_index=1
    )

    with pytest.raises(GameError) as excinfo:
        await play_set_logic(request, session)
    assert "set incompleto" in str(excinfo.value).lower()

# Test: Agregar Ariadne Oliver a un set de otro jugador

@pytest.mark.asyncio
async def test_play_set_logic_add_ariadne_to_other_player_set():
    session = AsyncMock()
    player_id = 2
    other_player_id = 1
    game_id = "game-ariadne"
    initial_hand = ["Ariadne Oliver", "Card1", "Card2", "Card3", "Card4", "Card5"]
    deck = ["Card6", "Card7", "Card8"]

    # Set de otro jugador (detective)
    played_sets = [{
        "player_id": other_player_id,
        "player_name": "otro",
        "cards": ["Miss Marple", "Miss Marple", "Miss Marple"],
        "type": "Miss Marple"
    }]

    game = MagicMock(spec=Game)
    game.id = game_id
    game.status = "started"
    game.started = True
    game.played_sets = played_sets.copy()
    game.deck = deck.copy()
    game.discard_pile = []
    game.players = [MagicMock(id=player_id, game_id=game_id), MagicMock(id=other_player_id, game_id=game_id)]
    player_name = "Player2"
    game.turn_order = [player_name, "otro"]
    game.current_turn_index = 0

    # ------------------------------
    player = MagicMock(spec=Player)
    player.id = player_id
    player.game_id = game_id
    player.name = player_name
    hand = MagicMock(spec=Hand)
    hand.cards = initial_hand.copy()
    hand.player_id = player_id
    hand.game_id = game_id

    async def mock_select(statement, *args, **kwargs):
        class MockScalars:
            def first(self):
                if hasattr(statement, "column_descriptions"):
                    model = statement.column_descriptions[0]["type"]
                    if model is Game:
                        return game
                    elif model is Hand:
                        return hand
                return None
        class Result:
            def scalars(self):
                return MockScalars()
        return Result()
    session.execute.side_effect = mock_select
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.get = AsyncMock(return_value=player)

    request = PlaySetRequest(
        game_id=game_id,
        player_id=player_id,
        card_ids=["Ariadne Oliver"],
        target_set_index=0
    )

    response = await play_set_logic(request, session)
    assert response.success is True
    assert response.message == "Ariadne añadida al set"
    assert "Ariadne Oliver" not in response.player_hand
    assert any("Ariadne Oliver" in s["cards"] for s in response.played_sets)

# Test: Agregar Tommy a un set propio de Tuppence
@pytest.mark.asyncio
async def test_play_set_logic_add_tommy_to_own_tuppence_set():
    session = AsyncMock()
    player_id = 1
    game_id = "game-tommy-tuppence"
    initial_hand = ["Tommy Beresford", "Card1", "Card2", "Card3", "Card4", "Card5"]
    deck = ["Card6", "Card7", "Card8"]

    # Set propio de Tuppence
    played_sets = [{
        "player_id": player_id,
        "player_name": "AguzTana",
        "cards": ["Tuppence Beresford", "Tuppence Beresford"],
        "type": "Tuppence Beresford"
    }]

    game = MagicMock(spec=Game)
    game.id = game_id
    game.status = "started"
    game.started = True
    game.played_sets = played_sets.copy()
    game.deck = deck.copy()
    game.discard_pile = []
    game.players = [MagicMock(id=player_id, game_id=game_id)]
    player_name = "AguzTana"
    game.turn_order = [player_name]
    game.current_turn_index = 0
    
    # ------------------------------
    player = MagicMock(spec=Player)
    player.id = player_id
    player.game_id = game_id
    player.name = player_name
    hand = MagicMock(spec=Hand)
    hand.cards = initial_hand.copy()
    hand.player_id = player_id
    hand.game_id = game_id

    async def mock_select(statement, *args, **kwargs):
        class MockScalars:
            def first(self):
                if hasattr(statement, "column_descriptions"):
                    model = statement.column_descriptions[0]["type"]
                    if model is Game:
                        return game
                    elif model is Hand:
                        return hand
                return None
        class Result:
            def scalars(self):
                return MockScalars()
        return Result()
    session.execute.side_effect = mock_select
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.get = AsyncMock(return_value=player)

    request = PlaySetRequest(
        game_id=game_id,
        player_id=player_id,
        card_ids=["Tommy Beresford"],
        target_set_index=0
    )

    response = await play_set_logic(request, session)
    assert response.success is True
    assert response.message == "Cartas añadidas a tu set"
    assert "Tommy Beresford" not in response.player_hand
    assert any("Tommy Beresford" in s["cards"] for s in response.played_sets)


# Caso de error: el jugador intenta jugar fuera de su turno
@pytest.mark.asyncio
async def test_play_set_logic_error_not_players_turn():
    session = AsyncMock()
    player_id = 1
    other_player_id = 2
    game_id = "game-123"
    initial_hand = ["Mr Satterthwaite", "Card1", "Card2", "Card3", "Card4", "Card5"]
    deck = ["Card6", "Card7", "Card8"]

    game = MagicMock(spec=Game)
    game.id = game_id
    game.status = "started"
    game.started = True
    game.played_sets = []
    game.deck = deck.copy()
    game.discard_pile = []
    game.players = [MagicMock(id=player_id, game_id=game_id), MagicMock(id=other_player_id, game_id=game_id)]
    game.turn_order = ["OtroJugador", "JugadorFueraDeTurno"]
    game.current_turn_index = 0  # Es el turno de "OtroJugador"

    # ------------------------------
    player = MagicMock(spec=Player)
    player.id = player_id
    player.game_id = game_id
    player.name = "JugadorFueraDeTurno"
    hand = MagicMock(spec=Hand)
    hand.cards = initial_hand.copy()
    hand.player_id = player_id
    hand.game_id = game_id

    async def mock_select(statement, *args, **kwargs):
        class MockScalars:
            def first(self):
                if hasattr(statement, "column_descriptions"):
                    model = statement.column_descriptions[0]["type"]
                    if model is Game:
                        return game
                    elif model is Hand:
                        return hand
                return None
        class Result:
            def scalars(self):
                return MockScalars()
        return Result()
    session.execute.side_effect = mock_select
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.get = AsyncMock(return_value=player)

    request = PlaySetRequest(
        game_id=game_id,
        player_id=player_id,
        card_ids=["Mr Satterthwaite"]
    )

    with pytest.raises(GameError) as excinfo:
        await play_set_logic(request, session)
    assert "no es tu turno" in str(excinfo.value).lower()