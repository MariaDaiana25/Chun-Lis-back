# pylint: disable=missing-function-docstring

from sqlalchemy import Column, String, Integer, Boolean, ForeignKey
from sqlalchemy.orm import relationship

from app.db.database import Base


# Modelos relacionados a partidas y jugadores

class Game(Base):
    __tablename__ = "games"

    id = Column(String(50), primary_key=True)
    started = Column(Boolean, default=False)
    max_players = Column(Integer)
    private = Column(Boolean, default=False)

    players = relationship("Player", back_populates="game", cascade="all, delete-orphan")

    #Es una lista con todas las manos (cartas) que están en este juego.
    hands = relationship("Hand", back_populates="game")

class Player(Base):
    __tablename__ = "players"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    game_id = Column(String(50), ForeignKey("games.id"))

    game = relationship("Game", back_populates="players")

    # El jugador tiene una mano (o sea, sus cartas).
    # uselist=False significa que es solo UNA mano (no una lista de manos).
    hand = relationship("Hand", back_populates="player", uselist=False)