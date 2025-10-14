from sqlalchemy import JSON, Boolean, Column, ForeignKey, String, Integer, Date, Text
from app.db.database import Base
from sqlalchemy.orm import relationship
from sqlalchemy.ext.mutable import MutableList, MutableDict

class Player(Base):
    __tablename__ = "players"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    birthdate = Column(Date, nullable=False)
    avatar = Column(Text, nullable=True)
    # Use as_mutable with the JSON type, but provide the default on the Column
    # itself as a callable (dict) to avoid sharing a single mutable instance.
    revealed_secrets = Column(MutableDict.as_mutable(JSON), default=dict)
    is_in_social_disgrace : Boolean = Column(Boolean, default=False)
    forever_disgraced : Boolean = Column(Boolean, default=False)

    game_id = Column(String(50), ForeignKey("games.id"), nullable=True)
    
    # Relaciones
    game = relationship("Game", back_populates="players")
    hand = relationship("Hand", back_populates="player", uselist=False)