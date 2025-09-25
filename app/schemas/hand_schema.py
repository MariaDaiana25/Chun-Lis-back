from pydantic import BaseModel

class HandResponse(BaseModel):
    player_id: int
    cards: list[str]