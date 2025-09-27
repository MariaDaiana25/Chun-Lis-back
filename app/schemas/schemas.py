from pydantic import BaseModel
from datetime import date

class JoinGameRequest(BaseModel):
    game_id: str
    player_name: str

class GameCreateRequest(BaseModel):
   name: str
   max_players: int

class GameStateResponse(BaseModel):
    id: str
    host_id: int | None = None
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

class EndTurnRequest(BaseModel):
    player_id: int
    game_id: str

class EndTurnResponse(BaseModel):
    success: bool
    # Estado de la partida (requerimiento Jira)
    game_state: GameStateResponse
    
    # Jugador que sigue (requerimiento Jira)  
    next_player_id: int
    next_player_name: str
    current_turn_index: int
    total_players: int

class DrawCardRequest(BaseModel):
    player_id: int
    game_id: str
    card_ids: list[str] 

class DrawCardResponse(BaseModel):
    player_id: int
    player_hand: list[str]
    draw_cards: list[str]
    remaining_deck: int
