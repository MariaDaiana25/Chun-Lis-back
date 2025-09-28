from sqlalchemy import Column, Integer, String, ForeignKey, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.ext.mutable import MutableList
from app.db.database import Base

from app.models.player_model import Player


class Hand(Base):
    __tablename__ = "hands"

    id = Column(Integer, primary_key=True, index=True)
    player_id = Column(Integer, ForeignKey("players.id"), nullable=False)
    game_id = Column(String(50), ForeignKey("games.id"), nullable=False)
    cards = Column(MutableList.as_mutable(JSON), default=[])

    #Esto dice: Cada mano (Hand) pertenece a una persona (Player).
    # también dice: "Esa persona tiene una mano (hand)."
    player = relationship("Player", back_populates="hand")

    # Esto dice: Cada mano (Hand) pertenece a un juego (Game).
    # Y el juego sabe que tiene muchas manos (hands).
    game = relationship('Game', back_populates='hands')