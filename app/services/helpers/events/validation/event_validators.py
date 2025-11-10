"""
Validadores para cartas de evento
"""
from typing import Any

from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand
from app.services.exceptions import GameError
from app.services.helpers.common import validate_player_turn


def validate_event_play(
    game: Game,
    player: Player,
    hand: Hand,
    event_card_name: str,
    extra_data: dict[str, Any]
) -> None:
    """
    Validaciones generales para jugar una carta de evento.
    
    Args:
        game: Instancia del juego
        player: Jugador que juega la carta
        hand: Mano del jugador
        event_card_name: Nombre de la carta de evento
        extra_data: Datos adicionales según el evento
    
    Raises:
        GameError: Si alguna validación falla
    """
    # Validar que el juego está en fase activa
    if not game.started or game.finished:
        raise GameError(
            "Solo puedes jugar cartas de evento durante la fase activa",
            code=400
        )
    
    # --- INICIO DE MODIFICACIÓN ---
    
    # EXCEPCIÓN 1: "Dead Card Folly"
    is_dead_card_folly_submission = (
        event_card_name == "Dead Card Folly" and 
        extra_data.get("card_index") is not None and
        extra_data.get("phase") != "card_swap"
    )
    
    # EXCEPCIÓN 2: "Point your Suspicions"
    # (Un jugador envía su voto individual o revelación de secreto)
    is_pys_voting_submission = (
        event_card_name == "Point your Suspicions" and
        (extra_data.get("voted_player_id") is not None or 
         extra_data.get("secret_index") is not None)
    )
    
    # Validar turno EXCEPTO para Dead Card Folly o Votación PYS
    if not is_dead_card_folly_submission and not is_pys_voting_submission:
        # Validar que es el turno del jugador (usando función común)
        validate_player_turn(game, player)
    
    # Validar que el jugador tiene la carta de evento en su mano
    # EXCEPTO cuando es una sumisión de Dead Card Folly O una votación PYS
    if extra_data and extra_data.get("_is_steal_revealed"):
        pass
    elif is_dead_card_folly_submission:
        pass
    elif is_pys_voting_submission:
        # Es un voto, no necesita tener la carta de evento en la mano
        pass
    elif not hand.cards or event_card_name not in hand.cards:
        raise GameError(
            f"No tienes la carta '{event_card_name}' en tu mano",
            code=400
        )
    
    # Validación específica: extra_data debe ser un dict
    if extra_data is None:
        raise GameError("extra_data no puede ser None, usa {} si está vacío", code=400)
    
    if not isinstance(extra_data, dict):
        raise GameError("extra_data debe ser un diccionario", code=400)


def validate_extra_data_for_event(
    event_card_name: str,
    extra_data: dict[str, Any]
) -> None:
    """
    Validaciones específicas de extra_data según el tipo de evento.
    
    Args:
        event_card_name: Nombre de la carta de evento
        extra_data: Datos adicionales a validar
    
    Raises:
        GameError: Si los datos requeridos no están presentes
    """
    # Mapeo de eventos a campos requeridos en extra_data
    required_fields = {
        "Cards off the table": ["target_player_id"],
        "Another Victim": ["set_index", "target_player_id"],
        "Look into the ashes": [],  # Opcional: card_selection en fase 2
        "And then there was one more...": ["source_player_id", "secret_index", "target_player_id"],
        "Delay the murderer's escape!": [],  # Opcional: card_selection en fase 2
        "Early train to Paddington": []  # No requiere extra_data
    }
    
    # --- INICIO DE MODIFICACIÓN ---
    # No validar 'extra_data' para Point your Suspicions o Dead Card Folly,
    # ya que sus 'extra_data' cambian según la fase.
    # Sus efectos individuales (effects/) manejan la validación.
    if event_card_name in ("Point your Suspicions", "Dead Card Folly"):
        return
    # --- FIN DE MODIFICACIÓN ---
    
    required = required_fields.get(event_card_name, [])
    
    for field in required:
        if field not in extra_data or extra_data[field] is None:
            raise GameError(
                f"El evento '{event_card_name}' requiere '{field}' en extra_data",
                code=400
            )
