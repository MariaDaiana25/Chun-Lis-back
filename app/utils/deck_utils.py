import random

def generar_mazo_inicial():
    # Puse 40 a modo de ejemplo.
    mazo = [f"carta_{i}" for i in range(1, 41)]
    random.shuffle(mazo)
    return mazo