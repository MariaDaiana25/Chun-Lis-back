from sqlalchemy import Column, Integer, String, ForeignKey, JSON
from sqlalchemy.orm import relationship
from app.db.database import Base


class Card(Base):
    __tablename__ = "cards"
    id = Column(Integer, primary_key=True, autoincrement=True)
    card_type = Column(String(100), nullable=False)
    #card_name =
    #card_description =
    
    # Esto dice: Cada carta (Card) pertenece a un juego (Game).
    # Y el juego sabe que tiene muchas cartas (cartas).
    game = relationship('Game', back_populates='cards')