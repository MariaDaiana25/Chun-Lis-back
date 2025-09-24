# pylint: disable=missing-function-docstring

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.schemas.schemas import JoinGameRequest, GameStateResponse
from app.models.game import Game, Player
from app.utils.websockets_manager import manager
from sqlalchemy.orm import selectinload
import uuid

#LÓGICA DE NEGOCIO
async def create_game_logic (max_players: int, session: AsyncSession):
    #Excepciones
    if max_players < 2:
        raise HTTPException(status_code=400, detail="Cantidad de jugadores insuficiente")
    if max_players > 6:
        raise HTTPException(status_code=400, detail="Cantidad de jugadores excesiva")
    
    try:
        #id de la partida
        game_id = str(uuid.uuid4())

        #Crear partida
        new_game =  Game( 
            id = game_id,
            started = False,
            max_players = max_players,
        )

        session.add(new_game)
        await session.commit()

        #id partida creada
        return {"id": game_id}
    
    except:
        #rollback para no persisitir datos de una creación fallida
        await session.rollback()
        #creación de partida fallida
        raise HTTPException(status_code=500, detail="No se pudo crear la partida")