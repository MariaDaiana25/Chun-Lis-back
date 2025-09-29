import pytest
from app.utils.deck_utils import generar_mazo_secretos_por_jugadores

# Mock simple para simular jugadores
class MockPlayer:
    def __init__(self, id, name):
        self.id = id
        self.name = name

def repartir_secretos(jugadores, mazo_secretos, cantidad_por_jugador):
    
    """
    Simula el reparto de secretos: cada jugador recibe hasta 'cantidad_por_jugador' cartas del mazo.
    """

    mazo = mazo_secretos.copy()
    resultado = {}
    for player in jugadores:
        resultado[player.id] = [mazo.pop(0) for _ in range(cantidad_por_jugador) if mazo]
    return resultado

    # Cada tupla representa un escenario de prueba:
    # - num_jugadores: cantidad de jugadores en la partida
    # - cantidad_por_jugador: cartas que recibe cada jugador
    # - expected_total: cantidad total de cartas en el mazo de secretos
    # - expected_specials: cartas especiales que deben estar presentes
    # - expected_secret_count: cantidad de cartas "Secret" en el mazo
    # Acá se cubren creo que todos los casos posibles de 2 a 6 jugadores según las reglas.

@pytest.mark.parametrize("num_jugadores, cantidad_por_jugador, expected_total, expected_specials, expected_secret_count", [
    (2, 3, 6, ["You're the Murderer!!"], 5),
    (3, 3, 9, ["You're the Murderer!!"], 8),
    (4, 3, 12, ["You're the Murderer!!"], 11),
    (5, 3, 15, ["You're the Murderer!!", "You're the Accomplice!"], 13),
    (6, 3, 18, ["You're the Murderer!!", "You're the Accomplice!"], 16),
])

def test_secretos_deck_and_reparto(num_jugadores, cantidad_por_jugador, expected_total, expected_specials, expected_secret_count):
    
    """
    Testea la generación del mazo de secretos y el reparto simulado entre jugadores.
    """

    jugadores = [MockPlayer(id=i, name=f"Jugador{i}") for i in range(1, num_jugadores+1)]
    mazo = generar_mazo_secretos_por_jugadores(num_jugadores)

    # Verifica cantidad total de cartas
    assert len(mazo) == expected_total

    # Verifica cartas especiales
    for special in expected_specials:
        assert special in mazo

    # Verifica cantidad de "Secret"
    assert sum(1 for c in mazo if c == "Secret") == expected_secret_count

    # Simula el reparto
    reparto = repartir_secretos(jugadores, mazo, cantidad_por_jugador)

    # Todos los jugadores reciben su mano
    assert set(reparto.keys()) == set(range(1, num_jugadores+1))

    # Cada jugador recibe hasta cantidad_por_jugador cartas
    for secretos in reparto.values():
        assert len(secretos) <= cantidad_por_jugador

    # Las cartas repartidas provienen del mazo original
    todas = [c for lista in reparto.values() for c in lista]
    for carta in todas:
        assert carta in mazo or carta in generar_mazo_secretos_por_jugadores(num_jugadores)