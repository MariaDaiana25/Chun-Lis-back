from pydantic import BaseModel

class DeckResponse(BaseModel):
    regular_deck_count: int
    discard_pile_count: int
