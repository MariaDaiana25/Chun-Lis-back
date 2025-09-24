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
    name: str
    birthdate: date
    avatar: str | None = None

class PlayerResponse(BaseModel):
    id: int
    name: str
    birthdate: date
    avatar: str | None = None

class StartGameRequest(BaseModel):
    host_id: int

class StartGameResponse(BaseModel):
    id: str
    started: bool
    max_players: int
    players: list[str]
    turn_order: list[str]
    current_turn_index: int
