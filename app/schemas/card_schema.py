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
    
    
class SocialFauxPasRequest(BaseModel):
    game_id: str
    player_id: int
    target_id: int
    social_faux_pas_id: str

class SocialFauxPasResponse(BaseModel):
    success: bool
    player_id: int
    target_id: int
    revealed_card_id: str

class RevealSecretFromSocialFauxPasRequest(BaseModel):
    game_id: str
    player_id: int
    secret_index: int

class RevealSecretFromSocialFauxPasResponse(BaseModel):
    success: bool
    player_id: int
    revealed_secret: str
    entered_social_disgrace: bool