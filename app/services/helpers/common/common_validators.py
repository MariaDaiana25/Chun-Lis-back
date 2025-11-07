"""
Validadores comunes compartidos entre todos los helpers (events, play, steal).
"""
from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand
from app.services.exceptions import GameError


def validate_player_turn(game: Game, player: Player) -> None:
    """
    Valida que sea el turno del jugador actual.
    
    Args:
        game: Instancia del juego
        player: Jugador que intenta realizar la acción
    
    Raises:
        GameError: Si no es el turno del jugador o el orden no está establecido
    """
    if not hasattr(game, 'turn_order') or not game.turn_order:
        raise GameError("Orden de turnos no establecido", code=400)
    
    current_player_name = game.turn_order[game.current_turn_index]
    if player.name != current_player_name:
        raise GameError("No es tu turno", code=403)


def validate_cards_in_hand(hand: Hand, card_names: list[str]) -> None:
    """
    Valida que todas las cartas especificadas estén en la mano del jugador.
    
    Args:
        hand: Mano del jugador
        card_names: Lista de nombres de cartas a validar
    
    Raises:
        GameError: Si alguna carta no está en la mano
    """
    for card in card_names:
        if card not in hand.cards:
            raise GameError(f"No posees la carta: {card}", code=400)
