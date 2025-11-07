"""
Validaciones para jugar sets de cartas.
"""
from app.services.exceptions import GameError
from app.utils.set_utils import classify_cards, JOKER
from app.services.helpers.common import validate_player_turn, validate_cards_in_hand


def validate_play_set_request(game, player, hand, request):
    """
    Valida precondiciones del request para jugar un set y clasifica las cartas.
    
    Args:
        game: Instancia del juego
        player: Jugador que intenta jugar
        hand: Mano del jugador
        request: PlaySetRequest
    
    Returns:
        Tuple (non_jokers, jokers, first_type, target_idx)
    
    Raises:
        GameError: Si alguna validación falla
    """
    # Validar existencia de entidades
    if not game:
        raise GameError("Partida no encontrada", code=404)
    if not player:
        raise GameError("Jugador no encontrado", code=404)
    if not hand:
        raise GameError("Mano no encontrada", code=404)
    
    # Validar turno (usando función común)
    validate_player_turn(game, player)
    
    # Validar cartas enviadas
    if not request.card_ids or len(request.card_ids) == 0:
        raise GameError("Debes enviar al menos una carta para jugar", code=400)

    # Verificar propiedad de cartas (usando función común)
    validate_cards_in_hand(hand, request.card_ids)

    # Clasificar cartas
    try:
        non_jokers, jokers = classify_cards(request.card_ids, joker=JOKER)
    except ValueError as e:
        raise GameError(str(e), code=400)

    if not non_jokers:
        raise GameError("No se detectaron cartas válidas en la jugada", code=400)

    first_type = non_jokers[0]
    target_idx = request.target_set_index

    # Si el índice objetivo no es válido, tratarlo como nuevo set
    if target_idx is not None and (not hasattr(game, 'played_sets') or not game.played_sets):
        target_idx = None

    return non_jokers, jokers, first_type, target_idx
