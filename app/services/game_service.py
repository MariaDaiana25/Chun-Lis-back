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
    CancelGameLobbyRequest, CancelGameLobbyResponse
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
        raise GameError("Partida no encontrada", code=404)
    if game.started:
        raise GameError("La partida ya ha comenzado", code=400)
    if len(game.players) >= game.max_players:
        raise GameError("La partida está llena", code=400)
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
            host_id=request.player_id,
            deck=generar_mazo_inicial(),  # Acá va la lista de cartas
        )

        session.add(new_game)
        await session.commit()

        # Unir al creador a la partida (actualizar su game_id)
        host_player.game_id = game_id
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

        # --- INICIALIZACIÓN DE DESCARTE Y DRAFT SEGÚN LAS REGLAS ---
        # mazo_final es el mazo principal listo para jugar
        # 1. Tomar la carta superior para el descarte
        discard_pile = []
        draft_deck = []
        if len(mazo_final) < 4:
            raise GameError("No hay suficientes cartas para iniciar el juego (mazo muy pequeño)", code=500)
        # Tomar la carta superior para el descarte
        discard_pile.append(mazo_final.pop(0))
        # Tomar las siguientes 3 cartas para el draft
        for _ in range(3):
            draft_deck.append(mazo_final.pop(0))

            if hasattr(game, "_sa_instance_state"):
                if hasattr(game, "_sa_instance_state"):
                    safe_flag_modified(game, "discard_pile")
                    safe_flag_modified(game, "played_sets")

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
    # Permitir terminar el turno si hay cartas en el descarte o si el jugador jugó cartas visibles en la mesa
    # (por ejemplo, "Another Victim" queda en `game.table_cards`).
    player_table_cards = []
    if hasattr(game, 'table_cards') and game.table_cards:
        # Filtrar las entradas de la mesa que fueron jugadas por este jugador
        player_table_cards = [tc for tc in game.table_cards if tc.get('player_id') == player.id]

    if (not hasattr(game, "discard_pile") or not game.discard_pile) and not player_table_cards:
        raise GameError("Debes descartar al menos una carta antes de pasar el turno.", code=400)

    try:
    # Antes de terminar el turno, movemos al descarte las cartas que el jugador dejó visibles
    # en la mesa (por ejemplo, la 'Another Victim' que se muestra en `game.table_cards`).
    # De esta forma la carta queda visible mientras el jugador sigue en su turno y, al finalizar,
    # pasa al `discard_pile` para mantener la coherencia del flujo de juego.
        
        if player_table_cards:
            if not hasattr(game, 'discard_pile') or game.discard_pile is None:
                game.discard_pile = []
            for tc in player_table_cards:
                # Si la entrada tiene sólo el nombre de la carta, la agregamos; si tiene estructura más rica,
                # intentamos extraer la propiedad 'card'.

                card_name = tc.get('card') if isinstance(tc, dict) else None
                if card_name:
                    game.discard_pile.append(card_name)
                # Remover la entrada de table_cards
                try:
                    game.table_cards.remove(tc)
                except ValueError:
                    # Si no está (race), ignorar
                    pass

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
            if all(is_in_social_disgrace := True in p.is_in_social_disgrace for p in players if p.id != asesino.id):
                await delete_players_and_game(game, session)
                #msj WS
                return {
                    "success": True,
                    "reason": "Todos en desgracia social menos el asesino",
                    "message": f"Partida finalizada. EL asesino {asesino_nombre if asesino_nombre else 'Desconocido'} escapa"
                }

            else:
                # Eliminar jugadores, manos y la partida
                await delete_players_and_game(game, session)

                #msj WS

                return {
                    "success": True,
                    "reason": "El asesino fue revelado!",
                    "message": f"Partida finalizada. El asesino {asesino_nombre if asesino_nombre else 'Desconocido'} fue revelado"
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

    return TakeDraftCardResponse(
        taken_card=taken_card,
        draft=list(game.draft_deck),
        player_hand=list(hand.cards)
    )


async def play_set_logic(request: PlaySetRequest, session: AsyncSession) -> PlaySetResponse:
    # ... (validaciones iniciales se mantienen igual)

    # Cargar partida y validaciones básicas
    result = await session.execute(select(Game).options(selectinload(Game.players)).where(Game.id == request.game_id))
    game = result.scalars().first()
    if not game:
        raise GameError("Partida no encontrada", code=404)
    if not game.started:
        raise GameError("La partida no ha comenzado", code=400)

    player = await session.get(Player, request.player_id)
    if not player or player.game_id != request.game_id:
        raise GameError("Jugador no está en la partida", code=404)

    # Validar que sea el turno del jugador
    if not game.turn_order or len(game.turn_order) == 0:
        raise GameError("Orden de turnos no establecido", code=400)
    current_player_name = game.turn_order[game.current_turn_index]
    if player.name != current_player_name:
        raise GameError("No es tu turno", code=403)

    # Obtener mano
    result_hand = await session.execute(select(Hand).where(Hand.player_id == request.player_id, Hand.game_id == request.game_id))
    hand = result_hand.scalars().first()
    if not hand:
        raise GameError("Mano no encontrada", code=404)

    if not request.card_ids or len(request.card_ids) == 0:
        raise GameError("Debes enviar al menos una carta para jugar", code=400)

    # Verificar propiedad de cartas
    for c in request.card_ids:
        if c not in hand.cards:
            raise GameError(f"No posees la carta: {c}", code=400)

    # Clasificar cartas
    try:
        non_jokers, jokers = classify_cards(request.card_ids, joker=JOKER)
    except ValueError as e:
        raise GameError(str(e), code=400)

    first_type = non_jokers[0]
    target_idx = request.target_set_index

    if target_idx is not None and (not hasattr(game, 'played_sets') or not game.played_sets):
        target_idx = None

    try:
        # ===== Crear nuevo set =====
        if target_idx is None:
            try:
                check_requirements(first_type, non_jokers, jokers)
            except ValueError as e:
                raise GameError(str(e), code=400)

            set_entry = create_set_entry(player.id, player.name, request.card_ids, first_type)

            for c in request.card_ids:
                hand.cards.remove(c)
                game.discard_pile.append(c)
            # flags por mutaciones
            safe_flag_modified(hand, "cards")
            safe_flag_modified(game, "discard_pile")

            if not hasattr(game, 'played_sets') or game.played_sets is None:
                game.played_sets = []
                safe_flag_modified(game, "played_sets")  # <-- inicialización

            game.played_sets.append(set_entry)
            safe_flag_modified(game, "played_sets")    

            # Commit para dejar asentado el set y los descartes
            try:
                await session.commit()
                await session.refresh(hand)
                await session.refresh(game)
            except Exception:
                await session.rollback()
                raise

            # Reponer mano hasta 6 cartas
            needed = 6 - len(hand.cards)
            if needed > 0:
                drawn = []
                remaining = getattr(game, 'deck', []) or []
                i = 0
                while i < needed and remaining:
                    drawn.append(remaining.pop(0))
                    i += 1
                hand.cards.extend(drawn)
                game.deck = remaining
                # flags por mutaciones
                safe_flag_modified(hand, "cards")  
                safe_flag_modified(game, "deck")   
                try:
                    await session.commit()
                    await session.refresh(hand)
                    await session.refresh(game)
                except Exception:
                    await session.rollback()
                    raise

            # Cambiar fase del turno para permitir terminar
            game.turn_phase = "discard_and_end_turn"
            await session.commit()

            await manager.broadcast(request.game_id, {
                "event": "set_played",
                "game_id": request.game_id,
                "player_id": player.id,
                "player_name": player.name,
                "cards": request.card_ids,
                "set_type": first_type,
                "action": "new_set"
            })

            return PlaySetResponse(success=True, message="Set jugado correctamente", player_hand=hand.cards, played_sets=game.played_sets)

        # ===== Añadir a set existente =====
        if not hasattr(game, 'played_sets') or not game.played_sets:
            raise GameError("No hay sets en la mesa para añadir", code=409, data={"played_sets": game.played_sets or []})
        if target_idx < 0 or target_idx >= len(game.played_sets):
            raise GameError("Índice de set objetivo inválido", code=409, data={"played_sets": game.played_sets})

        target_set = game.played_sets[target_idx]
        target_owner = target_set.get('player_id')
        target_type = target_set.get('type')

        if jokers:
            raise GameError("No se pueden añadir comodines a sets existentes", code=400)

        # --- Añadir a set propio ---
        if target_owner == player.id:
            valid_types = [target_type]
            if target_type == "Tommy Beresford":
                valid_types.append("Tuppence Beresford")
            if target_type == "Tuppence Beresford":
                valid_types.append("Tommy Beresford")
            if any(c not in valid_types for c in non_jokers):
                raise GameError("Solo puedes añadir detectives originales del mismo tipo (o Tommy/Tuppence entre sí) a tu set", code=400)

            for c in request.card_ids:
                hand.cards.remove(c)
                game.discard_pile.append(c)
                target_set['cards'].append(c)
            # flags por mutaciones
            safe_flag_modified(hand, "cards")          
            safe_flag_modified(game, "discard_pile")   
            safe_flag_modified(game, "played_sets")    

            target_set['created_at'] = datetime.utcnow().isoformat() + "Z"

            try:
                await session.commit()
                await session.refresh(hand)
                await session.refresh(game)
            except Exception:
                await session.rollback()
                raise

            needed = 6 - len(hand.cards)
            if needed > 0:
                drawn = []
                remaining = getattr(game, 'deck', []) or []
                i = 0
                while i < needed and remaining:
                    drawn.append(remaining.pop(0))
                    i += 1
                hand.cards.extend(drawn)
                game.deck = remaining
                # flags
                safe_flag_modified(hand, "cards")   
                safe_flag_modified(game, "deck")    
                try:
                    await session.commit()
                    await session.refresh(hand)
                    await session.refresh(game)
                except Exception:
                    await session.rollback()
                    raise

            game.turn_phase = "discard_and_end_turn"
            await session.commit()

            await manager.broadcast(request.game_id, {
                "event": "set_added_to",
                "game_id": request.game_id,
                "player_id": player.id,
                "player_name": player.name,
                "target_set_index": target_idx,
                "cards": request.card_ids,
                "action": "add_to_own_set"
            })

            return PlaySetResponse(success=True, message="Cartas añadidas a tu set", player_hand=hand.cards, played_sets=game.played_sets)

        # --- Añadir a set de otro jugador (solo Ariadne Oliver) ---
        ARIADNE = "Ariadne Oliver"
        if target_owner != player.id:
            if len(request.card_ids) != 1 or non_jokers[0] != ARIADNE:
                raise GameError("Solo puedes añadir una carta 'Ariadne Oliver' a un set de otro jugador", code=400)
            if jokers:
                raise GameError("No se pueden añadir comodines a sets existentes", code=400)
            detective_types = [
                "Hercule Poirot", "Miss Marple", "Mr Satterthwaite", "Parker Pyne",
                "Lady Eileen 'Bundle' Brent", "Tommy Beresford", "Tuppence Beresford"
            ]
            if target_type not in detective_types:
                raise GameError("Solo puedes añadir Ariadne Oliver a sets de detectives", code=400)

            hand.cards.remove(ARIADNE)
            game.discard_pile.append(ARIADNE)
            target_set['cards'].append(ARIADNE)
            target_set['created_at'] = datetime.utcnow().isoformat() + "Z"

            # flags de mutaciones
            safe_flag_modified(hand, "cards")          
            safe_flag_modified(game, "discard_pile")  
            safe_flag_modified(game, "played_sets")    

            try:
                await session.commit()
                await session.refresh(hand)
                await session.refresh(game)
            except Exception:
                await session.rollback()
                raise

            needed = 6 - len(hand.cards)
            if needed > 0:
                drawn = []
                remaining = getattr(game, 'deck', []) or []
                i = 0
                while i < needed and remaining:
                    drawn.append(remaining.pop(0))
                    i += 1
                hand.cards.extend(drawn)
                game.deck = remaining
                # flags
                safe_flag_modified(hand, "cards")   
                safe_flag_modified(game, "deck")    
                try:
                    await session.commit()
                    await session.refresh(hand)
                    await session.refresh(game)
                except Exception:
                    await session.rollback()
                    raise

            # Si tu lógica mantiene 'Another Victim' en mesa:
            if 'Another Victim' in hand.cards:
                hand.cards.remove('Another Victim')
                safe_flag_modified(hand, "cards")   

            while len(hand.cards) < 6 and hasattr(game, 'deck') and game.deck:
                nueva_carta = game.deck.pop(0)
                hand.cards.append(nueva_carta)
                safe_flag_modified(game, "deck")    
                safe_flag_modified(hand, "cards")   

            if not hasattr(game, 'table_cards') or game.table_cards is None:
                game.table_cards = []
                safe_flag_modified(game, "table_cards")  # <-- inicialización
            table_entry = {
                "card": "Another Victim",
                "player_id": player.id,
                "player_name": player.name,
                "played_at": datetime.utcnow().isoformat() + "Z"
            }
            game.table_cards.append(table_entry)
            safe_flag_modified(game, "table_cards")  

            game.turn_phase = "discard_and_end_turn"
            await session.commit()

            await manager.broadcast(request.game_id, {
                "event": "set_added_by_ariadne",
                "game_id": request.game_id,
                "player_id": player.id,
                "player_name": player.name,
                "target_set_index": target_idx,
                "cards": [ARIADNE],
                "action": "add_ariadne_to_other"
            })

            return PlaySetResponse(success=True, message="Ariadne añadida al set", player_hand=hand.cards, played_sets=game.played_sets)

        raise GameError("Operación de añadir a set no permitida", code=400)

    except GameError:
        await session.rollback()
        raise
    except Exception as exc:
        await session.rollback()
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
    # 1) Cargar partida y validaciones básicas
    result = await session.execute(select(Game).options(selectinload(Game.players)).where(Game.id == game_id))
    game = result.scalars().first()
    if not game:
        raise GameError("Partida no encontrada", code=404)
    if not game.started:
        raise GameError("La partida no ha comenzado", code=400)

    # 2) Validar jugador que roba
    player = await session.get(Player, request.player_id)
    if not player or player.game_id != game_id:
        raise GameError("Jugador no está en la partida", code=404)

    # 2.2) Validar fase/turno
    if hasattr(game, 'turn_order') and hasattr(game, 'current_turn_index'):
        current_player_name = game.turn_order[game.current_turn_index]
        if player.name != current_player_name:
            raise GameError(f"No es tu turno para jugar 'Another Victim' (turno actual: {current_player_name})", code=403)
        current_phase = getattr(game, 'turn_phase', None)
        if current_phase != "main_action":
            raise GameError(f"La carta 'Another Victim' debe jugarse durante tu acción principal (fase actual: {current_phase})", code=400)

    # 2.1) Validar carta en la mano
    result_hand = await session.execute(select(Hand).where(Hand.player_id == player.id, Hand.game_id == game_id))
    hand = result_hand.scalars().first()
    if not hand or 'Another Victim' not in hand.cards:
        raise GameError("Debes jugar la carta 'Another Victim' para robar un set", code=400)

    # 3) Validar jugador objetivo
    target_player = await session.get(Player, request.target_player_id)
    if not target_player or target_player.game_id != game_id:
        raise GameError("Jugador objetivo no está en la partida", code=404)
    if player.id == target_player.id:
        raise GameError("No puedes robarte a ti mismo", code=400)

    # 4) Validar sets
    if not hasattr(game, 'played_sets') or not game.played_sets:
        raise GameError("No hay sets jugados en la partida", code=409)
    if request.set_index < 0 or request.set_index >= len(game.played_sets):
        raise GameError("Índice de set inválido", code=409, data={"played_sets": game.played_sets})

    target_set = game.played_sets[request.set_index]
    if target_set.get('player_id') != target_player.id:
        raise GameError("El set no pertenece al jugador objetivo", code=400)

    # 5) Transferir propiedad (mutación dentro de played_sets)
    original_owner = target_player.name if getattr(target_player, 'name', None) else target_set.get('player_name')
    target_set['player_id'] = player.id
    target_set['player_name'] = player.name
    target_set['stolen_from'] = target_player.id
    target_set['stolen_from_name'] = original_owner
    target_set['stolen_at'] = datetime.utcnow().isoformat() + "Z"
    target_set['stolen'] = True
    target_set['usable_from_turn'] = game.current_turn_index if hasattr(game, 'current_turn_index') else None
    safe_flag_modified(game, "played_sets")  # <- importante (se modificó un dict dentro de la lista)

    # 6) Sacar 'Another Victim' de la mano (mutación de JSON en Hand)
    hand.cards.remove('Another Victim')
    safe_flag_modified(hand, "cards")  # <- importante

    # 7) Completar la mano hasta 6 (mutaciones en deck y cards)
    while len(hand.cards) < 6 and hasattr(game, 'deck') and game.deck:
        nueva_carta = game.deck.pop(0)
        hand.cards.append(nueva_carta)
        safe_flag_modified(game, "deck")   # <- importante (pop)
        safe_flag_modified(hand, "cards")  # <- importante (append)

    # 8) Registrar carta visible en la mesa (table_cards)
    if not hasattr(game, 'table_cards') or game.table_cards is None:
        game.table_cards = []
        safe_flag_modified(game, "table_cards")  # inicialización

    table_entry = {
        "card": "Another Victim",
        "player_id": player.id,
        "player_name": player.name,
        "played_at": datetime.utcnow().isoformat() + "Z"
    }
    game.table_cards.append(table_entry)
    safe_flag_modified(game, "table_cards")  # <- importante

    # 9) Cambiar fase (escalar; no requiere flag_modified)
    game.turn_phase = "discard_and_end_turn"

    # 10) Persistir y refrescar
    await session.commit()
    await session.refresh(game)
    await session.refresh(hand)

    # 11) Broadcast + respuesta
    player_hand = [str(card) for card in hand.cards] if hand else []
    await manager.broadcast(game_id, {
        "event": "set_stolen",
        "game_id": game_id,
        "player_id": player.id,
        "player_name": player.name,
        "target_player_id": target_player.id,
        "target_player_name": original_owner,
        "set_index": request.set_index,
        "table_cards": game.table_cards,
        "action": "set_stolen"
    })

    return StealSetResponse(
        success=True,
        message=f"Set robado exitosamente de {original_owner}. El set ahora te pertenece.",
        played_sets=game.played_sets,
        player_hand=player_hand
    )
    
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
        
        #atributo temporal para recordar la selección
        game.current_target_player_id = target.id
        await session.commit()
        return SelectTargetResponse(succes=True, player_id=player.id, target_id=target.id)
    
    except GameError:
        await session.rollback()
        raise
    except Exception as exc:
        await session.rollback()
        raise GameError("Error al seleccionar un (jugador) objetivo", code=500) from exc


async def quit_game_lobby_logic(request: QuitGameLobbyRequest, session: AsyncSession) -> QuitGameLobbyResponse:
    #Permite a un jugador salir de la sala de juego antes de que inicie la partida
    result = await session.execute(select(Game).where(Game.id == request.game_id))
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