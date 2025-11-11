from sqlalchemy import Column, ForeignKey, String, Integer, Date, Text, JSON, Boolean
from app.db.database import Base
from sqlalchemy.orm import relationship
from sqlalchemy.ext.mutable import MutableDict

class Player(Base):
    __tablename__ = "players"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    birthdate = Column(Date, nullable=False)
    avatar = Column(Text, nullable=True)

    revealed_secrets = Column(MutableDict.as_mutable(JSON), default=dict)
    revealed_secret_indexes = Column(MutableDict.as_mutable(JSON), default=dict)
    is_in_social_disgrace = Column(Boolean, default=False)
    forever_disgraced = Column(Boolean, default=False)

    game_id = Column(String(50), ForeignKey("games.id", ondelete="SET NULL"), nullable=True)

    # Relaciones
    game = relationship("Game", back_populates="players")
    hand = relationship("Hand", back_populates="player", uselist=False)
