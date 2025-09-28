from pydantic import BaseModel
from datetime import date

class JoinGameRequest(BaseModel):
    game_id: str
    # CAMBIO: Se cambió de player_name a player_id para reutilizar jugadores registrados
    # Antes: player_name: str  # Creaba nuevos jugadores cada vez
    # Ahora: player_id: int    # Usa jugadores ya registrados
    player_id: int

class GameCreateRequest(BaseModel):
    player_id: int  # El jugador que crea la partida (se convierte en host)
    max_players: int
    private: bool = False  # Siempre pública

class GameCreateResponse(BaseModel):
    id: str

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
    # Estado de la partida
    game_state: GameStateResponse
    
    # Jugador que sigue
    next_player_id: int
    next_player_name: str
    current_turn_index: int
    total_players: int


class SecretsDistributeRequest(BaseModel):
    game_id: str
    player_ids: list[int]

class SecretsDistributeResponse(BaseModel):
    game_id: str
    murderer_id: int
    accomplice_id: int | None
    players_secrets: dict[int, list[dict]]

class DistributeCardsRequest(BaseModel):
    game_id: str
    player_ids: list[int]

class DistributeCardsResponse(BaseModel):
    game_id: str
    player_ids: list[int]
    cards: list[dict]