from typing import Optional
from pydantic import BaseModel


class RevealSecretRequest(BaseModel):
    player_id: int
    game_id: str
    secret: Optional[str] = None
    secret_index: Optional[int] = None

class RevealSecretResponse(BaseModel):
    revealed_secret: Optional[str] = None
    success : bool

class HideSecretRequest(BaseModel):
    player_id: int
    game_id: str
    secret: str

class HideSecretResponse(BaseModel):
    hidden_secret: str
    success: bool
    was_in_social_disgrace: bool
    social_disgrace_removed: bool

class StealSecretRequest(BaseModel):
    game_id: str
    secret_index: int
    destination_player: int
    origin_player: int

class StealSecretResponse(BaseModel):
    stolen_secret: str
    success: bool