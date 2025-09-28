# pylint: disable=missing-function-docstring

import json
import os
import random

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.schemas.schemas import (
    DistributeCardsRequest,
    JoinGameRequest,
    GameStateResponse,
    StartGameRequest,
    StartGameResponse,
    EndTurnRequest,
    EndTurnResponse,
    GameCreateRequest,
    GameCreateResponse,
    SecretsDistributeRequest,
    SecretsDistributeResponse,
    DistributeCardsResponse)

from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand

from app.utils.websockets_manager import manager
from sqlalchemy.orm import selectinload

import uuid
from datetime import datetime
from app.schemas.deck_schema import DeckResponse

#LÓGICA DE NEGOCIO

async def join_game_logic(request: JoinGameRequest, session: AsyncSession) -> GameStateResponse:
    """
    CAMBIO IMPORTANTE: Ahora join_game usa jugadores YA REGISTRADOS en lugar de crear nuevos
    
    Flujo anterior:
    - join_game creaba un nuevo jugador con el nombre dado
    - Problema: jugadores duplicados en BD
    
    Flujo actual:
    - join_game busca un jugador registrado por player_id
    - Reutiliza el registro existente
    - Más consistente con create_game que también usa player_id
    """
    
    # Buscar la partida
    result = await session.execute(select(Game).options(selectinload(Game.players)).
                                   where(Game.id == request.game_id))
    game = result.scalars().first()

    if not game:
        raise HTTPException(status_code=404, detail="Partida no encontrada")
    
    if game.started:
        raise HTTPException(status_code=400, detail="La partida ya ha comenzado")
    
    if len(game.players) >= game.max_players:
        raise HTTPException(status_code=400, detail="La partida está llena")

    # CAMBIO: Buscar el jugador registrado por ID en lugar de crear uno nuevo
    player = await session.get(Player, request.player_id)
    if not player:
        raise HTTPException(status_code=404, detail=f"Jugador con ID {request.player_id} no encontrado")
    
    # Verificar que el jugador no esté ya en otra partida
    if player.game_id is not None:
        raise HTTPException(status_code=400, detail=f"El jugador {player.name} ya está en una partida")

    # Verificar que el jugador no esté ya en ESTA partida
    if any(p.id == request.player_id for p in game.players):
        raise HTTPException(status_code=400, detail="El jugador ya está en la partida")

    # CAMBIO: En lugar de crear nuevo jugador, actualizar el existente
    # Antes: new_player = Player(name=request.player_name, game_id=request.game_id)
    # Ahora: Reutilizar jugador registrado
    player.game_id = request.game_id
    await session.commit()

    #Esto actualiza el objeto game con los nuevos datos desde la base de datos (como el nuevo jugador agregado).
    await session.refresh(game)

    #Notificación por Websocket Broadcast
    await manager.broadcast(request.game_id, {
        "event": "player_joined",
        "player": player.name,  # CAMBIO: Usar player.name en lugar de request.player_name
        "players": [p.name for p in game.players]
    })

    #Devuelve el estado de la partida
    return GameStateResponse(
        id=game.id,
        started=game.started,
        max_players=game.max_players,
        players=[p.name for p in game.players]
    )


async def create_game_logic(request: GameCreateRequest, session: AsyncSession) -> GameCreateResponse:
    """
    Crear partida según Jira:
    - Crea la partida 
    - Une al creador como anfitrión
    - Crea su mano
    - Devuelve solo el ID
    """
    if request.max_players < 2:
        raise HTTPException(status_code=400, detail="Cantidad de jugadores insuficiente")
    if request.max_players > 6:
        raise HTTPException(status_code=400, detail="Cantidad de jugadores excesiva")
    
    try:
        # Verificar que el jugador existe
        host_player = await session.get(Player, request.player_id)
        if not host_player:
            raise HTTPException(status_code=404, detail=f"Jugador con ID {request.player_id} no encontrado")
        
        # Verificar que el jugador no esté ya en otra partida
        if host_player.game_id is not None:
            raise HTTPException(status_code=400, detail=f"El jugador {host_player.name} ya está en la partida {host_player.game_id}")
        
        game_id = str(uuid.uuid4())
        
        # Crear la partida
        new_game = Game(
            id=game_id,
            started=False,
            max_players=request.max_players,
            private=request.private,
            host_id=request.player_id
        )

        session.add(new_game)
        await session.commit()

        # Unir al creador a la partida (actualizar su game_id)
        host_player.game_id = game_id
        await session.commit()

        return GameCreateResponse(id=game_id)

    except HTTPException:
        await session.rollback()
        raise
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
    
    if len(game.players) < 2:            
        raise HTTPException(status_code=400, detail="Cantidad de jugadores insuficiente para iniciar")
    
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
        game.turn_order = turn_order  # Guardar el orden de turnos
        
        # Crear manos para todos los jugadores
        for player in game.players:
            new_hand = Hand(player_id=player.id, game_id=game_id, cards=[])
            session.add(new_hand)
        
        await session.commit()
        
        # Automaticamente repartir secretos y cartas iniciales
        player_ids = [player.id for player in game.players]
        
        # Repartir secretos
        secrets_request = SecretsDistributeRequest(
            game_id=game_id,
            player_ids=player_ids
        )
        await repartir_secretos(secrets_request, session)
        
        # Repartir cartas iniciales
        cards_request = DistributeCardsRequest(
            game_id=game_id,
            player_ids=player_ids
        )
        await repartir_cartas_iniciales(cards_request, session)
        
        await manager.broadcast(game_id, {
            "event": "game_started",
            "game_id": game_id,
            "turn_order": turn_order,
            "players": [p.name for p in game.players],
            "secrets_distributed": True,
            "cards_distributed": True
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

async def cantidad_mazo_regular_y_descarte(game_id: str, session: AsyncSession) -> DeckResponse:
    """
    Devuelve la cantidad de cartas en el mazo regular y en el descarte para un juego dado.
    """
    result = await session.execute(select(Game).where(Game.id == game_id))
    game = result.scalars().first()
    if not game:
        raise HTTPException(status_code=404, detail="Partida no encontrada")
    regular_count = len(game.regular_deck) if hasattr(game, 'regular_deck') and game.regular_deck else 0
    discard_count = len(game.discard_pile) if hasattr(game, 'discard_pile') and game.discard_pile else 0
    return DeckResponse(regular_deck_count=regular_count, discard_pile_count=discard_count)

    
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
    


async def repartir_cartas_iniciales(request: DistributeCardsRequest, session: AsyncSession)-> DistributeCardsResponse:
    #Esta funcion cumple con repartir a cada jugador 6 cartas:
    #Primero debe repartir una carta Not so Fast! a c/jugador
    #Luego mezclar el resto de cartas y repartir las 5 restantes a c/jugador


    #Verificar que la partida exista y este iniciada(started)
    result = await session.execute(select(Game).where(Game.id == request.game_id))
    game = result.scalars().first()

    if not game or not game.started:
        raise HTTPException(status_code=404, detail="Partida no encontrada o no iniciada")
    
    # Cargar archivo JSON fuera del try/catch principal para manejar errores específicos
    try:
        cards_file_path = os.path.join(os.path.dirname(__file__), "..", "models", "cards_and_secrets", "cards.json")
        with open(cards_file_path, 'r', encoding='utf-8') as f:
            cards_data = json.load(f)
    except Exception as e:
        raise HTTPException(status_code=500, detail="Error al cargar archivo de cartas") from e
    
    # Validaciones específicas fuera del try/catch general
    all_NSF_cards = [card for card in cards_data["cards"] if card["name"] == "Not so Fast!"]
    
    if len(all_NSF_cards) < len(request.player_ids):
        raise HTTPException(status_code=400, detail="No hay suficientes cartas 'Not so Fast!' para todos los jugadores")

    try:
        #Repartir 1 carta Not so Fast! a cada jugador
        NSF_cards_used = []  # Para trackear las cartas NSF utilizadas
        
        for idx, player_id in enumerate(request.player_ids):
            player = await session.get(Player, player_id)
            if not player:
                raise HTTPException(status_code=404, detail="Jugador no encontrado")
            
            # Asignar una carta NSF única a cada jugador
            nsf_card = all_NSF_cards[idx]
            NSF_cards_used.append(nsf_card)
            player.hand.append(nsf_card)
        
        #Mezclar el resto de cartas menos las que ya se repartieron anteriormente(segun su id)
        used_nsf_ids = [card["id"] for card in NSF_cards_used]
        remaining_cards = [card for card in cards_data["cards"] if card["id"] not in used_nsf_ids]
        random.shuffle(remaining_cards)

        game.deck = remaining_cards
        
        #Repartir las 5 cartas restantes a cada jugador
        for player_id in request.player_ids:
            player = await session.get(Player, player_id)
            if not player:
                continue  # Skip if player not found (already validated above)
                
            hand = await session.execute(select(Hand).where(Hand.player_id == player_id, Hand.game_id == request.game_id))
            player_hand = hand.scalars().first()
            if not player_hand:
                raise HTTPException(status_code=404, detail="Mano del jugador no encontrada")
            
            # Repartir 5 cartas a ESTE jugador específico
            for _ in range(5):
                if game.deck:
                    card = game.deck.pop(0)  # Repartir la primera carta del mazo
                    player.hand.append(card)  # Mantener consistencia con NSF cards

        await session.commit()
        return DistributeCardsResponse(
            game_id=request.game_id,
            player_ids=request.player_ids,
            cards=[player.cards for player in game.players]
        )
    except HTTPException:
        # Re-lanzar HTTPExceptions específicas sin modificar
        await session.rollback()
        raise
    except Exception as e:
        await session.rollback()
        raise HTTPException(status_code=500, detail="Error al repartir cartas") from e
