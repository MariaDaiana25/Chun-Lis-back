# pylint: disable=missing-function-docstring

import json
import os
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.schemas.schemas import (
    JoinGameRequest,
    GameStateResponse,
    StartGameRequest,
    StartGameResponse,
    EndTurnRequest,
    EndTurnResponse,
    GameCreateRequest,
    SecretsDistributeRequest,
    SecretsDistributeResponse)
from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand
from app.utils.websockets_manager import manager
from sqlalchemy.orm import selectinload
import uuid
from datetime import datetime
from random import random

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



async def create_game_logic (request: GameCreateRequest, session: AsyncSession):
    if request.max_players < 2:
        raise HTTPException(status_code=404, detail="Cantidad de jugadores insuficiente")
    if request.max_players > 6:
        raise HTTPException(status_code=404, detail="Cantidad de jugadores excesiva")
    
    try:
        game_id = str(uuid.uuid4())
        
        new_host = Player(name=request.name, game_id=game_id)
        session.add(new_host)
        await session.commit()
        
        await session.refresh(new_host)
        
        new_game = Game( 
            id = game_id,
            name = request.name,
            started = False,
            max_players = request.max_players,
            host_id = new_host.id
        )

        session.add(new_game)
        await session.commit()
        
        new_hand = Hand(player_id=new_host.id, game_id=game_id, cards=[])
        session.add(new_hand)
        await session.commit()

        await session.refresh(new_game)

        return GameStateResponse(id=new_game.id,
                                 started=new_game.started,
                                 max_players=new_game.max_players,
                                 players=[new_host.name])

    except Exception as exc:
        await session.rollback()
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


async def start_game_logic(game_id: str, request: StartGameRequest, session: AsyncSession)-> StartGameResponse:
    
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
        # Actualizar el estado de la partida
        game.started = True
        game.turn_order = turn_order
        game.current_turn_index = 0
        
        # Marcar el objeto como modificado(dirty) y guardar cambios (Importante)
        session.add(game)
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
    

#   TERMINAR TURNO

async def end_turn_logic(request: EndTurnRequest, session: AsyncSession) -> EndTurnResponse:
    """
    Lógica para terminar el turno de un jugador

    """
    # Busca la partida con todos los jugadores

    result = await session.execute(
        select(Game).options(selectinload(Game.players)).where(Game.id == request.game_id)
    )
    game = result.scalars().first()

    if not game:
        raise HTTPException(status_code=404, detail="Partida no encontrada")
    
    if not game.started:
        raise HTTPException(status_code=400, detail="La partida no ha comenzado")

    # Verifica que el jugador existe y está en la partida

    player = await session.get(Player, request.player_id)
    if not player or player.game_id != request.game_id:
        raise HTTPException(status_code=404, detail="Jugador no está en la partida")

    # Verifica que sea el turno del jugador
    if not game.turn_order or len(game.turn_order) == 0:
        raise HTTPException(status_code=400, detail="Orden de turnos no establecido")
    
    current_player_name = game.turn_order[game.current_turn_index]
    if player.name != current_player_name:
        raise HTTPException(status_code=403, detail="No es tu turno")

    try:
        # Actualiza el campo jugador_con_turno, o sea al siguiente jugador.

        game.current_turn_index = (game.current_turn_index + 1) % len(game.turn_order)  # esto %(módulo) hace que cuando llegue al final, vuelva al principio.
        next_player_name = game.turn_order[game.current_turn_index]
        
        # Encontrar el ID del siguiente jugador
        next_player = None
        for p in game.players:
            if p.name == next_player_name:
                next_player = p
                break
        
        # Marcar el objeto como modificado y guardar los cambios
        session.add(game)
        await session.commit()

        # Notificación por WebSocket
        await manager.broadcast(request.game_id, {
            "event": "turn_ended",
            "game_id": request.game_id,
            "previous_player": player.name,
            "current_player": next_player_name,
            "current_turn_index": game.current_turn_index,
            "turn_order": game.turn_order
        })

        # Crear el estado de la partida

        game_state = GameStateResponse(
            id=game.id,
            started=game.started,
            max_players=game.max_players,
            players=[p.name for p in game.players]
        )

        # Retornar respuesta
        return EndTurnResponse(
            success=True,
            game_state=game_state,
            next_player_id=next_player.id if next_player else 0,
            next_player_name=next_player_name,
            current_turn_index=game.current_turn_index,
            total_players=len(game.players)
        )

    except Exception as e:
        await session.rollback()
        raise HTTPException(status_code=500, detail="Error al terminar el turno") from e
    

    
async def repartir_secretos(request: SecretsDistributeRequest, session: AsyncSession)-> SecretsDistributeResponse:
    result = await session.execute(select(Game).options(selectinload(Game.players)).where(Game.id == request.game_id))
    game = result.scalars().first()

    if not game:
        raise HTTPException(status_code=404, detail="Partida no encontrada")

    if not game.started:
        raise HTTPException(status_code=400, detail="La partida no ha comenzado")
    
    try:
        secrets_file_path = os.path.join(os.path.dirname(__file__), "..", "models", "cards_and_secrets", "secrets.json")
        with open(secrets_file_path, 'r', encoding='utf-8') as f:
            secrets_data = json.load(f)
        
        varios_secrets = [secret for secret in secrets_data["secrets"] 
                         if secret["name"] == "Varios"]
        
        murderer_secret = next((secret for secret in secrets_data["secrets"] 
                               if secret["name"] == "Your'e the Murderer!"), None)
        accomplice_secret = next((secret for secret in secrets_data["secrets"] 
                                if secret["name"] == "Your'e the Accomplice!"), None)
        
        player_ids_list = list(request.player_ids)
        #Designar el asesino
        murderer_id = random.choice(player_ids_list)
        
        accomplice_id = None
        if len(player_ids_list) >= 5:
            remaining_players = [pid for pid in player_ids_list if pid != murderer_id]
            accomplice_id = random.choice(remaining_players)
        
        normal_players_count = len(player_ids_list)
        if murderer_id:
            normal_players_count -= 1
        if accomplice_id:
            normal_players_count -= 1

        secrets_needed = normal_players_count * 3 + 2  # +2 para asesino y cómplice
        available_secrets = varios_secrets.copy()
        while len(available_secrets) < secrets_needed:
            available_secrets.extend(varios_secrets)
        
        # Mezclar los secretos disponibles
        random.shuffle(available_secrets)
        
        secret_index = 0
        
        #Repartir secretos
        for player_id in player_ids_list:
            player = await session.get(Player, player_id)
            if player:
                if player_id == murderer_id:
                    # Asesino: secreto especial + 2 "Varios"
                    player_secrets = [murderer_secret] if murderer_secret else []
                    for _ in range(2):
                        if secret_index < len(available_secrets):
                            player_secrets.append(available_secrets[secret_index])
                            secret_index += 1
                    player.secrets = player_secrets
                elif player_id == accomplice_id:
                    # Cómplice: secreto especial + 2 "Varios"
                    player_secrets = [accomplice_secret] if accomplice_secret else []
                    for _ in range(2):
                        if secret_index < len(available_secrets):
                            player_secrets.append(available_secrets[secret_index])
                            secret_index += 1
                    player.secrets = player_secrets
                else:
                    # Jugadores normales: 3 "Varios"
                    player_secrets = []
                    for _ in range(3):
                        if secret_index < len(available_secrets):
                            player_secrets.append(available_secrets[secret_index])
                            secret_index += 1
                    player.secrets = player_secrets
        
        await session.commit()

        await manager.broadcast(request.game_id, {
            "event": "secrets_distributed",
            "murderer_id": murderer_id,
            "accomplice_id": accomplice_id,
            "secrets": {p.id: p.secrets for p in game.players}
        })
        
        return SecretsDistributeResponse(
            game_id=request.game_id,
            murderer_id=murderer_id,
            accomplice_id=accomplice_id,
            players_secrets={p.id: p.secrets for p in game.players}
        )
    except Exception as e:
        await session.rollback()
        raise HTTPException(status_code=500, detail="Error al repartir secretos") from e
    

