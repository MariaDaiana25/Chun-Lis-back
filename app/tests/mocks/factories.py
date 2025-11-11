"""
Factories para crear objetos mock de prueba.

Siguiendo Writing Pretty Code:
- Funciones puras (sin @pytest.fixture)
- Reutilizables en cualquier test
- Parámetros con defaults sensatos
"""
from unittest.mock import MagicMock
from app.models.game_model import Game
from app.models.hand_model import Hand
from app.models.player_model import Player


def make_player(player_id: int = 1, name: str = "TestPlayer", game_id: str = None) -> MagicMock:
    """
    Factory para crear un mock de Player.
    
    Args:
        player_id: ID del jugador
        name: Nombre del jugador
        game_id: ID del juego al que pertenece
    
    Returns:
        Mock de Player configurado
    """
    player = MagicMock(spec=Player)
    player.id = player_id
    player.name = name
    player.game_id = game_id
    player.is_in_social_disgrace = False
    player.revealed_secret_indexes = {}
    return player


def make_hand(player_id: int = 1, game_id: str = None, cards: list = None) -> MagicMock:
    """
    Factory para crear un mock de Hand.
    
    Args:
        player_id: ID del jugador dueño de la mano
        game_id: ID del juego
        cards: Lista de cartas en la mano
    
    Returns:
        Mock de Hand configurado
    """
    cards = (cards or []).copy()  # Usar copia para evitar mutaciones
    hand = MagicMock(spec=Hand)
    hand.cards = cards
    hand.player_id = player_id
    hand.game_id = game_id
    return hand


def make_game(
    game_id: str = "game-1",
    players: list = None,
    deck: list = None,
    played_sets: list = None,
    status: str = "started",
    started: bool = True
) -> MagicMock:
    """
    Factory para crear un mock de Game.
    
    Args:
        game_id: ID del juego
        players: Lista de jugadores en el juego
        deck: Mazo de cartas
        played_sets: Sets jugados en la mesa
        status: Estado del juego
        started: Si el juego está iniciado
    
    Returns:
        Mock de Game configurado
    """
    players = players or []
    deck = (deck or []).copy()
    played_sets = played_sets or []
    
    game = MagicMock(spec=Game)
    game.id = game_id
    game.status = status
    game.started = started
    game.finished = False
    game.played_sets = played_sets
    game.deck = deck
    game.discard_pile = []
    game.players = players
    game.turn_order = [p.name for p in players] if players else []
    game.current_turn_index = 0
    game.turn_player_id = players[0].id if players else None
    
    # Estructuras mutables usadas por la lógica de juego
    game.cartas_por_levantar = {}
    game.table_cards = []
    
    # Asegurar que played_sets y discard_pile sean listas reales
    if game.played_sets is None:
        game.played_sets = []
    if game.discard_pile is None:
        game.discard_pile = []
    
    return game
