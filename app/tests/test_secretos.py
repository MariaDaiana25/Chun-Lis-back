# pylint: disable=missing-function-docstring, unused-import

import pytest
from unittest.mock import MagicMock
from app.utils.deck_utils import repartir_secretos

class MockPlayer:
    def __init__(self, id, name):
        self.id = id
        self.name = name

def test_repartir_secretos_logica():

    # Simula 4 jugadores
    
    jugadores = [MockPlayer(id=i, name=f"Jugador{i}") for i in range(1, 5)]
    carta_asesino = "asesino"
    cartas_secretos = ["asesino"] + [f"secreto{i}" for i in range(1, 18)]

    secretos = repartir_secretos(jugadores, carta_asesino, cartas_secretos)

    # Verifica que todos los jugadores recibieron una carta
    assert set(secretos.keys()) == {1, 2, 3, 4}

    # Verifica que solo uno tiene el asesino
    asesinos = [v for v in secretos.values() if "asesino" in v]
    assert len(asesinos) == 1

    # Verifica que todos recibieron 3 secretos
    for secretos_jugador in secretos.values():
        assert len(secretos_jugador) == 3

    # Verifica que no hay cartas repetidas entre jugadores
    todas_las_cartas = [carta for lista in secretos.values() for carta in lista]
    assert len(todas_las_cartas) == len(set(todas_las_cartas))