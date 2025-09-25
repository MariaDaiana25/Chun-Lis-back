# pylint: disable=missing-function-docstring

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.schemas.schemas import JoinGameRequest, GameStateResponse, StartGameRequest, StartGameResponse
from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand
from app.utils.websockets_manager import manager
from sqlalchemy.orm import selectinload
import uuid
from datetime import datetime

#LÓGICA DE NEGOCIO

async def join_game_logic(request: JoinGameRequest, session: AsyncSession) -> GameStateResponse:
    
    #Buscar Partida
    result = await session.execute(select(Game).options(selectinload(Game.players)).
                                   where(Game.id == request.game_id))
    game = result.scalars().first()

    if not game:
        raise HTTPException(status_code=404, detail="Partida no encontrada")
    
    if game.started:
        raise HTTPException(status_code=400, detail="La partida ya ha comenzado")
    
    if len(game.players) >= game.max_players:
        raise HTTPException(status_code=400, detail="La partida está llena")

    if any(player.name == request.player_name for player in game.players):
        raise HTTPException(status_code=400, detail="El jugador ya está en la partida")

    
    #Agregar jugador nuevo
    new_player = Player(name=request.player_name, game_id=request.game_id)
    session.add(new_player)
    await session.commit()

    # Se actualiza el jugador para obtener el ID
    await session.refresh(new_player)

    new_hand = Hand(player_id=new_player.id, game_id=request.game_id, cards=[])
    session.add(new_hand)
    await session.commit()

    #Esto actualiza el objeto game con los nuevos datos desde la base de datos (como el nuevo jugador agregado).
    await session.refresh(game)

    #Notificación por Websocket Broadcast
    await manager.broadcast(request.game_id, {
        "event": "player_joined",
        "player": request.player_name,
        "players": [p.name for p in game.players]
    })

    #Devuelve el estado de la partida
    return GameStateResponse(
        id=game.id,
        started=game.started,
        max_players=game.max_players,
        players=[p.name for p in game.players]
    )


async def create_game_logic (max_players: int, private: bool, session: AsyncSession):
    #Excepciones
    if max_players < 2:
        raise HTTPException(status_code=404, detail="Cantidad de jugadores insuficiente")
    if max_players > 6:
        raise HTTPException(status_code=404, detail="Cantidad de jugadores excesiva")
    if id is None:
        raise HTTPException(status_code=404, detail="La partida no existe")
    
    try:
        #id de la partida
        game_id = str(uuid.uuid4())

        #Crear partida
        new_game =  Game( 
            id = game_id,
            started = False,
            max_players = max_players,
            private = private,
        )

        session.add(new_game)
        await session.commit()

        #id partida creada
        return {"id": game_id}
    
    except Exception as exc:
        #rollback para no persisitir datos de una creación fallida
        await session.rollback()
        #creación de partida fallida
        raise HTTPException(status_code=500, detail="No se pudo crear la partida") from exc



async def list_games_logic(session: AsyncSession) -> list[GameStateResponse]:
    if session is None:
        raise HTTPException(status_code=500, detail="Error al conectar con el servidor")
    
    try:
        result = await session.execute(select(Game).options(selectinload(Game.players)))
        games = result.scalars().all()

        games_list = [
            GameStateResponse(
                id=game.id,
                started=game.started,
                max_players=game.max_players,
                players=[player.name for player in game.players]
            )
            for game in games
        ]

        for game in games:
            await manager.broadcast(game.id, {
                "event": "list-games",
                "games": [
                    {
                        "id": g.id,
                        "started": g.started,
                        "max_players": g.max_players,
                        "current_players": len(g.players),
                        "players": g.players
                    } for g in games_list
                ]
            })

        
        return games_list
    except Exception as e:
        await session.rollback()
        raise HTTPException(status_code=500, detail="Error al listar partidas") from e


async def start_game_logic(game_id: str, request: StartGameRequest, session: AsyncSession):
    
    result = await session.execute(select(Game).options(selectinload(Game.players)).where(Game.id == game_id))
    game = result.scalars().first()

    if not game:
        raise HTTPException(status_code=404, detail="La partida no existe")
        
    if game.started:            
        raise HTTPException(status_code=400, detail="La partida ya ha comenzado")
    
    if len(game.players) < 3:            
        raise HTTPException(status_code=400, detail="Cantidad de jugadores insuficiente")
    
    host_player = None
    for player in game.players:
        if player.id == request.host_id:
            host_player = player
            break
    if not host_player:
        raise HTTPException(status_code=403, detail="Solo el host puede iniciar la partida")
        
    AC_birthdate = datetime.strptime("08/15/1890", "%m/%d/%Y").date() #Agatha Christie birthdate
    first_player = min(game.players, key = lambda p: abs((p.birthdate - AC_birthdate).days))
    turn_order = [first_player.name]
    for player in game.players:
        if player != first_player:
            turn_order.append(player.name)
    
    try:
        game.started = True
        await session.commit()
        
        await manager.broadcast(game_id, {
            "event": "game_started",
            "game_id": game_id,
            "turn_order": turn_order,
            "players": [p.name for p in game.players]
        })
        
        return StartGameResponse(
            id=game.id,
            started=game.started,
            max_players=game.max_players,
            players=[p.name for p in game.players],
            turn_order=turn_order,
            current_turn_index=0
        )
    except Exception as e:
        await session.rollback()
        raise HTTPException(status_code=500, detail="No se pudo iniciar la partida") from e