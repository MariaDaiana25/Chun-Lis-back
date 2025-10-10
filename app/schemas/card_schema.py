from pydantic import BaseModel

# Schemas para el manejo de cartas

class DrawCardRequest(BaseModel):
    player_id: int
    game_id: str
    card_ids: list[str] 

class DrawCardResponse(BaseModel):
    player_id: int
    player_hand: list[str]
    draw_cards: list[str]
    remaining_deck: int

class DrawFromDeckRequest(BaseModel):
    player_id: int

class DrawFromDeckResponse(BaseModel):
    player_id: int
    player_hand: list[str]
    added_card: str
    remaining_deck: int

class LastDiscardedCardsRequest(BaseModel): 
    player_id: int 
    game_id: str 
        
class LastDiscardedCardsResponse(BaseModel): 
    player_id: int 
    game_id: str 
    last_discarded_cards_id: list[str]
