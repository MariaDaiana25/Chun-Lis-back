# pylint: disable=missing-function-docstring

from sqlalchemy import JSON, Column, String, Integer, Boolean, ForeignKey
from sqlalchemy.orm import relationship

from app.db.database import Base


# Modelos relacionados a partidas y jugadores

class Game(Base):
    __tablename__ = "games"
    #Burocracia de Sistema
    id = Column(String(50), primary_key=True)
    started = Column(Boolean, default=False)
    max_players = Column(Integer)
    private = Column(Boolean, default=False)
    #Informacion de la partida
    turn_order = Column(JSON, default=[])
    current_turn_index = Column(Integer, default=0) 
    discard_pile = Column(JSON, default=[]) 
    #TODO: mazo, draft
    players = relationship("Player", back_populates="game", cascade="all, delete-orphan")
    #Es una lista con todas las manos (cartas) que están en este juego.
    hands = relationship("Hand", back_populates="game")
    #Cartas disponibles y tomadas del mazo
    deck = Column(JSON,default=[])
    draw_cards = Column(JSON,default=[])
