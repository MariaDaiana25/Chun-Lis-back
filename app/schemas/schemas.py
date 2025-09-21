from pydantic import BaseModel

class JoinGameRequest(BaseModel):
    game_id: str
    player_name: str

class GameStateResponse(BaseModel):
    id: str
    started: bool
    max_players: int
    players: list[str]
    player_id: int

class CardResponse(BaseModel):
    cards: list[str]