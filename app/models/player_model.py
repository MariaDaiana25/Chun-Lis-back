from sqlalchemy import Column, ForeignKey, String, Integer, Date, Text, JSON
from app.db.database import Base
from sqlalchemy.orm import relationship

class Player(Base):
    __tablename__ = "players"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    birthdate = Column(Date, nullable=False)
    avatar = Column(Text, nullable=True)

    game_id = Column(String(50), ForeignKey("games.id"), nullable=False)

    secrets = Column(JSON, nullable=True)
    # Relaciones
    game = relationship("Game", back_populates="players")
    hand = relationship("Hand", back_populates="player", uselist=False)
