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

class DiscardCardRequest(BaseModel):
    player_id: int
    game_id: str
    card_ids: list[str] 


class DiscardCardResponse(BaseModel):
    card_ids: list[str]  
    remaining_cards_in_hand: int
    remaining_in_discard_deck: int
    success: bool

class DrawCardRequest(BaseModel):
    player_id: int
    game_id: str
    card_ids: list[str] 

class DrawCardResponse(BaseModel):
    player_id: int
    player_hand: list[str]
    draw_cards: list[str]
    remaining_deck: int
