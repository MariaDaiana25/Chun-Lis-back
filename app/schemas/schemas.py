from pydantic import BaseModel
from datetime import date

class JoinGameRequest(BaseModel):
    game_id: str
    player_name: str

class GameStateResponse(BaseModel):
    id: str
    started: bool
    max_players: int
    players: list[str]

class PlayerCreate(BaseModel):
    nombre: str
    fecha_nacimiento: date
    avatar: str | None = None

class PlayerResponse(BaseModel):
    id: int
    nombre: str
    fecha_nacimiento: date
    avatar: str | None = None