# pylint: disable=missing-function-docstring

from app.services.exceptions import GameError
from sqlalchemy.ext.asyncio import AsyncSession
from app.utils.sqlalchemy_safe import safe_flag_modified
from sqlalchemy.future import select
from app.schemas.schemas import (
    JoinGameRequest,
    GameStateResponse,
    StartGameRequest, StartGameResponse,
    EndTurnRequest, EndTurnResponse,
    GameCreateRequest, GameCreateResponse,
    TurnInfoResponse,
    PassActionRequest, PassActionResponse,
    GetDeckTopRequest, GetDeckTopResponse,
    PlaySetRequest, PlaySetResponse,
    StealSetRequest, StealSetResponse,
    TakeDraftCardRequest, TakeDraftCardResponse,
    SelectTargetResponse, SelectTargetRequest,
    QuitGameLobbyRequest, QuitGameLobbyResponse,
    CancelGameLobbyRequest, CancelGameLobbyResponse,
    SocialDisgraceRequest, SocialDisgraceResponse
    )
from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand
from app.utils.websockets_manager import manager
from app.utils.set_utils import (
    classify_cards,
    check_requirements,
    create_set_entry,
    REQUIRED,
    JOKER
    #ARIADNE,
)
from sqlalchemy.orm import selectinload
from app.services.helpers.play.play_orchestrator import orchestrate_play_set
from app.services.helpers.steal.steal_orchestrator import orchestrate_steal_set
import uuid
from datetime import datetime
from collections import Counter
from app.schemas.deck_schema import DeckResponse
from app.utils.deck_utils import generar_mazo_inicial
from app.utils.deck_utils import generar_mazo_inicial, generar_mazo_secretos_por_jugadores
from app.services.helpers.play.play_utils import set_cartas_por_levantar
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
        raise GameError("Partida no encontrada", code=404)
    if game.started:
        raise GameError("La partida ya ha comenzado", code=400)
    if len(game.players) >= game.max_players:
        raise GameError("La partida está llena", code=400)
    
    # Verificar contraseña si la partida la requiere
    if game.password is not None:
        if request.password is None:
            raise GameError("Esta partida requiere contraseña", code=403)
        if request.password != game.password:
            raise GameError("Contraseña incorrecta", code=403)
    
    # CAMBIO: Buscar el jugador registrado por ID en lugar de crear uno nuevo
    player = await session.get(Player, request.player_id)
    if not player:
        raise GameError(f"Jugador con ID {request.player_id} no encontrado", code=404)
    # Verificar que el jugador no esté ya en otra partida
    if player.game_id is not None:
        raise GameError(f"El jugador {player.name} ya está en una partida", code=400)
    # Verificar que el jugador no esté ya en ESTA partida
    if any(p.id == request.player_id for p in game.players):
        raise GameError("El jugador ya está en la partida", code=400)

    # CAMBIO: En lugar de crear nuevo jugador, actualizar el existente
    # Antes: new_player = Player(name=request.player_name, game_id=request.game_id)
    # Ahora: Reutilizar jugador registrado
    player.game_id = request.game_id
    
    # Limpiar estados de partidas anteriores
    player.revealed_secret_indexes = {}
    player.revealed_secrets = {}
    player.is_in_social_disgrace = False
    player.forever_disgraced = False
    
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
        raise GameError("Cantidad de jugadores insuficiente", code=400)
    if request.max_players > 6:
        raise GameError("Cantidad de jugadores excesiva", code=400)
    
    try:
        # Verificar que el jugador existe
        host_player = await session.get(Player, request.player_id)
        if not host_player:
            raise GameError(f"Jugador con ID {request.player_id} no encontrado", code=404)
        # Verificar que el jugador no esté ya en otra partida
        if host_player.game_id is not None:
            raise GameError(f"El jugador {host_player.name} ya está en la partida {host_player.game_id}", code=400)
        
        game_id = str(uuid.uuid4())
        
        # Crear la partida
        new_game = Game(
            id=game_id,
            started=False,
            max_players=request.max_players,
            private=request.private,
            password=request.password,  # Guardar contraseña opcional
            host_id=request.player_id,
            deck=generar_mazo_inicial(),  # Acá va la lista de cartas
        )

        session.add(new_game)
        await session.commit()

        # Unir al creador a la partida (actualizar su game_id)
        host_player.game_id = game_id
        
        # Limpiar estados de partidas anteriores del host
        host_player.revealed_secret_indexes = {}
        host_player.revealed_secrets = {}
        host_player.is_in_social_disgrace = False
        host_player.forever_disgraced = False
        
        await session.commit()

        return GameCreateResponse(id=game_id)

    except GameError:
        await session.rollback()
        raise
    except Exception as exc:
        await session.rollback()
        raise GameError("No se pudo crear la partida", code=500) from exc


async def list_games_logic(session: AsyncSession) -> list[GameStateResponse]:
    if session is None:
        raise GameError("Error al conectar con el servidor", code=500)
    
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

        # Ordenar: primero partidas no llenas (de mayor a menor jugadores), luego partidas llenas al final
        games_list.sort(key=lambda g: (len(g.players) >= g.max_players, -len(g.players)))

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
        raise GameError("Error al listar partidas", code=500) from e


async def start_game_logic(game_id: str, request: StartGameRequest, session: AsyncSession)-> StartGameResponse:
    
    result = await session.execute(select(Game).options(selectinload(Game.players)).where(Game.id == game_id))
    game = result.scalars().first()

    if not game:
        raise GameError("La partida no existe", code=404)
    if game.started:
        raise GameError("La partida ya ha comenzado", code=400)
    if len(game.players) < 2:
        raise GameError("Cantidad de jugadores insuficiente para iniciar", code=400)
    host_player = None
    for player in game.players:
        if player.id == request.host_id:
            host_player = player
            break
    if not host_player:
        raise GameError("Solo el host puede iniciar la partida", code=403)
        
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
        CARTAS_INICIALES = 5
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

        # Evitar que un mismo jugador reciba tanto el asesino como el cómplice
        MURDERER_STR = "You're the Murderer!!"
        ACCOMPLICE_VARIANTS = ("You're the Accomplice!", "You're the Accomplice!!")

        for pid, secrets in secretos_por_jugador.items():
            # Si este jugador tiene asesino y también algún cómplice, intentar mover el cómplice
            if MURDERER_STR in secrets:
                for accomp in ACCOMPLICE_VARIANTS:
                    if accomp in secrets:
                        moved = False
                        # Primer intento: buscar otro jugador sin secretos especiales y con al menos una carta 'Secret'
                        for other_pid, other_secrets in secretos_por_jugador.items():
                            if other_pid == pid:
                                continue
                            has_special = any(s == MURDERER_STR or s in ACCOMPLICE_VARIANTS for s in other_secrets)
                            if not has_special:
                                try:
                                    idx_accomp = secrets.index(accomp)
                                    idx_other = other_secrets.index('Secret')
                                except ValueError:
                                    # Si no hay 'Secret' en el otro jugador, seguir buscando
                                    continue
                                # Intercambiar para que el otro jugador reciba el cómplice y este jugador recupere un 'Secret'
                                other_secrets[idx_other], secrets[idx_accomp] = secrets[idx_accomp], other_secrets[idx_other]
                                moved = True
                                break

                        # Fallback: si no encontramos un jugador sin especiales, intercambiar con cualquier jugador que tenga 'Secret'
                        if not moved:
                            for other_pid, other_secrets in secretos_por_jugador.items():
                                if other_pid == pid:
                                    continue
                                try:
                                    idx_accomp = secrets.index(accomp)
                                    idx_other = other_secrets.index('Secret')
                                except ValueError:
                                    continue
                                other_secrets[idx_other], secrets[idx_accomp] = secrets[idx_accomp], other_secrets[idx_other]
                                moved = True
                                break
                        # Una vez movido (o intentado), no seguir buscando más variantes para este jugador
                        break

        # Verificar y asignar asesino si no fue entregado
        asesino_entregado = False
        for secretos in secretos_por_jugador.values():
            if "You're the Murderer!!" in secretos:
                asesino_entregado = True
                break
        if not asesino_entregado:
            # Buscar jugador con menos secretos especiales y asignar asesino
            jugador_objetivo = min(secretos_por_jugador, key=lambda k: sum(1 for s in secretos_por_jugador[k] if s != "Secret"))
            # Reemplazar una carta "Secret" por el asesino
            for idx, carta in enumerate(secretos_por_jugador[jugador_objetivo]):
                if carta == "Secret":
                    secretos_por_jugador[jugador_objetivo][idx] = "You're the Murderer!!"
                    break

        # Repartir cartas iniciales desde el mazo principal
        # Según las reglas: 1 "Not so fast..." + 5 cartas aleatorias = 6 cartas totales

        # --- REPARTO SEGURO DE 'Not so fast' ---
        mazo_principal_copia = [c for c in mazo_principal if c != "Murderer Escapes!"]
        random.shuffle(mazo_principal_copia)
        # Sacar del mazo la cantidad exacta de 'Not so fast' necesarias
        not_so_fast_cartas = []
        for _ in range(len(jugadores)):
            try:
                idx = mazo_principal_copia.index("Not so fast")
            except ValueError:
                raise GameError("No hay suficientes cartas 'Not so fast' en el mazo para repartir a todos los jugadores", code=500)
            not_so_fast_cartas.append(mazo_principal_copia.pop(idx))
        manos_por_jugador = {}
        # Guardar las cartas aleatorias repartidas (sin la 'Not so fast' garantizada)
        cartas_aleatorias_repartidas = []
        for idx, player in enumerate(jugadores):
            cartas_aleatorias = []
            i = 0
            while i < CARTAS_INICIALES and mazo_principal_copia:
                carta = mazo_principal_copia.pop(0)
                cartas_aleatorias.append(carta)
                i += 1
            cartas_a_repartir = [not_so_fast_cartas[idx]] + cartas_aleatorias
            manos_por_jugador[player.id] = cartas_a_repartir

        # --- FILTRADO CORRECTO: Draft siempre de 3 cartas, filtrado exacto ---
        temp_mazo = mazo_principal.copy()
        # Eliminar todas las cartas repartidas a manos (incluyendo 'Not so fast'), draft y descarte
        cartas_repartidas_manos = []
        for mano in manos_por_jugador.values():
            cartas_repartidas_manos.extend(mano)
        # Tomar la carta superior para el descarte
        if len(temp_mazo) < 4:
            raise GameError("No hay suficientes cartas para iniciar el juego (mazo muy pequeño)", code=500)
        discard_card = temp_mazo.pop(0)
        # Tomar las siguientes 3 cartas para el draft (siempre 3)
        draft_deck = []
        for _ in range(3):
            draft_deck.append(temp_mazo.pop(0))
        # Filtrar del mazo principal todas las cartas repartidas a manos, draft y descarte
        cartas_repartidas_total = cartas_repartidas_manos + [discard_card] + draft_deck
        counter_mazo = Counter(mazo_principal)
        counter_repartidas = Counter(cartas_repartidas_total)
        # Para cada carta, eliminar solo la cantidad mínima entre las repartidas y las que existen en el mazo
        cartas_a_eliminar = {c: min(counter_mazo[c], counter_repartidas[c]) for c in counter_repartidas}
        mazo_final = []
        temp_counter = Counter()
        for c in mazo_principal:
            if c == "Murderer Escapes!":
                continue
            if cartas_a_eliminar.get(c, 0) > 0 and temp_counter[c] < cartas_a_eliminar[c]:
                temp_counter[c] += 1
                continue
            mazo_final.append(c)
        mazo_final.append("Murderer Escapes!")

        # Asignar draft y descarte
        discard_pile = [discard_card]

        # --- INICIALIZACIÓN DE DESCARTE Y DRAFT SEGÚN LAS REGLAS ---
        # Ya realizado arriba con draft_and_discard, no repetir extracción

        if hasattr(game, "_sa_instance_state"):
            safe_flag_modified(game, "discard_pile")
            safe_flag_modified(game, "played_sets")
        # --- CHEQUEO DE INTEGRIDAD: sumar todas las cartas y comparar con el total inicial ---
        total_mazo_inicial = len(generar_mazo_inicial())
        total_secretos_inicial = len(generar_mazo_secretos_por_jugadores(len(jugadores)))
        total_inicial = total_mazo_inicial + total_secretos_inicial

        total_manos = sum(len(mano) for mano in manos_por_jugador.values())
        total_secretos = sum(len(s) for s in secretos_por_jugador.values())
        total_draft = len(draft_deck)
        total_descarte = len(discard_pile)
        total_mazo = len(mazo_final)
        total_actual = total_manos + total_secretos + total_draft + total_descarte + total_mazo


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

        # Asignar los mazos y pilas al juego
        game.deck = mazo_final
        game.draft_deck = draft_deck
        game.discard_pile = discard_pile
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
        raise GameError("No se pudo iniciar la partida", code=500) from e
    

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
        raise GameError("Partida no encontrada", code=404)
    if not game.started:
        raise GameError("La partida no ha comenzado", code=400)
    player = await session.get(Player, request.player_id)
    if not player or player.game_id != request.game_id:
        raise GameError("Jugador no está en la partida", code=404)
    if not game.turn_order or len(game.turn_order) == 0:
        raise GameError("Orden de turnos no establecido", code=400)
    current_player_name = game.turn_order[game.current_turn_index]
    if player.name != current_player_name:
        raise GameError("No es tu turno", code=403)
    if game.turn_phase != "discard_and_end_turn":
        raise GameError("No puedes terminar el turno sin pasar la acción principal y descartar.", code=400)
    result_hand = await session.execute(
        select(Hand).where(Hand.player_id == request.player_id, Hand.game_id == request.game_id)
    )
    hand = result_hand.scalars().first()
    if not hand:
        raise GameError("Mano no encontrada", code=404)
    
    # Validar que el jugador tenga 6 cartas en mano (o que no haya más cartas disponibles)
    if len(hand.cards) < 6:
        # Verificar si hay cartas disponibles para levantar
        deck_has_cards = hasattr(game, 'deck') and game.deck and len(game.deck) > 0
        draft_has_cards = hasattr(game, 'draft') and game.draft and len(game.draft) > 0
        
        if deck_has_cards or draft_has_cards:
            raise GameError(
                f"Debes tener 6 cartas en mano antes de terminar tu turno. Actualmente tienes {len(hand.cards)} cartas. "
                "Usa /deck/draw para levantar del mazo o /draft/take para tomar del draft.",
                code=400
            )
    
    # Permitir terminar el turno si hay cartas en el descarte o si el jugador jugó cartas visibles en la mesa
    # (por ejemplo, "Another Victim" queda en `game.table_cards`).
    player_table_cards = []
    if hasattr(game, 'table_cards') and game.table_cards:
        # Filtrar las entradas de la mesa que fueron jugadas por este jugador
        player_table_cards = [tc for tc in game.table_cards if tc.get('player_id') == player.id]

    if (not hasattr(game, "discard_pile") or not game.discard_pile) and not player_table_cards:
        raise GameError("Debes descartar al menos una carta antes de pasar el turno.", code=400)

    try:
        # Actualiza el índice de turno al siguiente jugador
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


        # Permitir que el nuevo jugador reponga hasta 6 cartas si tiene menos
        if next_player:
            result_hand = await session.execute(
                select(Hand).where(Hand.player_id == next_player.id, Hand.game_id == game.id)
            )
            next_hand = result_hand.scalars().first()
            if next_hand:
                needed = 6 - len(next_hand.cards)
                if needed > 0:
                    set_cartas_por_levantar(game, next_player.id, needed)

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
        raise GameError("Error al terminar el turno", code=500) from e



async def pass_action_logic(request: PassActionRequest, session: AsyncSession) -> PassActionResponse:
    '''Permite al jugador pasar la acción principal y
    transiciona el estado del turno a para descartar y poder finalizar el turno'''
    
    # Busca la partida con todos los jugadores
    result = await session.execute(
        select(Game).options(selectinload(Game.players)).where(Game.id == request.game_id)
    )
    game = result.scalars().first()

    if not game:
        raise GameError("Partida no encontrada", code=404)
    if not game.started:
        raise GameError("La partida no ha comenzado", code=400)
    player = await session.get(Player, request.player_id)
    if not player or player.game_id != request.game_id:
        raise GameError("Jugador no está en la partida", code=404)
    if not game.turn_order or len(game.turn_order) == 0:
        raise GameError("Orden de turnos no establecido", code=400)
    current_player_name = game.turn_order[game.current_turn_index]
    if player.name != current_player_name:
        raise GameError("No es tu turno", code=403)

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
        raise GameError("Error al pasar la acción", code=500) from e




async def cantidad_mazo_regular_y_descarte(game_id: str, session: AsyncSession) -> DeckResponse:
    """
    Devuelve la cantidad de cartas en el mazo regular y en el descarte para un juego dado.
    """
    result = await session.execute(select(Game).where(Game.id == game_id))
    game = result.scalars().first()
    if not game:
        raise GameError("Partida no encontrada", code=404)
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
        raise GameError("Partida no encontrada", code=404)
    if not game.started:
        raise GameError("La partida no ha comenzado", code=400)
    if not game.turn_order or len(game.turn_order) == 0:
        raise GameError("Orden de turnos no establecido", code=400)
    
    current_player_name = game.turn_order[game.current_turn_index]
    current_player = next((p for p in game.players if p.name == current_player_name), None)
    if not current_player:
        raise GameError("Error interno: jugador en turno no encontrado", code=500)

    return TurnInfoResponse(
        game_id=game.id,
        current_player_id=current_player.id,
        current_player_name=current_player.name,
        turn_order=game.turn_order,
        current_turn_index=game.current_turn_index,
        total_players=len(game.players)
    )


async def delete_players_and_game(game: Game, session: AsyncSession) -> None:
    result_players = await session.execute(select(Player).where(Player.game_id == game.id))
    players = result_players.scalars().all()
    for player in players:
        player.game_id = None

    result_hands = await session.execute(select(Hand).where(Hand.game_id == game.id))
    hands = result_hands.scalars().all()
    for hand in hands:
        await session.delete(hand)

    await session.flush()
    await session.delete(game)
    await session.commit()


async def finish_game_logic(game_id: str, session: AsyncSession):
    """
    Finaliza la partida indicada por game_id.

    """
    # 1. Buscar la partida por ID
    result = await session.execute(select(Game).where(Game.id == game_id))
    game = result.scalars().first()
    if not game:
        raise GameError("Partida no encontrada", code=404)
    
    asesino = None
    asesino_nombre = None
    
    secretos_por_jugador = getattr(game, 'secretos_por_jugador', {}) or {}
    for player_id, secretos in secretos_por_jugador.items():
        if secretos and "You're the Murderer!!" in secretos:
            asesino = await session.get(Player, player_id)
            asesino_nombre = asesino.name if asesino else None

    if len(game.deck) == 0:
        # Caso gana el asesino
            await delete_players_and_game(game, session)

            #msj WS

            return {
                "success": True,
                "winner": asesino_nombre,
                "reason": "The Murderer Escapes!",
                "message": f"Partida finalizada. Ganador: {asesino_nombre if asesino_nombre else 'Desconocido'}"
            }

    else:
        result_players = await session.execute(select(Player).where(Player.game_id == game.id))
        players = result_players.scalars().all()
        
        if (asesino != None):
            # Solo aplicar esta condición si hay más de 2 jugadores en la partida
            non_murderer_players = [p for p in players if p.id != asesino.id]
            all_in_disgrace = all(p.is_in_social_disgrace for p in non_murderer_players)
            
            if len(players) > 2 and all_in_disgrace:
                await delete_players_and_game(game, session)
                #msj WS
                return {
                    "success": True,
                    "winner": asesino_nombre,
                    "reason": "Todos en desgracia social menos el asesino",
                    "message": f"Partida finalizada. El asesino {asesino_nombre if asesino_nombre else 'Desconocido'} escapa"
                }
            
            # Verificar si el asesino fue revelado
            asesino_revelado = False
            if asesino:
                player_key = str(asesino.id)
                # Asegurarse de que revealed_secret_indexes existe y es un dict
                revealed_indexes_dict = getattr(asesino, 'revealed_secret_indexes', None) or {}
                revealed_indexes = revealed_indexes_dict.get(player_key, [])
                
                # El asesino está revelado si su secreto (índice 0) fue revelado
                if 0 in revealed_indexes:
                    asesino_revelado = True
            
            if asesino_revelado:
                # Encontrar al cómplice
                complice = None
                complice_nombre = None
                for player_id, secretos in secretos_por_jugador.items():
                    if secretos and any(s in ["You're the Accomplice!", "You're the Accomplice!!"] for s in secretos):
                        complice = await session.get(Player, player_id)
                        complice_nombre = complice.name if complice else None
                        break
                
                # Los ganadores son todos EXCEPTO el asesino y el cómplice
                ganadores = []
                for p in players:
                    if asesino and p.id == asesino.id:
                        continue  # Saltar al asesino
                    if complice and p.id == complice.id:
                        continue  # Saltar al cómplice
                    ganadores.append(p.name)
                
                ganadores_str = ", ".join(ganadores) if ganadores else "Nadie"
                
                # Eliminar jugadores, manos y la partida
                await delete_players_and_game(game, session)

                #msj WS

                return {
                    "success": True,
                    "winner": ganadores_str,
                    "reason": "El asesino fue revelado!",
                    "message": f"Partida finalizada. Ganadores: {ganadores_str}"
                }
        
        # Si llegamos aquí, no hay condiciones de victoria cumplidas
        return {
            "success": False,
            "winner": None,
            "reason": "El juego continúa",
            "message": "No se han cumplido las condiciones de victoria"
        }

    
async def get_deck_top_cards_logic(
    request: GetDeckTopRequest,
    session: AsyncSession
) -> GetDeckTopResponse:
    """
    Devuelve las 3 cartas actualmente en el draft (públicas).
    Si el draft_deck aún no existe o tiene menos de 3 cartas y hay cartas en el deck,
    se repone automáticamente desde el deck.
    """
    result = await session.execute(select(Game).where(Game.id == request.game_id))
    game: Game | None = result.scalars().first()
    if not game:
        raise GameError("Partida no encontrada", code=404)

    # Inicializar draft si no existe
    if not hasattr(game, "draft_deck") or game.draft_deck is None:
        game.draft_deck = []
        safe_flag_modified(game, "draft_deck")

    # Reponer draft hasta 3 cartas si hay cartas en el deck
    changed = False
    while len(game.draft_deck) < 3 and game.deck:
        game.draft_deck.append(game.deck.pop(0))
        changed = True
    if len(game.draft_deck) == 0 and (not game.deck or len(game.deck) == 0):
        raise GameError("El mazo principal está vacío y no hay cartas en el draft", code=400)    
    if changed:
        safe_flag_modified(game, "draft_deck")
        safe_flag_modified(game, "deck")
        await session.commit()
        await session.refresh(game)

    return GetDeckTopResponse(top_cards=list(game.draft_deck))


# Nueva función: tomar una carta del draft y reponer automáticamente

async def take_card_from_draft_logic(
    request: TakeDraftCardRequest,
    session: AsyncSession
) -> TakeDraftCardResponse:
    """
    Permite a un jugador tomar una carta del draft.
    La carta se elimina del draft y se repone automáticamente con la siguiente del deck (si hay).
    Devuelve la carta tomada y el nuevo estado del draft.
    """
    result = await session.execute(select(Game).where(Game.id == request.game_id))
    game: Game | None = result.scalars().first()
    if not game:
        raise GameError("Partida no encontrada", code=404)

    # Validar draft
    if not hasattr(game, "draft_deck") or not game.draft_deck:
        raise GameError("No hay cartas en el draft para tomar", code=400)
    if request.draft_index < 0 or request.draft_index >= len(game.draft_deck):
        raise GameError("Índice de carta de draft inválido", code=400)

    # Tomar la carta
    taken_card = game.draft_deck.pop(request.draft_index)

    # Reponer draft si hay cartas en el deck
    if game.deck:
        game.draft_deck.append(game.deck.pop(0))

    safe_flag_modified(game, "draft_deck")
    safe_flag_modified(game, "deck")
    await session.commit()
    await session.refresh(game)

    # Agregar la carta a la mano del jugador
    result_hand = await session.execute(select(Hand).where(Hand.player_id == request.player_id, Hand.game_id == request.game_id))
    hand = result_hand.scalars().first()
    if not hand:
        raise GameError("Mano no encontrada", code=404)
    # Validar que la mano no exceda 6 cartas
    if len(hand.cards) >= 6:
        raise GameError("No puedes tomar una carta del draft porque tu mano ya tiene 6 cartas", code=400)
    hand.cards.append(taken_card)
    safe_flag_modified(hand, "cards")
    await session.commit()
    await session.refresh(hand)

    # Cambiar la fase del turno a 'discard_and_end_turn' automáticamente
    game.turn_phase = "discard_and_end_turn"
    safe_flag_modified(game, "turn_phase")
    await session.commit()
    await session.refresh(game)

    # Broadcast del nuevo estado del draft a todos los jugadores
    await manager.broadcast(request.game_id, {
        "event": "draft_updated",
        "draft": list(game.draft_deck),
        "game_id": request.game_id
    })

    return TakeDraftCardResponse(
        taken_card=taken_card,
        draft=list(game.draft_deck),
        player_hand=list(hand.cards)
    )


async def play_set_logic(request: PlaySetRequest, session: AsyncSession) -> PlaySetResponse:
    try:
        # Orquestador async que hace carga, validación, mutación, commit/refresh y broadcast
        return await orchestrate_play_set(session, request)
    except GameError:
        raise
    except Exception as exc:
        raise GameError("Error al procesar jugada de set", code=500) from exc


async def get_played_sets_logic(game_id: str, session: AsyncSession) -> dict:
    result = await session.execute(select(Game).where(Game.id == game_id))
    game = result.scalars().first()
    
    if not game:
        raise GameError("Partida no encontrada", code=404)
    
    played_sets = []
    
    try: 
        played_sets = game.played_sets
        
        return {
            "game_id": game_id,
            "played_sets": played_sets
        }
        
    except Exception as e:
        await session.rollback()
        raise GameError("No se pudo recolectar el historial de sets jugados", code=500) from e
    

async def steal_set_logic(game_id: str, request: StealSetRequest, session: AsyncSession) -> StealSetResponse:
    """
    Permite a un jugador robar un set jugado por otro jugador, validando reglas y actualizando el estado de la partida.
    """
    try:
        return await orchestrate_steal_set(session, game_id, request)
    except GameError:
        raise
    except Exception as exc:
        raise GameError("Error al procesar robo de set", code=500) from exc

        
    
async def select_target_player_logic(request: SelectTargetRequest, session: AsyncSession) -> SelectTargetResponse:
    result = await session.execute(select(Game).where(Game.id == request.game_id))
    game = result.scalars().first()
    
    if not game:
        raise GameError("Partida no encontrada", code=404)
    if not game.started:
        raise GameError("La partida no ha comenzado", code=400)

    player = await session.get(Player, request.player_id)
    target = await session.get(Player, request.target_id)
    if not player or player.game_id != request.game_id:
        raise GameError("Jugador con ID {player_id} no encontrado", code=404)
    if not target or target.game_id != request.game_id:
        raise GameError("Jugador (target) con ID {player_id} no encontrado", code=404)
    if player.id == target.id:
        raise GameError("No puedes realizar una acción contra ti", code=400)
    
    try:
        current_turn_player_name = game.turn_order[game.current_turn_index]
        if player.name != current_turn_player_name:
            raise GameError("No tienes el turno", code=403)
        
        # Guardar el jugador objetivo temporalmente
        game.current_target_player_id = target.id
        await session.commit()
        
        # Broadcast para notificar al jugador objetivo
        await manager.broadcast(request.game_id, {
            "event": "detective_reveal_requested",
            "requester_id": player.id,
            "requester_name": player.name,
            "target_id": target.id,
            "target_name": target.name,
            "message": f"{player.name} te ha solicitado que reveles un secreto"
        })
        
        return SelectTargetResponse(succes=True, player_id=player.id, target_id=target.id)
    
    except GameError:
        await session.rollback()
        raise
    except Exception as exc:
        await session.rollback()
        raise GameError("Error al seleccionar un (jugador) objetivo", code=500) from exc


async def quit_game_lobby_logic(request: QuitGameLobbyRequest, session: AsyncSession) -> QuitGameLobbyResponse:
    #Permite a un jugador salir de la sala de juego antes de que inicie la partida
    stmt = (
        select(Game)
        .where(Game.id == request.game_id)
        .options(selectinload(Game.players))
    )
    result = await session.execute(stmt)
    game = result.scalars().first()
    player = await session.get(Player, request.player_id)

    if not game:
        raise GameError("Partida no encontrada", code=404)
    if game.started:
        raise GameError("La partida ya ha comenzado", code=400)
    if not player or player.game_id != request.game_id:
        raise GameError("Bad Request", code=404)
    if request.player_id == game.host_id:
        raise GameError("El host no puede salir de la sala antes de iniciar la partida", code=403)
    
    player_name = player.name
    player_id = request.player_id

    player.game_id = None

    await session.commit()
    await session.refresh(game)

    await manager.broadcast(request.game_id, {
        "event": "player_left",
        "player": player_name,
        "id": player_id,
        "players": [p.name for p in game.players]
    })
    return QuitGameLobbyResponse(success=True)

async def cancel_game_lobby_logic(request: CancelGameLobbyRequest, session: AsyncSession) -> CancelGameLobbyResponse:
    result = await session.execute(select(Game).options(selectinload(Game.players)).where(Game.id == request.game_id))
    game = result.scalars().first()
    host = await session.get(Player, request.host_id)

    if not game:
        raise GameError("Partida no encontrada", code=404)
    if game.started:
        raise GameError("La partida ya ha comenzado", code=400)
    if not host or host.id != game.host_id:
        raise GameError("Solo el host puede cancelar la partida", code=403)
    
    try:
        for player in game.players:
            player.game_id = None

        await session.delete(game)
        await session.commit()

        await manager.broadcast(request.game_id, {
            "event": "game_cancelled",
            "message": "El host ha cancelado la partida.",
            "game_id": request.game_id
        })

        return CancelGameLobbyResponse(success=True)

    except Exception as e:
        await session.rollback()
        raise GameError("Error al cancelar la partida", code=500) from e

async def manage_social_disgrace_logic(action: str, request: SocialDisgraceRequest, session: AsyncSession) -> SocialDisgraceResponse:
   result = await session.execute(select(Game).where(Game.id == request.game_id))
   game = result.scalars().first()
  
   if not game:
       raise GameError("Partida no encontrada", code=404)
  
   player = await session.get(Player, request.player_id)
  
   if not player or player.id != request.player_id:
       raise GameError("Jugador con ID {player_id} no encontrado", code=404)


   secretos_jugador = game.secretos_por_jugador.get(str(player.id), [])
   es_complice = any("Accomplice" in s for s in secretos_jugador)
  
   try:
       match action:
           #Entrar en desgracia social
           case "Enter":
               if(player.is_in_social_disgrace):
                   raise GameError("Jugador con ID {player_id} está en desgracia social", code=409)
               if len(secretos_jugador) > 0:
                   raise GameError("No puedes entrar en desgracia social", code=422)
               player.is_in_social_disgrace = True
               await session.commit()
               return SocialDisgraceResponse(player_id = player.id, social_disgrace=True)
           #Salir de desgracia social
           case "Exit":
               if(not player.is_in_social_disgrace):
                   raise GameError("Jugador con ID {player_id} no está en desgracia social", code=409)
               if len(secretos_jugador) == 0:
                   raise GameError("No puedes salir en desgracia social", code=422)
               if es_complice:
                   raise GameError("El cómplice está en desgracia social perpetua", code=422)
               player.is_in_social_disgrace = False
               await session.commit()
               return SocialDisgraceResponse(player_id = player.id, social_disgrace=False)
           #Jugar en desgracia social
           case "Play":
               if not player.is_in_social_disgrace:
                   raise GameError("Jugador no está en desgracia social", code=422)
               if request.card_played != "Not So Fast":
                   raise GameError("No puedes jugar esta carta en desgracia social", code=409)
               await session.commit()
               return SocialDisgraceResponse(player_id = player.id, social_disgrace=True)
           case _:
               raise GameError("Acción inválida (sólo Enter, Exit o Play)", code=400)
          
   except GameError:
       await session.rollback()
       raise 
   except Exception as exc:
       await session.rollback()
       raise GameError("Error al smanejar la desgracia social", code=500) from exc

