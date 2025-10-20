from typing import Optional
from pydantic import BaseModel


class RevealSecretRequest(BaseModel):
    player_id: int
    game_id: str
    secret: str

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