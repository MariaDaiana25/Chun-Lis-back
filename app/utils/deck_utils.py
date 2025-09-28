import random

def generar_mazo_inicial():
    # Puse 40 a modo de ejemplo.
    mazo = [f"carta_{i}" for i in range(1, 41)]
    random.shuffle(mazo)
    return mazo

cartas_secretos = [
    "asesino", "secreto1", "secreto2", "secreto3", "secreto4", "secreto5",
    "secreto6", "secreto7", "secreto8", "secreto9", "secreto10",
    "secreto11", "secreto12", "secreto13", "secreto14", "secreto15",
    "secreto16", "secreto17"
]

def repartir_secretos(jugadores, carta_asesino, cartas_secretos):
    """
    Reparte las cartas secretas entre los jugadores.
    - Un jugador recibe la carta de asesino y 2 secretos normales.
    - Los demás reciben 3 secretos normales.
    - cartas_secretos debe tener al menos (3 * n_jugadores - 1) cartas normales + 1 asesino.
    """

    if len(jugadores) < 2:
        raise ValueError("Debe haber al menos 2 jugadores")
    if carta_asesino not in cartas_secretos:
        raise ValueError("La carta de asesino debe estar en la lista de secretos")
    # Quitar asesino de la lista de normales
    cartas_normales = [c for c in cartas_secretos if c != carta_asesino]
    jugador_asesino = random.choice(jugadores)
    secretos_por_jugador = {}
    usados = set()
    # Asignar asesino
    secretos_asesino = [carta_asesino]
    normales_para_asesino = random.sample([c for c in cartas_normales if c not in usados], 2)
    usados.update(normales_para_asesino)
    secretos_asesino.extend(normales_para_asesino)
    secretos_por_jugador[jugador_asesino.id] = secretos_asesino
    # Asignar normales a los demás
    for jugador in jugadores:
        if jugador.id == jugador_asesino.id:
            continue
        normales = random.sample([c for c in cartas_normales if c not in usados], 3)
        usados.update(normales)
        secretos_por_jugador[jugador.id] = normales
    return secretos_por_jugador