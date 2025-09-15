# pylint: disable=missing-function-docstring

from sqlalchemy import Column, String, Integer, Boolean, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.ext.declarative import declarative_base

# Modelos relacionados a partidas y jugadores

Base = declarative_base()

class Game(Base):
    __tablename__ = "games"

    id = Column(String(50), primary_key=True)
    started = Column(Boolean, default=False)
    max_players = Column(Integer)
    private = Column(Boolean, default=False)

    players = relationship("Player", back_populates="game", cascade="all, delete-orphan")

class Player(Base):
    __tablename__ = "players"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    game_id = Column(String(50), ForeignKey("games.id"))

    game = relationship("Game", back_populates="players")