from unittest.mock import MagicMock
from app.models.game_model import Game
from app.models.hand_model import Hand
from app.models.player_model import Player


def make_player(player_id: int = 1, name: str = "Player1", game_id: str = "game-1") -> MagicMock:
    p = MagicMock(spec=Player)
    p.id = player_id
    p.name = name
    p.game_id = game_id
    return p


def make_hand(player_id: int = 1, game_id: str = "game-1", cards: list | None = None) -> MagicMock:
    cards = (cards or ["Card1", "Card2", "Card3", "Card4", "Card5", "Card6"]).copy()
    h = MagicMock(spec=Hand)
    h.cards = cards
    h.player_id = player_id
    h.game_id = game_id
    return h


def make_game(game_id: str = "game-1", players: list | None = None, deck: list | None = None, played_sets: list | None = None, status: str = "started") -> MagicMock:
    players = players or []
    deck = deck or []
    played_sets = played_sets or []
    g = MagicMock(spec=Game)
    g.id = game_id
    g.status = status
    g.started = (status == "started")
    g.played_sets = played_sets
    g.deck = deck.copy()
    g.discard_pile = []
    g.players = players
    g.turn_order = [p.name for p in players] if players else []
    g.current_turn_index = 0
    # Estructuras mutables usadas por la lógica de juego
    g.cartas_por_levantar = {}
    # estructuras visibles en la mesa
    g.table_cards = []
    # asegurar que played_sets y discard_pile sean listas reales
    if g.played_sets is None:
        g.played_sets = []
    if g.discard_pile is None:
        g.discard_pile = []
    return g
