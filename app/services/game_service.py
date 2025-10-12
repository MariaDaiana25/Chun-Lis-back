# pylint: disable=missing-function-docstring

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
    GameCreateResponse,
    TurnInfoResponse,
    PassActionRequest,
    PassActionResponse,
    GetDeckTopRequest,
    GetDeckTopResponse)
from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand
from app.utils.websockets_manager import manager
from sqlalchemy.orm import selectinload
import uuid
from datetime import datetime
from app.schemas.deck_schema import DeckResponse
from app.utils.deck_utils import generar_mazo_inicial
from app.utils.deck_utils import generar_mazo_inicial, generar_mazo_secretos_por_jugadores
import random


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
            host_id=request.player_id,
            deck=generar_mazo_inicial(),  # Acá va la lista de cartas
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
        
        CARTAS_SECRETOS = 3
        CARTAS_INICIALES = 6
        jugadores = game.players

        # Generar ambos mazos
        mazo_principal = generar_mazo_inicial()
        mazo_secretos = generar_mazo_secretos_por_jugadores(len(jugadores))

        # Repartir secretos desde el mazo de secretos
        secretos_por_jugador = {}
        mazo_secretos_copia = mazo_secretos.copy()
        for player in jugadores:
            secretos = []
            i = 0
            while i < CARTAS_SECRETOS and mazo_secretos_copia:
                carta = mazo_secretos_copia.pop(0)
                secretos.append(carta)
                i += 1
            secretos_por_jugador[player.id] = secretos

        # Repartir cartas iniciales desde el mazo principal
        mazo_principal_copia = [c for c in mazo_principal if c != "Murderer Escapes!"]
        random.shuffle(mazo_principal_copia)
        manos_por_jugador = {}
        for player in jugadores:
            cartas_a_repartir = []
            i = 0
            while i < CARTAS_INICIALES and mazo_principal_copia:
                carta = mazo_principal_copia.pop(0)
                cartas_a_repartir.append(carta)
                i += 1
            manos_por_jugador[player.id] = cartas_a_repartir

        # Esto es para asegurar que 'Murderer Escapes!' esté al final del mazo principal
        cartas_repartidas = [carta for mano in manos_por_jugador.values() for carta in mano]
        mazo_final = [c for c in mazo_principal if c not in cartas_repartidas and c != "Murderer Escapes!"]
        mazo_final.append("Murderer Escapes!")

        for player in jugadores:
            result_hand = await session.execute(
                select(Hand).where(Hand.player_id == player.id, Hand.game_id == game_id)
            )
            hand = result_hand.scalars().first()
            cartas_a_repartir = manos_por_jugador.get(player.id, [])
            if hand:
                hand.cards = cartas_a_repartir
            else:
                new_hand = Hand(player_id=player.id, game_id=game_id, cards=cartas_a_repartir)
                session.add(new_hand)

        game.deck = mazo_principal_copia
        game.secretos_por_jugador = secretos_por_jugador

        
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

    # ===============================================
    # Validación: El jugador debe haber descartado al menos una carta antes de pasar el turno
    # y debe estar en la etapa correcta
    # ===============================================
    if game.turn_phase != "discard_and_end_turn":
        raise HTTPException(status_code=400, detail="No puedes terminar el turno sin pasar la acción principal y descartar.")

    result_hand = await session.execute(
        select(Hand).where(Hand.player_id == request.player_id, Hand.game_id == request.game_id)
    )
    hand = result_hand.scalars().first()
    if not hand:
        raise HTTPException(status_code=404, detail="Mano no encontrada")

    if not hasattr(game, "discard_pile") or not game.discard_pile:
        raise HTTPException(status_code=400, detail="Debes descartar al menos una carta antes de pasar el turno.")

    try:
        # Actualiza el campo jugador_con_turno, o sea al siguiente jugador.

        game.current_turn_index = (game.current_turn_index + 1) % len(game.turn_order)  # esto %(módulo) hace que cuando llegue al final, vuelva al principio.
        next_player_name = game.turn_order[game.current_turn_index]

    # Se establece la etapa del turno para el siguiente jugador
        game.turn_phase = "main_action"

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
    



async def pass_action_logic(request: PassActionRequest, session: AsyncSession) -> PassActionResponse:
    '''Permite al jugador pasar la acción principal y
    transiciona el estado del turno a para descartar y poder finalizar el turno'''
    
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

    # Guardar la etapa del turno en el modelo Game
        game.turn_phase = "discard_and_end_turn"
        await session.commit()

        await manager.broadcast(request.game_id, {
            "event": "action_passed",
            "game_id": request.game_id,
            "player": player.name,
            "message": f"{player.name} ha pasado su acción principal."
        })

        return PassActionResponse(
            success=True,
            phase="discard_and_end_turn",  # Nuevo estado del turno
            message="Decidiste no ejecutar acción. Tienes que descartar al menos una para terminar tu turno."
        )

    except Exception as e:
        await session.rollback()
        raise HTTPException(status_code=500, detail="Error al pasar la acción") from e




async def cantidad_mazo_regular_y_descarte(game_id: str, session: AsyncSession) -> DeckResponse:
    """
    Devuelve la cantidad de cartas en el mazo regular y en el descarte para un juego dado.
    """
    result = await session.execute(select(Game).where(Game.id == game_id))
    game = result.scalars().first()
    if not game:
        raise HTTPException(status_code=404, detail="Partida no encontrada")
    regular_count = len(game.deck) if hasattr(game, 'deck') and game.deck else 0
    discard_count = len(game.discard_pile) if hasattr(game, 'discard_pile') and game.discard_pile else 0
    return DeckResponse(regular_deck_count=regular_count, discard_pile_count=discard_count)




async def get_turn_info_logic(game_id: str, session: AsyncSession) -> TurnInfoResponse:
    """
    Devuelve información sobre el turno actual en una partida.
    """
    result = await session.execute(select(Game)
                                   .options(selectinload(Game.players))
                                   .where(Game.id == game_id))
    game = result.scalars().first()
    if not game:
        raise HTTPException(status_code=404, detail="Partida no encontrada")
    if not game.started:
        raise HTTPException(status_code=400, detail="La partida no ha comenzado")
    if not game.turn_order or len(game.turn_order) == 0:
        raise HTTPException(status_code=400, detail="Orden de turnos no establecido")
    
    current_player_name = game.turn_order[game.current_turn_index]
    current_player = next((p for p in game.players if p.name == current_player_name), None)
    if not current_player:
        raise HTTPException(status_code=500, detail="Error interno: jugador en turno no encontrado")

    return TurnInfoResponse(
        game_id=game.id,
        current_player_id=current_player.id,
        current_player_name=current_player.name,
        turn_order=game.turn_order,
        current_turn_index=game.current_turn_index,
        total_players=len(game.players)
    )

async def finish_game_logic(game_id: str, session: AsyncSession):
    """
    Finaliza la partida indicada por game_id.

    """
    # 1. Buscar la partida por ID
    result = await session.execute(select(Game).where(Game.id == game_id))
    game = result.scalars().first()
    if not game:
        raise HTTPException(status_code=404, detail="Partida no encontrada")

    # 2. Verificar si el mazo está vacío
    if len(game.deck) == 0:
        print("DEBUG deck:", game.deck)
        print("DEBUG discard_pile:", game.discard_pile)
        print("DEBUG secretos_por_jugador:", game.secretos_por_jugador)
        # Por reglas, la carta visible al vaciar el mazo es siempre 'Murderer Escapes!'
        asesino_nombre = None
        for player_id, secretos in game.secretos_por_jugador.items():
            if "You're the Murderer!!" in secretos:
                asesino = await session.get(Player, player_id)
                asesino_nombre = asesino.name if asesino else None
                break
        game.finished = True
        await session.commit()
        return {"winner": asesino_nombre, "reason": "The Murderer Escapes!"}
    


async def get_deck_top_cards_logic(request: GetDeckTopRequest, session: AsyncSession)->GetDeckTopResponse:
    result = await session.execute(select(Game).where(Game.id == request.game_id))
    game = result.scalars().first()
    if (len(game.draft_deck) > 3):
        top_cards = list(game.draft_deck)[:3]
    else:
        top_cards = list(game.draft_deck)[:len(game.draft_deck)]
    return GetDeckTopResponse(top_cards=top_cards)