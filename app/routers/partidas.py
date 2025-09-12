# endpoints REST

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(prefix="/partidas", tags=["partidas"])

class Partida(BaseModel):
    nombre: str
    max_jugadores: int
    anfitrion: str

@router.post("/")
def crear_partida(p: Partida):
    # Lógica para guardar en la DB
    return {"msg": "Partida creada", "data": p}