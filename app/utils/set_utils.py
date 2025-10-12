"""Utilidades para validar y construir sets de cartas de detectives.

Funciones auxiliares reutilizables.

Funciones principales:
- classify_cards: separa comodines, cartas normales y valida formato básico.
- check_requirements: verifica que el set cumple la cantidad requerida por tipo.
- create_set_entry: genera el diccionario que representa un set jugado.
"""
from typing import List, Tuple, Dict
import datetime

# Reglas: tipo de carta -> cantidad requerida
REQUIRED = {
    "Hercule Poirot": 3,
    "Miss Marple": 3,
    "Mr Satterthwaite": 2,
    "Parker Pyne": 2,
    "Lady Eileen 'Bundle' Brent": 2,
    "Tommy Beresford": 2,
    "Tuppence Beresford": 2,
}

JOKER = "Harley Quin Wildcard"
# Carta especial que permite añadirse a sets de otros jugadores (Ariadne Oliver)
# La carta special Ariadne Oliver está comentada temporalmente hasta confirmar regla con el profesor
# La carta special Ariadne Oliver (constante disponible; su uso en la lógica puede estar temporalmente deshabilitado)
#ARIADNE = "Ariadne Oliver"


def classify_cards(card_ids: List[str], joker: str = JOKER) -> Tuple[List[str], List[str]]:
    """Separar cartas en non_jokers y jokers y validar formato básico.

    Devuelve (non_jokers, jokers). Lanza ValueError con mensaje en caso de error.
    """
    if not card_ids:
        raise ValueError("Debes enviar al menos una carta para jugar")

    jokers = [c for c in card_ids if c == joker]
    non_jokers = [c for c in card_ids if c != joker]

    if len(non_jokers) == 0:
        raise ValueError("No es posible jugar solo comodines como set")

    first_type = non_jokers[0]
    if any(c != first_type for c in non_jokers):
        raise ValueError("Las cartas no son del mismo tipo para formar un set")

    return non_jokers, jokers


def check_requirements(first_type: str, non_jokers: List[str], jokers: List[str]) -> None:
    """Verifica si el conjunto (non_jokers + jokers) cumple el requisito para el tipo.

    Lanza ValueError si no cumple.
    """
    required = REQUIRED.get(first_type)
    if required is None:
        raise ValueError(f"No se puede crear un set del tipo: {first_type}")
    total = len(non_jokers) + len(jokers)
    if total < required:
        raise ValueError(f"Set incompleto: se requieren {required} cartas (se tienen {total})")


def create_set_entry(player_id: int, player_name: str, cards: List[str], set_type: str) -> Dict:
    """genera el diccionario que representa un set jugado."""

    return {
        "player_id": player_id,
        "player_name": player_name,
        "cards": cards,
        "type": set_type,
        "created_at": datetime.datetime.utcnow().isoformat() + "Z"
    }
