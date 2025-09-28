# pylint: disable=missing-function-docstring

from sqlalchemy import JSON, Column, String, Integer, Boolean, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.ext.mutable import MutableList, MutableDict

from app.db.database import Base


# Modelos relacionados a partidas y jugadores

class Game(Base):
    __tablename__ = "games"
    #Estado de la partida
    id = Column(String(50), primary_key=True)
    started = Column(Boolean, default=False)
    max_players = Column(Integer)
    private = Column(Boolean, default=False)
    
    host_id = Column(Integer, nullable=True)  # ID del anfitrión (sin FK para evitar referencia circular)

    #Informacion relacionada al juego
    turn_order = Column(JSON, default=[])
    current_turn_index = Column(Integer, default=0) # Indice del jugador con turno actualizado
    draw_cards = Column(MutableList.as_mutable(JSON), default=[]) 
    discard_pile = Column(MutableList.as_mutable(JSON), default=[])
    deck = Column(MutableList.as_mutable(JSON), default=[]) 
    secretos_por_jugador = Column(MutableDict.as_mutable(JSON), default=dict)

    #TODO: mazo, draft
    players = relationship("Player", back_populates="game", cascade="all, delete-orphan")
    #Es una lista con todas las manos (cartas) que están en este juego.
    hands = relationship("Hand", back_populates="game")