from pydantic import BaseModel
from datetime import date
from app.models.hand import Hand
from app.models.player import Player

class JoinGameRequest(BaseModel):
    game_id: str
    player_name: str

class GameStateResponse(BaseModel):
    id: str
    started: bool
    max_players: int
    players: list[str]
    player_id: int | None = None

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

class DiscardCardObligatedRQ(BaseModel):
    player_id: int
    game_id: str

class DiscardCardResponse(BaseModel):
    card_ids: list[str]  
    remaining_cards_in_hand: int
    remaining_in_discard_deck: int
    success: bool