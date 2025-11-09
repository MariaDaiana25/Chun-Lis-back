from pydantic import BaseModel
from datetime import date

class JoinGameRequest(BaseModel):
    game_id: str
    # CAMBIO: Se cambió de player_name a player_id para reutilizar jugadores registrados
    # Antes: player_name: str  # Creaba nuevos jugadores cada vez
    # Ahora: player_id: int    # Usa jugadores ya registrados
    player_id: int
    password: str | None = None  # Contraseña opcional para unirse a partidas privadas

class GameCreateRequest(BaseModel):
    player_id: int  # El jugador que crea la partida (se convierte en host)
    max_players: int
    private: bool = False  # Siempre pública
    password: str | None = None  # Contraseña opcional para partidas privadas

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


# Esquema para listar jugadores (incluye game_id)
class PlayerSchema(BaseModel):
    id: int
    name: str
    birthdate: date
    avatar: str | None = None
    game_id: str | None = None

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

class DiscardCardObligatedRequest(BaseModel):
    player_id: int
    game_id: str
    card_id: str  # Solo una carta

class DiscardCardObligatedResponse(BaseModel):
    card_id: str  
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

class PassActionRequest(BaseModel):
    player_id: int
    game_id: str

class PassActionResponse(BaseModel):
    success: bool
    phase: str
    message: str

class TurnInfoResponse(BaseModel):
    game_id: str
    current_player_id: int       # jugador que está en turno
    current_player_name: str
    turn_order: list[str]        # lista de nombres en el orden de los turnos
    current_turn_index: int
    total_players: int


class GetDeckTopRequest(BaseModel):
    game_id: str

class GetDeckTopResponse(BaseModel):
    top_cards: list[str]


# --- Draft: Tomar carta del draft ---
class TakeDraftCardRequest(BaseModel):
    game_id: str
    player_id: int
    draft_index: int  # índice de la carta a tomar (0, 1 o 2)

class TakeDraftCardResponse(BaseModel):
    taken_card: str
    draft: list[str]
    player_hand: list[str]
    


class PlaySetRequest(BaseModel):
    player_id: int
    game_id: str | None = None
    card_ids: list[str]
    target_set_index: int | None = None
    # Campos para efectos de detectives (Poirot, Miss Marple, etc.)
    effect_target_player_id: int | None = None  # ID del jugador objetivo del efecto
    effect_secret_index: int | None = None  # Índice del secreto a revelar/robar
    # Opcional: preferencia de dónde reponer cartas después de jugar.
    # Valores válidos: 'deck' (mazo principal), 'draft' (draft) o una lista como
    # ['deck','draft'] para indicar orden por carta (permite mezclar). Si no se envía,
    # se usa el comportamiento por defecto: intentar del mazo principal y luego del draft.
    # Nota: la API soporta opciones para reponer la mano, pero en este endpoint
    # preferimos no mostrarlas aquí: para reponer, usá los endpoints de draw manualmente.


class PlaySetResponse(BaseModel):
    success: bool
    message: str
    player_hand: list[str] | None = None
    played_sets: list[dict] | None = None


class StealSetRequest(BaseModel):
    player_id: int  # ID del jugador que roba
    target_player_id: int  # ID del jugador al que se le roba
    set_index: int  # Índice del set a robar (en game.played_sets)
    # Fuente para reponer la mano después de robar: 'deck', 'draft' o lista mezclada ['deck','draft']
    # (Las opciones de reponer se manejan vía endpoints de draw manual; no están incluidas
    # en este esquema para mantener la UI de juego simple.)


class StealSetResponse(BaseModel):
    success: bool
    message: str
    played_sets: list[dict] | None = None
    player_hand: list[str] | None = None


class SelectTargetRequest(BaseModel):
    game_id: str
    player_id: int
    target_id: int
    
class SelectTargetResponse(BaseModel):
    succes: bool 
    player_id: int
    target_id: int


class QuitGameLobbyRequest(BaseModel):
    player_id: int
    game_id: str

class QuitGameLobbyResponse(BaseModel):
    success: bool

class CancelGameLobbyRequest(BaseModel):
    host_id: int
    game_id: str

class CancelGameLobbyResponse(BaseModel):
    success: bool
    
class SocialDisgraceRequest(BaseModel):
   game_id: str
   player_id : int
   card_played: str | None = None
  
class SocialDisgraceResponse(BaseModel):
   player_id: int
   social_disgrace: bool


# --- Active Games: Obtener partidas activas de un jugador ---
class ActiveGameRequest(BaseModel):
    player_id: int

class ActiveGameInfo(BaseModel):
    game_id: str
    host_id: int | None = None
    started: bool
    max_players: int
    player_count: int
    
class ActiveGameResponse(BaseModel):
    player_id: int
    active_games: list[ActiveGameInfo]
