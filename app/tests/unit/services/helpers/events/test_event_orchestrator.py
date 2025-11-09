"""
Tests unitarios para el sistema de eventos.

Siguiendo la guía de Writing Pretty Code:
- Patrón AAA (Arrange, Act, Assert)
- Tests claros y descriptivos
- Uso de mocks para aislar dependencias
- Fixtures para preparar escenarios comunes
"""
import pdb
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
import itertools

from app.services.helpers.events import orchestrate_event
from app.services.exceptions import GameError


# =====================================================================
# FIXTURES Y HELPERS
# =====================================================================

def make_player(player_id: int, name: str, game_id: str):
    """Factory para crear un mock de Player."""
    player = MagicMock()
    player.id = player_id
    player.name = name
    player.game_id = game_id
    player.is_in_social_disgrace = False
    player.revealed_secret_indexes = {}
    return player


def make_hand(player_id: int, game_id: str, cards: list[str]):
    """Factory para crear un mock de Hand."""
    hand = MagicMock()
    hand.player_id = player_id
    hand.game_id = game_id
    hand.cards = cards.copy()  # Usar copia para evitar mutaciones
    return hand


def make_game(game_id: str, started: bool = True, players: list = None):
    """Factory para crear un mock de Game."""
    game = MagicMock()
    game.id = game_id
    game.started = started
    game.finished = False
    game.players = players or []
    # turn_order debe contener los NOMBRES de los jugadores (como en producción)
    game.turn_order = [p.name for p in (players or [])]
    game.current_turn_index = 0
    game.turn_phase = "main_action"
    game.deck = ["C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8", "C9", "C10"]
    game.discard_pile = ["D1", "D2", "D3", "D4", "D5", "D6", "D7", "D8"]
    game.played_sets = []
    game.table_cards = []
    game.secretos_por_jugador = {}
    game.cartas_por_levantar = {}
    return game


def setup_session_mocks(mock_session, game, player, hand, extra_players=None):
    """
    Helper para configurar mocks de session correctamente.
    
    Args:
        mock_session: AsyncSession mockeada
        game: Mock del juego
        player: Mock del jugador principal
        hand: Mock de la mano
        extra_players: Lista de jugadores adicionales (para tests con target_player)
    """
    # session.get: devolver game cuando se pide Game, y devolver el jugador
    # correspondiente cuando se pide Player. Esto evita agotar un iterable
    # de side_effect si la función se llama varias veces durante el test.
    def _get_side_effect(model, id_):
        # modelo Game -> devolver game
        if getattr(model, "__name__", None) == "Game":
            return game
        # modelo Player -> buscar por id entre player y extra_players
        if getattr(model, "__name__", None) == "Player":
            if player and getattr(player, 'id', None) == id_:
                return player
            if extra_players:
                for p in extra_players:
                    if getattr(p, 'id', None) == id_:
                        return p
        return None

    mock_session.get = AsyncMock(side_effect=_get_side_effect)
    
    # session.execute se llama para Hand (puede llamarse múltiples veces en algunos tests)
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand
    mock_session.execute = AsyncMock(return_value=mock_hand_result)


@pytest.fixture
def mock_session():
    """Fixture que crea una AsyncSession mockeada."""
    session = AsyncMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    return session


@pytest.fixture
def basic_setup(mock_session):
    """
    Fixture que prepara un escenario básico con:
    - 1 jugador
    - 1 mano con cartas
    - 1 juego iniciado
    """
    player = make_player(1, "Alice", "game-123")
    hand = make_hand(1, "game-123", ["Early train to Paddington", "Card1", "Card2"])
    game = make_game("game-123", started=True, players=[player])
    
    # Configurar mocks usando helper
    setup_session_mocks(mock_session, game, player, hand)
    
    return {
        "player": player,
        "hand": hand,
        "game": game,
        "session": mock_session
    }


# =====================================================================
# TESTS - VALIDACIONES GENERALES
# =====================================================================

@pytest.mark.asyncio
async def test_event_requires_game_started(mock_session):
    """No se puede jugar un evento si la partida no ha comenzado."""
    # Arrange
    player = make_player(1, "Alice", "game-123")
    hand = make_hand(1, "game-123", ["Early train to Paddington"])
    game = make_game("game-123", started=False, players=[player])
    
    setup_session_mocks(mock_session, game, player, hand)
    
    # Act & Assert
    with pytest.raises(GameError) as exc:
        await orchestrate_event(
            player_id=1,
            game_id="game-123",
            event_card_name="Early train to Paddington",
            extra_data={},
            session=mock_session
        )
    
    assert "no ha comenzado" in str(exc.value).lower() or "not started" in str(exc.value).lower() or "fase activa" in str(exc.value).lower()


@pytest.mark.asyncio
async def test_event_requires_player_turn(mock_session):
    """No se puede jugar un evento si no es el turno del jugador."""
    # Arrange
    player1 = make_player(1, "Alice", "game-123")
    player2 = make_player(2, "Bob", "game-123")
    hand = make_hand(1, "game-123", ["Early train to Paddington"])
    game = make_game("game-123", started=True, players=[player1, player2])
    game.current_turn_index = 1  # Es turno de Bob, no Alice
    
    setup_session_mocks(mock_session, game, player1, hand)
    
    # Act & Assert
    with pytest.raises(GameError) as exc:
        await orchestrate_event(
            player_id=1,
            game_id="game-123",
            event_card_name="Early train to Paddington",
            extra_data={},
            session=mock_session
        )
    
    assert "turno" in str(exc.value).lower()


@pytest.mark.asyncio
async def test_event_card_must_be_in_hand(mock_session):
    """No se puede jugar un evento si no se tiene la carta en la mano."""
    # Arrange
    player = make_player(1, "Alice", "game-123")
    hand = make_hand(1, "game-123", ["Other Card"])  # No tiene el evento
    game = make_game("game-123", started=True, players=[player])
    
    setup_session_mocks(mock_session, game, player, hand)
    
    # Act & Assert
    with pytest.raises(GameError) as exc:
        await orchestrate_event(
            player_id=1,
            game_id="game-123",
            event_card_name="Early train to Paddington",
            extra_data={},
            session=mock_session
        )
    
    assert "no tienes" in str(exc.value).lower() or "not have" in str(exc.value).lower()


# =====================================================================
# TESTS - EARLY TRAIN TO PADDINGTON
# =====================================================================

@pytest.mark.asyncio
@patch('app.services.helpers.events.event_orchestrator.manager.broadcast')
async def test_early_train_moves_six_cards_from_deck_to_discard(mock_broadcast, basic_setup):
    """Early train to Paddington mueve 6 cartas del mazo al descarte."""
    # Arrange
    setup = basic_setup
    setup["hand"].cards = ["Early train to Paddington", "Card1"]
    setup["game"].deck = ["C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8"]
    setup["game"].discard_pile = ["D1"]
    
    initial_deck_size = len(setup["game"].deck)
    initial_discard_size = len(setup["game"].discard_pile)
    
    # Act
    result = await orchestrate_event(
        player_id=1,
        game_id="game-123",
        event_card_name="Early train to Paddington",
        extra_data={},
        session=setup["session"]
    )
    
    # Assert
    assert result["success"] is True
    assert result["effect_applied"]["cards_moved"] == 6
    assert result["effect_applied"]["removed_from_game"] is True
    assert len(setup["game"].deck) == initial_deck_size - 6
    assert len(setup["game"].discard_pile) == initial_discard_size + 6


@pytest.mark.asyncio
async def test_early_train_fails_with_empty_deck(mock_session):
    """Early train to Paddington falla si el mazo está vacío."""
    # Arrange
    player = make_player(1, "Alice", "game-123")
    hand = make_hand(1, "game-123", ["Early train to Paddington"])
    game = make_game("game-123", started=True, players=[player])
    game.deck = []  # Mazo vacío
    
    setup_session_mocks(mock_session, game, player, hand)
    
    # Act & Assert
    with pytest.raises(GameError) as exc:
        await orchestrate_event(
            player_id=1,
            game_id="game-123",
            event_card_name="Early train to Paddington",
            extra_data={},
            session=mock_session
        )
    
    assert "vacío" in str(exc.value).lower() or "empty" in str(exc.value).lower()


# =====================================================================
# TESTS - CARDS OFF THE TABLE
# =====================================================================

@pytest.mark.asyncio
@patch('app.services.helpers.events.event_orchestrator.manager.broadcast')
async def test_cards_off_table_discards_not_so_fast_from_target(mock_broadcast, mock_session):
    """Cards off the table descarta todas las 'Not so fast' del jugador objetivo."""
    # Arrange
    player = make_player(1, "Alice", "game-123")
    target = make_player(2, "Bob", "game-123")
    hand = make_hand(1, "game-123", ["Cards off the table", "Card1"])
    target_hand = make_hand(2, "game-123", ["Not so fast", "Card2", "Not so fast", "Card3"])
    game = make_game("game-123", started=True, players=[player, target])
    
    # Necesita mockear target_hand aparte
    mock_target_hand_result = MagicMock()
    mock_target_hand_result.scalars.return_value.first.return_value = target_hand
    
    # setup_session_mocks maneja game y player, pero execute necesita retornar hands múltiples
    mock_session.get = AsyncMock(side_effect=itertools.cycle([game, player, target]))
    
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand
    mock_session.execute = AsyncMock(side_effect=itertools.cycle([mock_hand_result, mock_target_hand_result]))
    
    initial_target_hand_size = len(target_hand.cards)
    
    # Act
    result = await orchestrate_event(
        player_id=1,
        game_id="game-123",
        event_card_name="Cards off the table",
        extra_data={"target_player_id": 2},
        session=mock_session
    )
    
    # Assert
    assert result["success"] is True
    assert result["effect_applied"]["cards_discarded"] == 2
    assert result["effect_applied"]["cannot_be_cancelled"] is True
    assert "Not so fast" not in target_hand.cards
    assert len(target_hand.cards) == initial_target_hand_size - 2


# =====================================================================
# TESTS - LOOK INTO THE ASHES
# =====================================================================

@pytest.mark.asyncio
@patch('app.services.helpers.events.event_orchestrator.manager.broadcast')
async def test_look_into_ashes_phase1_shows_available_cards(mock_broadcast, basic_setup):
    """Look into the ashes Fase 1: muestra las últimas 5 cartas del descarte."""
    # Arrange
    setup = basic_setup
    setup["hand"].cards = ["Look into the ashes", "Card1"]
    setup["game"].discard_pile = ["D1", "D2", "D3", "D4", "D5", "D6", "D7", "D8"]
    
    # Act
    result = await orchestrate_event(
        player_id=1,
        game_id="game-123",
        event_card_name="Look into the ashes",
        extra_data={},  # Sin card_selection
        session=setup["session"]
    )
    
    # Assert
    assert result["success"] is True
    assert result["effect_applied"]["phase"] == "selection"
    assert len(result["effect_applied"]["available_cards"]) == 5
    assert result["effect_applied"]["available_cards"] == ["D4", "D5", "D6", "D7", "D8"]
    assert "Look into the ashes" in setup["hand"].cards  # Carta permanece en mano


@pytest.mark.asyncio
@patch('app.services.helpers.events.event_orchestrator.manager.broadcast')
async def test_look_into_ashes_phase2_takes_card_from_discard(mock_broadcast, basic_setup):
    """Look into the ashes Fase 2: toma una carta del descarte a la mano."""
    # Arrange
    setup = basic_setup
    setup["hand"].cards = ["Look into the ashes", "Card1", "Card2"]
    setup["game"].discard_pile = ["D1", "D2", "D3", "D4", "D5", "D6", "D7", "D8"]
    
    initial_hand_size = len(setup["hand"].cards)
    
    # Act
    result = await orchestrate_event(
        player_id=1,
        game_id="game-123",
        event_card_name="Look into the ashes",
        extra_data={"card_selection": "D6"},
        session=setup["session"]
    )
    
    # Assert
    assert result["success"] is True
    assert result["effect_applied"]["phase"] == "completed"
    assert result["effect_applied"]["card_taken"] == "D6"
    assert "D6" in setup["hand"].cards
    assert "D6" not in setup["game"].discard_pile
    assert "Look into the ashes" not in setup["hand"].cards  # Carta descartada


# =====================================================================
# TESTS - DELAY THE MURDERER'S ESCAPE
# =====================================================================

@pytest.mark.asyncio
@patch('app.services.helpers.events.event_orchestrator.manager.broadcast')
async def test_delay_murderer_phase1_shows_top_five_cards(mock_broadcast, basic_setup):
    """Delay the murderer's escape Fase 1: muestra últimas 5 del descarte."""
    # Arrange
    setup = basic_setup
    setup["hand"].cards = ["Delay the murderer's escape!", "Card1"]
    setup["game"].discard_pile = ["D1", "D2", "D3", "D4", "D5", "D6"]
    
    # Act
    result = await orchestrate_event(
        player_id=1,
        game_id="game-123",
        event_card_name="Delay the murderer's escape!",
        extra_data={},  # Sin card_selection
        session=setup["session"]
    )
    
    # Assert
    # Ahora el efecto selecciona automáticamente hasta 5 cartas superiores del descarte y completa la acción
    assert result["success"] is True
    assert result["effect_applied"]["phase"] == "completed"
    moved = result["effect_applied"]["cards_moved"]
    assert moved == 5
    top_five = ["D2", "D3", "D4", "D5", "D6"]
    # Todas las 5 superiores deben haberse movido del descarte al mazo (el orden puede variar)
    for c in top_five:
        assert c not in setup["game"].discard_pile
        assert c in setup["game"].deck


@pytest.mark.asyncio
@patch('app.services.helpers.events.event_orchestrator.manager.broadcast')
async def test_delay_murderer_phase2_moves_cards_to_deck_bottom(mock_broadcast, basic_setup):
    """Delay the murderer's escape Fase 2: mueve cartas al fondo del mazo."""
    # Arrange
    setup = basic_setup
    setup["hand"].cards = ["Delay the murderer's escape!", "Card1"]
    setup["game"].discard_pile = ["D1", "D2", "D3", "D4", "D5", "D6"]
    setup["game"].deck = ["C1", "C2"]
    
    initial_deck_size = len(setup["game"].deck)
    
    # Act
    result = await orchestrate_event(
        player_id=1,
        game_id="game-123",
        event_card_name="Delay the murderer's escape!",
        extra_data={"card_selection": ["D3", "D5"]},
        session=setup["session"]
    )
    
    # Assert
    # La implementación actualmente selecciona automáticamente hasta 5 cartas superiores
    # del descarte sin importar la selección proporcionada; comprobar que se movieron hasta 5 cartas y que el mazo creció.
    assert result["success"] is True
    assert result["effect_applied"]["phase"] == "completed"
    moved = result["effect_applied"]["cards_moved"]
    assert moved == 5
    assert len(setup["game"].deck) == initial_deck_size + moved
    top_five = {"D2", "D3", "D4", "D5", "D6"}
    # Todas las 5 superiores deben estar ahora en el mazo y no en el descarte
    assert top_five.isdisjoint(setup["game"].discard_pile)
    assert top_five.issubset(setup["game"].deck)


# =====================================================================
# TESTS - ANOTHER VICTIM
# =====================================================================

@pytest.mark.asyncio
@patch('app.services.helpers.events.event_orchestrator.manager.broadcast')
async def test_another_victim_applies_detective_effect(mock_broadcast, mock_session):
    """Another Victim roba un set y ejecuta inmediatamente el efecto del detective robado."""
    # Arrange
    player = make_player(1, "Alice", "game-123")
    target = make_player(2, "Bob", "game-123")
    hand = make_hand(1, "game-123", ["Another Victim", "Card1"])
    game = make_game("game-123", started=True, players=[player, target])
    # Bob tiene secretos
    game.secretos_por_jugador = {"2": ["SecretA", "SecretB"]}
    target.revealed_secret_indexes = {"2": []}
    # Set de Bob en mesa
    game.played_sets = [
        {
            "player_id": 2,
            "player_name": "Bob",
            "type": "Tommy Beresford",
            "cards": ["Tommy Beresford"]
        }
    ]
    # Configurar mocks
    mock_session.get = AsyncMock(side_effect=itertools.cycle([game, player, target, target]))
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand
    mock_session.execute = AsyncMock(return_value=mock_hand_result)
    # Act
    result = await orchestrate_event(
        player_id=1,
        game_id="game-123",
        event_card_name="Another Victim",
        extra_data={
            "set_index": 0,
            "target_player_id": 2,
            "effect_target_player_id": 2,  # Ejemplo de objetivo: Bob
            "effect_secret_index": 0       # Ejemplo de revelado: primer secreto
        },
        session=mock_session
    )
    # Assert
    assert result["success"] is True
    assert result["effect_applied"]["set_stolen"] is True
    assert result["effect_applied"]["set_type"] == "Tommy Beresford"
    detective_effect = result["effect_applied"]["detective_effect_result"]
    assert detective_effect["effect"] == "tommy_beresford"
    assert detective_effect["target_player_id"] == 2
    assert detective_effect["secret_index"] == 0
    assert detective_effect["secret_revealed"] == "SecretA"
    assert game.played_sets[0]["player_id"] == 1
    assert game.played_sets[0]["player_name"] == "Alice"
    assert game.played_sets[0]["stolen"] is True
    assert game.played_sets[0]["stolen_from"] == 2


# =====================================================================
# TESTS - AND THEN THERE WAS ONE MORE
# =====================================================================

@pytest.mark.asyncio
@patch('app.services.helpers.events.event_orchestrator.manager.broadcast')
async def test_one_more_secret_hides_revealed_secret(mock_broadcast, mock_session):
    """And then there was one... oculta un secreto revelado."""
    # Arrange
    player = make_player(1, "Alice", "game-123")
    target = make_player(2, "Bob", "game-123")
    target.revealed_secret_indexes = {"2": [1]}  # Índice 1 revelado
    
    hand = make_hand(1, "game-123", ["And then there was one more...", "Card1"])
    game = make_game("game-123", started=True, players=[player, target])
    game.secretos_por_jugador = {"2": ["Secret1", "Secret2", "Secret3"]}
    
    # Configurar mocks para game, player, y target
    mock_session.get = AsyncMock(side_effect=itertools.cycle([game, player, target]))
    
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand
    mock_session.execute = AsyncMock(return_value=mock_hand_result)
    
    # Act
    result = await orchestrate_event(
        player_id=1,
        game_id="game-123",
        event_card_name="And then there was one more...",
        extra_data={"secret_card": "Secret2", "target_player_id": 2},
        session=mock_session
    )
    
    # Assert
    assert result["success"] is True
    assert result["effect_applied"]["secret_card"] == "Secret2"
    assert 1 not in target.revealed_secret_indexes.get("2", [])  # Ya no está revelado


@pytest.mark.asyncio
@patch('app.services.helpers.events.event_orchestrator.manager.broadcast')
async def test_one_more_secret_removes_social_disgrace(mock_broadcast, mock_session):
    """And then there was one... puede remover desgracia social."""
    # Arrange
    player = make_player(1, "Alice", "game-123")
    target = make_player(2, "Bob", "game-123")
    target.is_in_social_disgrace = True
    target.revealed_secret_indexes = {"2": [0]}  # Solo 1 secreto revelado
    
    hand = make_hand(1, "game-123", ["And then there was one more...", "Card1"])
    game = make_game("game-123", started=True, players=[player, target])
    game.secretos_por_jugador = {"2": ["Secret1"]}
    
    # Configurar mocks para game, player, y target
    mock_session.get = AsyncMock(side_effect=itertools.cycle([game, player, target]))
    
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand
    mock_session.execute = AsyncMock(return_value=mock_hand_result)
    
    # Act
    result = await orchestrate_event(
        player_id=1,
        game_id="game-123",
        event_card_name="And then there was one more...",
        extra_data={"secret_card": "Secret1", "target_player_id": 2},
        session=mock_session
    )
    
    # Assert
    assert result["success"] is True
    assert result["effect_applied"]["social_disgrace_removed"] is True
    assert target.is_in_social_disgrace is False


# =====================================================================
# TESTS - CARD TRADE
# =====================================================================

@pytest.mark.asyncio
@patch('app.services.helpers.events.event_orchestrator.manager.broadcast')
async def test_card_trade_success(mock_broadcast, mock_session):
    """Prueba exitosa de intercambio de cartas entre jugadores."""

    player = make_player(1, "Alice", "game-123")
    target = make_player(2, "Bob", "game-123")

    hand = make_hand(1, "game-123", ["Card1", "Card2", "Card Trade"])
    target_hand = make_hand(2, "game-123", ["Card3", "Card4"])
    game = make_game("game-123", started=True, players=[player, target])

    game.max_players = 6

    mock_session.get = AsyncMock(side_effect=itertools.cycle([game, player, target]))

    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand
    mock_target_hand_result = MagicMock()
    mock_target_hand_result.scalars.return_value.first.return_value = target_hand

    mock_session.execute = AsyncMock(side_effect=itertools.cycle([mock_hand_result, mock_hand_result, mock_target_hand_result]))

    with patch('app.services.helpers.events.effects.card_trade.Player', new=lambda x: x):
        result = await orchestrate_event(
            player_id=1,
            game_id="game-123",
            event_card_name="Card Trade",
            extra_data={"target_player_id": 2, "player_card_index": 0, "target_player_card_index": 1},
            session=mock_session
        )

    # Assert
    assert result["success"] is True
    assert result["effect_applied"]["cards_exchanged"] == ["Card1", "Card4"]

# =====================================================================
# TESTS - POINT YOUR SUSPICIONS
# =====================================================================

@pytest.mark.asyncio
@patch('app.services.helpers.events.event_orchestrator.manager.broadcast')
async def test_point_your_suspicions_voting_phase(mock_broadcast, mock_session):
    """Point your suspicions - Fase de votación."""
    # Arrange
    player1 = make_player(1, "Alice", "game-123")
    player2 = make_player(2, "Bob", "game-123")
    player3 = make_player(3, "Charlie", "game-123")
    
    hand = make_hand(1, "game-123", ["Point your Suspicions", "Card1"])
    game = make_game("game-123", started=True, players=[player1, player2, player3])
    
    # Configurar mocks para game y player
    mock_session.get = AsyncMock(side_effect=itertools.cycle([game, player1]))
    
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand
    mock_session.execute = AsyncMock(return_value=mock_hand_result)
    
    votes = None  # Fase de votación, no hay votos aún
    
    # Act
    result = await orchestrate_event(
        player_id=1,
        game_id="game-123",
        event_card_name="Point your Suspicions",
        extra_data={"votes": votes},
        session=mock_session
    )
    
    # Assert: fase de votación debe haberse iniciado
    assert result["success"] is True
    assert result["effect_applied"]["phase"] == "voting"
    assert "message" in result["effect_applied"]

@pytest.mark.asyncio
@patch('app.services.helpers.events.event_orchestrator.manager.broadcast')
async def test_point_your_suspicions_conclusion_phase(mock_broadcast, mock_session):
    """Point your suspicions - Fase de calcular el sospechoso."""
    # Arrange
    player1 = make_player(1, "Alice", "game-123")
    player2 = make_player(2, "Bob", "game-123")
    player3 = make_player(3, "Charlie", "game-123")
    
    hand = make_hand(1, "game-123", ["Point your Suspicions", "Card1"])
    game = make_game("game-123", started=True, players=[player1, player2, player3])
    
    # Configurar mocks para game y player
    mock_session.get = AsyncMock(side_effect=itertools.cycle([game, player1]))
    
    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand
    mock_session.execute = AsyncMock(return_value=mock_hand_result)
    
    votes = [2, 2, 3]  # Votos emitidos
    
    # Act
    result = await orchestrate_event(
        player_id=1,
        game_id="game-123",
        event_card_name="Point your Suspicions",
        extra_data={"votes": votes, "phase": "conclusion"},
        session=mock_session
    )
    
    # Assert: fase de conclusión debe haberse procesado
    assert result["success"] is True
    assert result["effect_applied"]["phase"] == "conclusion"
    assert "message" in result["effect_applied"]
    assert result["effect_applied"]["suspect"] == 2

@pytest.mark.asyncio
@patch('app.services.helpers.events.event_orchestrator.manager.broadcast')
async def test_point_your_suspicions_reveal_phase(mock_broadcast, mock_session):
    """Point your suspicions - Fase de revelación de secreto del sospechoso."""
    # Arrange
    player1 = make_player(1, "Alice", "game-123")
    player2 = make_player(2, "Bob", "game-123")
    player3 = make_player(3, "Charlie", "game-123")
    
    hand = make_hand(1, "game-123", ["Point your Suspicions", "Card1"])
    game = make_game("game-123", started=True, players=[player1, player2, player3])
    game.secretos_por_jugador = {
        "2": ["SecretA", "SecretB"],
        "3": ["SecretC", "SecretD"]
    }
    
    # Configurar mocks para game, player y sospechoso
    mock_session.get = AsyncMock(side_effect=itertools.cycle([game, player1, player2]))

    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand

    mock_suspect_hand = MagicMock()
    suspect_hand_obj = MagicMock()
    suspect_hand_obj.secrets = ["SecretA", "SecretB"]
    suspect_hand_obj.player_id = 2
    suspect_hand_obj.game_id = "game-123"
    mock_suspect_hand.scalars.return_value.first.return_value = suspect_hand_obj

    # session.execute: primero carga la mano del actor, luego la mano del sospechoso
    mock_session.execute = AsyncMock(side_effect=itertools.cycle([mock_hand_result, mock_suspect_hand]))

    votes = [2, 2, 3]  # Votos emitidos

    # Parchear reveal_secret_logic para evitar ejecutar la lógica compleja en unit test
    with patch('app.services.helpers.events.effects.point_your_suspicions.reveal_secret_logic', new=AsyncMock(return_value=MagicMock(revealed_secret="SecretA", success=True))):
        # Act
        result = await orchestrate_event(
            player_id=1,
            game_id="game-123",
            event_card_name="Point your Suspicions",
            extra_data={"votes": votes, "phase": "reveal_secret", "suspect_id": 2, "secret_index": 0},
            session=mock_session
        )
    
    # Assert: fase de revelación debe haberse procesado
    assert result["success"] is True
    assert result["effect_applied"]["phase"] == "reveal_secret"
    assert "message" in result["effect_applied"]
    assert result["effect_applied"]["revealed_secret"] in game.secretos_por_jugador["2"]


# =====================================================================
# TESTS - POINT YOUR SUSPICIONS
# =====================================================================
@pytest.mark.asyncio
@patch('app.services.helpers.events.event_orchestrator.manager.broadcast')
async def test_dead_card_folly_selecting_phase(mock_broadcast, mock_session):
    """Dead Card Folly - Fase de seleccion de cartas"""
    # Arrange
    player1 = make_player(1, "Alice", "game-123")
    player2 = make_player(2, "Bob", "game-123")
    player3 = make_player(3, "Charlie", "game-123")

    hand = make_hand(1, "game-123", ["Dead Card Folly", "Card1"])
    other_hand1 = make_hand(2, "game-123", ["CardA"]) 
    other_hand2 = make_hand(3, "game-123", ["CardB"]) 

    game = make_game("game-123", started=True, players=[player1, player2, player3])
    
    mock_session.get = AsyncMock(side_effect=itertools.cycle([game, player1]))

    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = hand

    mock_other1 = MagicMock()
    mock_other1.scalars.return_value.first.return_value = other_hand1
    mock_other2 = MagicMock()
    mock_other2.scalars.return_value.first.return_value = other_hand2

    mock_session.execute = AsyncMock(side_effect=itertools.cycle([mock_hand_result, mock_hand_result, mock_other1, mock_other2]))

    # Act
    result = await orchestrate_event(
        player_id=1,
        game_id="game-123",
        event_card_name="Dead Card Folly",
        extra_data={"direction": "left"},
        session=mock_session
    )

    # Assert
    assert result["success"] is True
    assert result["effect_applied"]["phase"] == "selecting_cards"
    assert "message" in result["effect_applied"]



@pytest.mark.asyncio
@patch('app.services.helpers.events.event_orchestrator.manager.broadcast')
async def test_dead_card_folly_swap_phase(mock_broadcast, mock_session):
    """Dead Card Folly - Fase de intercambio de cartas"""
    # Arrange
    player1 = make_player(1, "Alice", "game-123")
    player2 = make_player(2, "Bob", "game-123")
    player3 = make_player(3, "Charlie", "game-123")

    hand1 = make_hand(1, "game-123", ["A1"]) 
    hand2 = make_hand(2, "game-123", ["B1"]) 
    hand3 = make_hand(3, "game-123", ["C1"]) 

    game = make_game("game-123", started=True, players=[player1, player2, player3])

    mock_session.get = AsyncMock(side_effect=itertools.cycle([game, player1]))

    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = make_hand(1, "game-123", ["Dead Card Folly", "Card1"]) 

    mock_h1 = MagicMock(); mock_h1.scalars.return_value.first.return_value = hand1
    mock_h2 = MagicMock(); mock_h2.scalars.return_value.first.return_value = hand2
    mock_h3 = MagicMock(); mock_h3.scalars.return_value.first.return_value = hand3

    mock_session.execute = AsyncMock(side_effect=itertools.cycle([mock_hand_result, mock_h1, mock_h2, mock_h3]))

    card_index_map = {"1": 0, "2": 0, "3": 0}

    # Act
    result = await orchestrate_event(
        player_id=1,
        game_id="game-123",
        event_card_name="Dead Card Folly",
        extra_data={"direction": "left", "phase": "card_swap", "card_index": card_index_map},
        session=mock_session
    )

    # Assert
    assert result["success"] is True
    assert result["effect_applied"]["phase"] == "card_swap"
    assert "exchanged_cards" in result["effect_applied"]
    exchanged = result["effect_applied"]["exchanged_cards"]
    assert isinstance(exchanged, list)
    assert len(exchanged) == 3
    
    for e in exchanged:
        assert set(e.keys()) == {"from", "to", "card"}
    all_cards = hand1.cards + hand2.cards + hand3.cards
    assert set(all_cards) == {"A1", "B1", "C1"}
    
@pytest.mark.asyncio
@patch('app.services.helpers.events.event_orchestrator.manager.broadcast')
async def test_dead_card_folly_all_phases(mock_broadcast, mock_session):
    """Dead Card Folly - Prueba completa de todas las fases"""
    # Arrange
    player1 = make_player(1, "Alice", "game-123")
    player2 = make_player(2, "Bob", "game-123")
    player3 = make_player(3, "Charlie", "game-123")

    hand1 = make_hand(1, "game-123", ["A1"]) 
    hand2 = make_hand(2, "game-123", ["B1"]) 
    hand3 = make_hand(3, "game-123", ["C1"]) 

    game = make_game("game-123", started=True, players=[player1, player2, player3])

    mock_session.get = AsyncMock(side_effect=itertools.cycle([game, player1]))

    mock_hand_result = MagicMock()
    mock_hand_result.scalars.return_value.first.return_value = make_hand(1, "game-123", ["Dead Card Folly", "Card1"]) 

    mock_h1 = MagicMock(); mock_h1.scalars.return_value.first.return_value = hand1
    mock_h2 = MagicMock(); mock_h2.scalars.return_value.first.return_value = hand2
    mock_h3 = MagicMock(); mock_h3.scalars.return_value.first.return_value = hand3

    mock_session.execute = AsyncMock(side_effect=itertools.cycle([mock_hand_result, mock_h1, mock_h2, mock_h3]))

    card_index_map = {"1": 0, "2": 0, "3": 0}

    # Act - Fase de selección
    result_selecting = await orchestrate_event(
        player_id=1,
        game_id="game-123",
        event_card_name="Dead Card Folly",
        extra_data={"direction": "left"},
        session=mock_session
    )

    # Assert - Fase de selección
    assert result_selecting["success"] is True
    assert result_selecting["effect_applied"]["phase"] == "selecting_cards"

    # Act - Fase de intercambio
    result_swap = await orchestrate_event(
        player_id=1,
        game_id="game-123",
        event_card_name="Dead Card Folly",
        extra_data={"direction": "left", "phase": "card_swap", "card_index": card_index_map},
        session=mock_session
    )

    # Assert - Fase de intercambio
    assert result_swap["success"] is True
    assert result_swap["effect_applied"]["phase"] == "card_swap"
    assert "exchanged_cards" in result_swap["effect_applied"]
    exchanged = result_swap["effect_applied"]["exchanged_cards"]
    assert isinstance(exchanged, list)
    assert len(exchanged) == 3

    for e in exchanged:
        assert set(e.keys()) == {"from", "to", "card"}
    all_cards = hand1.cards + hand2.cards + hand3.cards
    assert set(all_cards) == {"A1", "B1", "C1"}
# =====================================================================