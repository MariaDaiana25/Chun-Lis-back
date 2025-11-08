import random


# --- MAZO PRINCIPAL ---
def generar_mazo_inicial():
    cartas_cantidades = [
        ("Harley Quin Wildcard", 4),
        ("Ariadne Oliver", 3),
        ("Miss Marple", 3),
        ("Parker Pyne", 3),
        ("Tommy Beresford", 2),
        ("Lady Eileen 'Bundle' Brent", 3),
        ("Tuppence Beresford", 2),
        ("Hercule Poirot", 3),
        ("Mr Satterthwaite", 2),
        ("Not so fast", 10),
        ("Blackmailed", 1),
        ("Social Faux Pas", 3),
        ("Delay the murderer's escape!", 3),
        ("Point your suspicions", 3),
        ("Dead Card Folly", 3),
        ("Another Victim", 2),
        ("Look into the ashes", 3),
        ("Card trade", 3),
        ("And then there was one more...", 2),
        ("Early train to Paddington", 2),
        ("Cards off the table", 1)
    ]
    mazo = []
    for nombre, cantidad in cartas_cantidades:
        mazo.extend([nombre] * cantidad)
    random.shuffle(mazo)

    # Esto es para asegurar que 'Murderer Escapes!' esté al final del mazo principal
    mazo = [carta for carta in mazo if carta != "Murderer Escapes!"] + ["Murderer Escapes!"]
    return mazo


# --- MAZO DE SECRETOS SEGÚN CANTIDAD DE JUGADORES ---
def generar_mazo_secretos_por_jugadores(num_jugadores):
    """
    Genera el mazo de secretos según la cantidad de jugadores, basado en las reglas:
    - 2 jugadores: 5 "Secret" + "You're The Murderer!!"
    - 3 jugadores: 8 "Secret" + "You're The Murderer!!"
    - 4 jugadores: 11 "Secret" + "You're The Murderer!!"
    - 5 jugadores: 13 "Secret" + "You're The Murderer!!" + "You're The Accomplice!"
    - 6 jugadores: 16 "Secret" + "You're The Murderer!!" + "You're The Accomplice!"
    """
    if num_jugadores == 2:
        mazo = ["Secret"] * 5 + ["You're the Murderer!!"]
    elif num_jugadores == 3:
        mazo = ["Secret"] * 8 + ["You're the Murderer!!"]
    elif num_jugadores == 4:
        mazo = ["Secret"] * 11 + ["You're the Murderer!!"]
    elif num_jugadores == 5:
        mazo = ["Secret"] * 13 + ["You're the Murderer!!", "You're the Accomplice!"]
    elif num_jugadores == 6:
        mazo = ["Secret"] * 16 + ["You're the Murderer!!", "You're the Accomplice!"]
    else:
        raise ValueError("Cantidad de jugadores inválida para el mazo de secretos")
    random.shuffle(mazo)
    return mazo