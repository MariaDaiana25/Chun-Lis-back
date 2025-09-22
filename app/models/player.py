from sqlalchemy import Column, String, Integer, Date, Text, ForeignKey
from sqlalchemy.orm import relationship
from app.db.database import Base

class Player(Base):
    __tablename__ = "players"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    birthdate = Column(Date, nullable=False)
    avatar = Column(Text, nullable=True)
    game_id = Column(String(50), ForeignKey("games.id"))

    game = relationship("Game", back_populates="players")
    
    # El jugador tiene una mano (o sea, sus cartas).
    # uselist=False significa que es solo UNA mano (no una lista de manos).
    hand = relationship("Hand", back_populates="player", uselist=False)
