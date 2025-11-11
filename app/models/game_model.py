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
    finished = Column(Boolean, default=False)  # Indica si la partida terminó
    max_players = Column(Integer)
    private = Column(Boolean, default=False)
    password = Column(String(255), nullable=True)  # Contraseña opcional para partidas privadas
    
    host_id = Column(Integer, nullable=True)  # ID del anfitrión (sin FK para evitar referencia circular)

    #Informacion relacionada al juego
    turn_order = Column(JSON, default=[])
    current_turn_index = Column(Integer, default=0) # Indice del jugador con turno actualizado
    draw_cards = Column(MutableList.as_mutable(JSON), default=[])
    discard_pile = Column(MutableList.as_mutable(JSON), default=[])
    deck = Column(MutableList.as_mutable(JSON), default=[])
    secretos_por_jugador = Column(MutableDict.as_mutable(JSON), default=dict)
    ultima_carta_visible = Column(String(100), nullable=True)  # Para guardar la última carta visible del mazo principal.
    draft_deck = Column(MutableList.as_mutable(JSON), default=[])  #MAS VALE QUE ANDE AHORA GIT

    cartas_por_levantar = Column(MutableDict.as_mutable(JSON), default=dict)  # {player_id: cantidad}

    # Etapa del turno actual: "main_action", "discard_and_end_turn", etc.
    turn_phase = Column(String(30), default="main_action")

    # Lista de sets jugados en la partida. Cada set puede tener estructura:
    # {"player_id": int, "player_name": str, "cards": [str], "type": str, "created_at": "iso"}
    played_sets = Column(MutableList.as_mutable(JSON), default=[])

    table_cards = Column(MutableList.as_mutable(JSON), default=list)

    # Campos para manejo de detectives que solicitan revelación
    current_target_player_id = Column(Integer, nullable=True)  # ID del jugador objetivo seleccionado
    pending_detective_set = Column(MutableDict.as_mutable(JSON), default=dict)  # Set detective pendiente de ejecutar

    # Campo para Dead Card Folly: guardar selecciones de cartas pendientes
    # Estructura: {"direction": "left"|"right", "card_selections": {player_id: card_index}}
    dead_card_folly_state = Column(MutableDict.as_mutable(JSON), default=dict)
    
    # Campo para Point your Suspicions: guardar votos pendientes
    # Estructura: {"votes": {player_id: voted_player_id}, "total_players": int, "card_player_id": int}
    point_your_suspicions_state = Column(MutableDict.as_mutable(JSON), default=dict)

    #TODO: mazo, draft
    players = relationship("Player", back_populates="game")
    #Es una lista con todas las manos (cartas) que están en este juego.
    hands = relationship("Hand", back_populates="game")