# pylint: disable=missing-function-docstring

from __future__ import annotations

from app.services.exceptions import GameError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.schemas.schemas import (
    JoinGameRequest,
    GameStateResponse,
    StartGameRequest,
    StartGameResponse,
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
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.attributes import flag_modified
from app.services.helpers.play.play_orchestrator import orchestrate_play_set
from app.services.helpers.steal import orchestrate_steal_set
import uuid
from datetime import datetime
from collections import Counter
from app.schemas.deck_schema import DeckResponse
from app.utils.deck_utils import generar_mazo_inicial, generar_mazo_secretos_por_jugadores
import random


# ------------------------ Utilidades ------------------------

def safe_flag_modified(obj, attr: str):
    """Marca atributo mutado sin explotar si el mapeo no lo requiere."""
    try:
        flag_modified(obj, attr)
    except Exception:
        pass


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


async def _compute_automatic_victory(game: Game, session: AsyncSession) -> dict | None:
    """
    Devuelve un dict con {success, winner, reason, message} si hay victoria,
    o None si la partida continúa.
    Reglas:
      1) Si el secreto del Asesino fue revelado -> ganan todos excepto Asesino y Cómplice.
      2) Si el mazo queda vacío (independiente del draft) -> gana el Asesino ("The Murderer Escapes!").
      3) Si todos menos el Asesino están en desgracia social -> gana el Asesino.
    """
    # Cargar jugadores
    result_players = await session.execute(select(Player).where(Player.game_id == game.id))
    players = result_players.scalars().all()
    if not players:
        return None

    secretos_por_jugador = getattr(game, 'secretos_por_jugador', {}) or {}

    # Identificar Asesino y Cómplice (si existen)
    asesino = None
    complice = None

    for player_id_str, secretos in secretos_por_jugador.items():
        if not secretos:
            continue
        if "You're the Murderer!!" in secretos:
            asesino = await session.get(Player, int(player_id_str))
        if any(s in ["You're the Accomplice!", "You're the Accomplice!!"] for s in secretos):
            complice = await session.get(Player, int(player_id_str))

    asesino_nombre = asesino.name if asesino else None

    # Regla 1: Secreto del asesino revelado
    if asesino:
        asesino_key = str(asesino.id)
        revealed_indexes = (asesino.revealed_secret_indexes or {}).get(asesino_key, [])
        player_secrets = secretos_por_jugador.get(asesino_key, [])
        murderer_index = None
        for idx, s in enumerate(player_secrets):
            if s == "You're the Murderer!!":
                murderer_index = idx
                break
        if murderer_index is not None and murderer_index in revealed_indexes:
            ganadores = []
            for p in players:
                if asesino and p.id == asesino.id:
                    continue
                if complice and p.id == complice.id:
                    continue
                ganadores.append(p.name)
            ganadores_str = ", ".join(ganadores) if ganadores else "Nadie"
            return {
                "success": True,
                "winner": ganadores_str,
                "reason": "El Asesino fue revelado",
                "message": f"Partida finalizada. Ganan: {ganadores_str}"
            }

    # Regla 2: Se acabó el mazo (independiente del draft)
    deck_empty = not bool(getattr(game, 'deck', None))
    if deck_empty:
        return {
            "success": True,
            "winner": asesino_nombre if asesino_nombre else "Asesino",
            "reason": "The Murderer Escapes!",
            "message": f"Partida finalizada. Gana: {asesino_nombre if asesino_nombre else 'Asesino'}"
        }

    # Regla 3: Todos en desgracia social excepto Asesino
    if asesino:
        otros = [p for p in players if p.id != asesino.id]
        if otros and all(p.is_in_social_disgrace for p in otros):
            return {
                "success": True,
                "winner": asesino_nombre if asesino_nombre else "Asesino",
                "reason": "Todos en desgracia social menos el Asesino",
                "message": f"Partida finalizada. El asesino {asesino_nombre if asesino_nombre else 'Desconocido'} escapa."
            }

    return None


async def maybe_finish_game_and_broadcast(game: Game, session: AsyncSession) -> dict | None:
    """
    Chequea victoria automática; si ocurre:
      - Broadcast de GAME_FINISHED
      - Borra jugadores, manos y la partida
      - Retorna payload de victoria
    Caso contrario, retorna None.
    """
    result = await _compute_automatic_victory(game, session)
    if not result:
        return None

    # Notificar antes de borrar (para que clientes puedan reaccionar)
    try:
        await manager.broadcast(game.id, {
            "event": "GAME_FINISHED",
            "game_id": game.id,
            "winner": result.get("winner"),
            "reason": result.get("reason"),
            "message": result.get("message"),
        })
    except Exception:
        # No abortar por fallos de WS
        pass

    # Eliminar estado de la partida
    await delete_players_and_game(game, session)
    return result


# ------------------------ Lógica de negocio ------------------------

async def join_game_logic(request: JoinGameRequest, session: AsyncSession) -> GameStateResponse:
    """
    CAMBIO IMPORTANTE: Ahora join_game usa jugadores YA REGISTRADOS en lugar de crear nuevos
    """
    # Buscar la partida
    result = await session.execute(
        select(Game).options(selectinload(Game.players)).where(Game.id == request.game_id)
    )
    game = result.scalars().first()

    if not game:
        raise GameError("Partida no encontrada", code=404)
    if game.started:
        raise GameError("La partida ya ha comenzado", code=400)
    if len(game.players) >= game.max_players:
        raise GameError("La partida está llena", code=400)

    # Verificar contraseña si aplica
    if game.password is not None:
        if request.password is None:
            raise GameError("Esta partida requiere contraseña", code=403)
        if request.password != game.password:
            raise GameError("Contraseña incorrecta", code=403)

    # Buscar jugador existente
    player = await session.get(Player, request.player_id)
    if not player:
        raise GameError(f"Jugador con ID {request.player_id} no encontrado", code=404)
    if player.game_id is not None:
        raise GameError(f"El jugador {player.name} ya está en una partida", code=400)
    if any(p.id == request.player_id for p in game.players):
        raise GameError("El jugador ya está en la partida", code=400)

    # Reutilizar jugador
    player.game_id = request.game_id
    # Limpiar estados
    player.revealed_secret_indexes = {}
    player.revealed_secrets = {}
    player.is_in_social_disgrace = False
    player.forever_disgraced = False

    await session.commit()
    await session.refresh(game)

    # WS
    await manager.broadcast(request.game_id, {
        "event": "player_joined",
        "player": player.name,
        "players": [p.name for p in game.players]
    })

    return GameStateResponse(
        id=game.id,
        started=game.started,
        max_players=game.max_players,
        players=[p.name for p in game.players]
    )


async def create_game_logic(request: GameCreateRequest, session: AsyncSession) -> GameCreateResponse:
    """
    Crear partida:
    - Crea la partida 
    - Une al creador como host
    - Crea su mano
    - Devuelve solo el ID
    """
    if request.max_players < 2:
        raise GameError("Cantidad de jugadores insuficiente", code=400)
    if request.max_players > 6:
        raise GameError("Cantidad de jugadores excesiva", code=400)

    try:
        host_player = await session.get(Player, request.player_id)
        if not host_player:
            raise GameError(f"Jugador con ID {request.player_id} no encontrado", code=404)
        if host_player.game_id is not None:
            raise GameError(f"El jugador {host_player.name} ya está en la partida {host_player.game_id}", code=400)

        game_id = str(uuid.uuid4())

        new_game = Game(
            id=game_id,
            started=False,
            max_players=request.max_players,
            private=request.private,
            password=request.password,
            host_id=request.player_id,
            deck=generar_mazo_inicial(),
        )
        session.add(new_game)
        await session.commit()

        # unir host
        host_player.game_id = game_id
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

        # ordenar: no llenas primero (más jugadores primero)
        games_list.sort(key=lambda g: (len(g.players) >= g.max_players, -len(g.players)))

        for game in games:
            try:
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
            except Exception:
                pass

        return games_list
    except Exception as e:
        await session.rollback()
        raise GameError("Error al listar partidas", code=500) from e


async def start_game_logic(game_id: str, request: StartGameRequest, session: AsyncSession) -> StartGameResponse:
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

    AC_birthdate = datetime.strptime("08/15/1890", "%m/%d/%Y").date()  # Agatha Christie
    first_player = min(game.players, key=lambda p: abs((p.birthdate - AC_birthdate).days))
    turn_order = [first_player.name] + [p.name for p in game.players if p != first_player]

    try:
        game.started = True
        game.turn_order = turn_order
        game.current_turn_index = 0
        game.turn_phase = "main_action"

        CARTAS_SECRETOS = 3
        CARTAS_ALEATORIAS = 5
        jugadores = game.players

        mazo_principal = generar_mazo_inicial()
        mazo_secretos = generar_mazo_secretos_por_jugadores(len(jugadores))

        # repartir secretos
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

        # evitar Asesino + Cómplice en el mismo jugador
        MURDERER_STR = "You're the Murderer!!"
        ACCOMPLICE_VARIANTS = ("You're the Accomplice!", "You're the Accomplice!!")
        for pid, secrets in secretos_por_jugador.items():
            if MURDERER_STR in secrets:
                for accomp in ACCOMPLICE_VARIANTS:
                    if accomp in secrets:
                        moved = False
                        for other_pid, other_secrets in secretos_por_jugador.items():
                            if other_pid == pid:
                                continue
                            has_special = any(s == MURDERER_STR or s in ACCOMPLICE_VARIANTS for s in other_secrets)
                            if not has_special:
                                try:
                                    idx_accomp = secrets.index(accomp)
                                    idx_other = other_secrets.index('Secret')
                                except ValueError:
                                    continue
                                other_secrets[idx_other], secrets[idx_accomp] = secrets[idx_accomp], other_secrets[idx_other]
                                moved = True
                                break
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
                        break

        # asegurar que haya Asesino
        asesino_entregado = any(MURDERER_STR in s for s in secretos_por_jugador.values())
        if not asesino_entregado:
            objetivo = min(secretos_por_jugador, key=lambda k: sum(1 for s in secretos_por_jugador[k] if s != "Secret"))
            for idx, carta in enumerate(secretos_por_jugador[objetivo]):
                if carta == "Secret":
                    secretos_por_jugador[objetivo][idx] = MURDERER_STR
                    break

        # repartir manos: 1 "Not so fast" + 5 aleatorias
        mazo_principal_copia = [c for c in mazo_principal if c != "Murderer Escapes!"]
        random.shuffle(mazo_principal_copia)

        not_so_fast_cartas = []
        for _ in range(len(jugadores)):
            try:
                idx = mazo_principal_copia.index("Not so fast")
            except ValueError:
                raise GameError("No hay suficientes cartas 'Not so fast' para todos los jugadores", code=500)
            not_so_fast_cartas.append(mazo_principal_copia.pop(idx))

        manos_por_jugador = {}
        for idx, player in enumerate(jugadores):
            cartas_aleatorias = []
            i = 0
            while i < CARTAS_ALEATORIAS and mazo_principal_copia:
                cartas_aleatorias.append(mazo_principal_copia.pop(0))
                i += 1
            cartas_a_repartir = [not_so_fast_cartas[idx]] + cartas_aleatorias
            manos_por_jugador[player.id] = cartas_a_repartir

        # armar draft y descarte
        temp_mazo = mazo_principal.copy()
        cartas_repartidas_manos = [c for mano in manos_por_jugador.values() for c in mano]

        if len(temp_mazo) < 4:
            raise GameError("No hay suficientes cartas para iniciar el juego", code=500)

        discard_card = temp_mazo.pop(0)
        draft_deck = [temp_mazo.pop(0) for _ in range(3)]
        cartas_repartidas_total = cartas_repartidas_manos + [discard_card] + draft_deck

        counter_mazo = Counter(mazo_principal)
        counter_repartidas = Counter(cartas_repartidas_total)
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

        discard_pile = [discard_card]

        # repartir manos en DB
        for player in jugadores:
            result_hand = await session.execute(
                select(Hand).where(Hand.player_id == player.id, Hand.game_id == game_id)
            )
            hand = result_hand.scalars().first()
            cartas = manos_por_jugador.get(player.id, [])
            if hand:
                hand.cards = cartas
                safe_flag_modified(hand, "cards")
            else:
                session.add(Hand(player_id=player.id, game_id=game_id, cards=cartas))

        game.deck = mazo_final
        game.draft_deck = draft_deck
        game.discard_pile = discard_pile
        game.secretos_por_jugador = secretos_por_jugador
        safe_flag_modified(game, "deck")
        safe_flag_modified(game, "draft_deck")
        safe_flag_modified(game, "discard_pile")
        safe_flag_modified(game, "secretos_por_jugador")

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


async def end_turn_logic(request: EndTurnRequest, session: AsyncSession) -> EndTurnResponse:
    """
    Terminar turno. Ahora incluye chequeo de victoria automática.
    """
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
        raise GameError("No puedes terminar el turno sin pasar la acción y descartar.", code=400)

    result_hand = await session.execute(
        select(Hand).where(Hand.player_id == request.player_id, Hand.game_id == request.game_id)
    )
    hand = result_hand.scalars().first()
    if not hand:
        raise GameError("Mano no encontrada", code=404)

    if len(hand.cards) < 6:
        deck_has_cards = bool(getattr(game, 'deck', None))
        draft_has_cards = bool(getattr(game, 'draft_deck', None))
        if deck_has_cards or draft_has_cards:
            raise GameError(
                f"Debes tener 6 cartas en mano antes de terminar tu turno. Actualmente tienes {len(hand.cards)}. "
                "Levanta del mazo o toma del draft.",
                code=400
            )

    player_table_cards = []
    if hasattr(game, 'table_cards') and game.table_cards:
        player_table_cards = [tc for tc in game.table_cards if tc.get('player_id') == player.id]

    if (not getattr(game, "discard_pile", None)) and not player_table_cards:
        raise GameError("Debes descartar al menos una carta antes de pasar el turno.", code=400)

    try:
        # siguiente jugador
        game.current_turn_index = (game.current_turn_index + 1) % len(game.turn_order)
        next_player_name = game.turn_order[game.current_turn_index]
        game.turn_phase = "main_action"
        await session.commit()

        # victoria automática
        victory = await maybe_finish_game_and_broadcast(game, session)
        if victory:
            # La partida ya fue eliminada; devolvemos un payload mínimo consistente.
            return EndTurnResponse(
                success=True,
                game_state=GameStateResponse(id=request.game_id, started=False, max_players=0, players=[]),
                next_player_id=0,
                next_player_name="",
                current_turn_index=0,
                total_players=0
            )

        # Notificación de turno normal
        await manager.broadcast(request.game_id, {
            "event": "turn_ended",
            "game_id": request.game_id,
            "previous_player": player.name,
            "current_player": next_player_name,
            "current_turn_index": game.current_turn_index,
            "turn_order": game.turn_order
        })

        game_state = GameStateResponse(
            id=game.id,
            started=game.started,
            max_players=game.max_players,
            players=[p.name for p in game.players]
        )

        return EndTurnResponse(
            success=True,
            game_state=game_state,
            next_player_id=next((p.id for p in game.players if p.name == next_player_name), 0),
            next_player_name=next_player_name,
            current_turn_index=game.current_turn_index,
            total_players=len(game.players)
        )
    except Exception as e:
        await session.rollback()
        raise GameError("Error al terminar el turno", code=500) from e


async def pass_action_logic(request: PassActionRequest, session: AsyncSession) -> PassActionResponse:
    """Permite al jugador pasar la acción principal y deja la fase para descartar/fin de turno."""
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
        game.turn_phase = "discard_and_end_turn"
        safe_flag_modified(game, "turn_phase")
        await session.commit()

        # Victoria automática
        victory = await maybe_finish_game_and_broadcast(game, session)
        if victory:
            return PassActionResponse(
                success=True,
                phase="finished",
                message=victory["message"]
            )

        await manager.broadcast(request.game_id, {
            "event": "action_passed",
            "game_id": request.game_id,
            "player": player.name,
            "message": f"{player.name} ha pasado su acción principal."
        })

        return PassActionResponse(
            success=True,
            phase="discard_and_end_turn",
            message="Decidiste no ejecutar acción. Debes descartar al menos una carta para terminar tu turno."
        )

    except Exception as e:
        await session.rollback()
        raise GameError("Error al pasar la acción", code=500) from e


async def cantidad_mazo_regular_y_descarte(game_id: str, session: AsyncSession) -> DeckResponse:
    result = await session.execute(select(Game).where(Game.id == game_id))
    game = result.scalars().first()
    if not game:
        raise GameError("Partida no encontrada", code=404)
    regular_count = len(game.deck) if getattr(game, 'deck', None) else 0
    discard_count = len(game.discard_pile) if getattr(game, 'discard_pile', None) else 0
    return DeckResponse(regular_deck_count=regular_count, discard_pile_count=discard_count)


async def get_turn_info_logic(game_id: str, session: AsyncSession) -> TurnInfoResponse:
    result = await session.execute(select(Game).options(selectinload(Game.players)).where(Game.id == game_id))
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


async def finish_game_logic(game_id: str, session: AsyncSession):
    """
    Endpoint explícito por si querés forzar el chequeo desde el front.
    Si hay victoria, hace broadcast y destruye la partida. Si no, responde que continúa.
    """
    result = await session.execute(select(Game).where(Game.id == game_id))
    game = result.scalars().first()
    if not game:
        raise GameError("Partida no encontrada", code=404)

    victory = await maybe_finish_game_and_broadcast(game, session)
    if victory:
        return victory

    return {"success": False, "message": "La partida continúa"}


async def get_deck_top_cards_logic(
    request: GetDeckTopRequest,
    session: AsyncSession
) -> GetDeckTopResponse:
    result = await session.execute(select(Game).where(Game.id == request.game_id))
    game: Game | None = result.scalars().first()
    if not game:
        raise GameError("Partida no encontrada", code=404)

    if getattr(game, "draft_deck", None) is None:
        game.draft_deck = []
        safe_flag_modified(game, "draft_deck")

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


async def take_card_from_draft_logic(
    request: TakeDraftCardRequest,
    session: AsyncSession
) -> TakeDraftCardResponse:
    result = await session.execute(select(Game).where(Game.id == request.game_id))
    game: Game | None = result.scalars().first()
    if not game:
        raise GameError("Partida no encontrada", code=404)

    if not getattr(game, "draft_deck", None):
        raise GameError("No hay cartas en el draft para tomar", code=400)
    if request.draft_index < 0 or request.draft_index >= len(game.draft_deck):
        raise GameError("Índice de carta de draft inválido", code=400)

    taken_card = game.draft_deck.pop(request.draft_index)

    if game.deck:
        game.draft_deck.append(game.deck.pop(0))

    safe_flag_modified(game, "draft_deck")
    safe_flag_modified(game, "deck")
    await session.commit()
    await session.refresh(game)

    result_hand = await session.execute(select(Hand).where(Hand.player_id == request.player_id, Hand.game_id == request.game_id))
    hand = result_hand.scalars().first()
    if not hand:
        raise GameError("Mano no encontrada", code=404)
    if len(hand.cards) >= 6:
        raise GameError("No puedes tomar una carta del draft porque tu mano ya tiene 6 cartas", code=400)
    hand.cards.append(taken_card)
    safe_flag_modified(hand, "cards")
    await session.commit()
    await session.refresh(hand)

    game.turn_phase = "discard_and_end_turn"
    safe_flag_modified(game, "turn_phase")
    await session.commit()
    await session.refresh(game)

    # Victoria automática
    victory = await maybe_finish_game_and_broadcast(game, session)
    if victory:
        # Ya se cerró la partida; devolver algo válido
        return TakeDraftCardResponse(
            taken_card=taken_card,
            draft=[],
            player_hand=list(hand.cards)
        )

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
        resp = await orchestrate_play_set(session, request)
        # Chequear victoria automática después de una jugada
        result = await session.execute(select(Game).where(Game.id == request.game_id))
        game = result.scalars().first()
        if game:
            await maybe_finish_game_and_broadcast(game, session)
        return resp
    except GameError:
        raise
    except Exception as exc:
        raise GameError("Error al procesar jugada de set", code=500) from exc


async def get_played_sets_logic(game_id: str, session: AsyncSession) -> dict:
    result = await session.execute(select(Game).where(Game.id == game_id))
    game = result.scalars().first()

    if not game:
        raise GameError("Partida no encontrada", code=404)

    try:
        played_sets = game.played_sets or []
        return {"game_id": game_id, "played_sets": played_sets}
    except Exception as e:
        await session.rollback()
        raise GameError("No se pudo recolectar el historial de sets jugados", code=500) from e


async def steal_set_logic(game_id: str, request: StealSetRequest, session: AsyncSession) -> StealSetResponse:
    try:
        resp = await orchestrate_steal_set(session, game_id, request)
        # Chequear victoria automática luego de un robo de set
        result = await session.execute(select(Game).where(Game.id == game_id))
        game = result.scalars().first()
        if game:
            await maybe_finish_game_and_broadcast(game, session)
        return resp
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

        game.current_target_player_id = target.id
        safe_flag_modified(game, "current_target_player_id")
        await session.commit()
        return SelectTargetResponse(succes=True, player_id=player.id, target_id=target.id)

    except GameError:
        await session.rollback()
        raise
    except Exception as exc:
        await session.rollback()
        raise GameError("Error al seleccionar un (jugador) objetivo", code=500) from exc


async def quit_game_lobby_logic(request: QuitGameLobbyRequest, session: AsyncSession) -> QuitGameLobbyResponse:
    stmt = select(Game).where(Game.id == request.game_id).options(selectinload(Game.players))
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

    secretos_jugador = (game.secretos_por_jugador or {}).get(str(player.id), [])
    es_complice = any("Accomplice" in s for s in secretos_jugador)

    try:
        match action:
            case "Enter":
                if player.is_in_social_disgrace:
                    raise GameError("Jugador con ID {player_id} está en desgracia social", code=409)
                if len(secretos_jugador) > 0:
                    raise GameError("No puedes entrar en desgracia social", code=422)
                player.is_in_social_disgrace = True
                await session.commit()

                # Chequear victoria
                victory = await maybe_finish_game_and_broadcast(game, session)
                if victory:
                    return SocialDisgraceResponse(player_id=player.id, social_disgrace=True)

                return SocialDisgraceResponse(player_id=player.id, social_disgrace=True)

            case "Exit":
                if not player.is_in_social_disgrace:
                    raise GameError("Jugador con ID {player_id} no está en desgracia social", code=409)
                if len(secretos_jugador) == 0:
                    raise GameError("No puedes salir en desgracia social", code=422)
                if es_complice:
                    raise GameError("El cómplice está en desgracia social perpetua", code=422)
                player.is_in_social_disgrace = False
                await session.commit()
                return SocialDisgraceResponse(player_id=player.id, social_disgrace=False)

            case "Play":
                if not player.is_in_social_disgrace:
                    raise GameError("Jugador no está en desgracia social", code=422)
                if request.card_played != "Not So Fast":
                    raise GameError("No puedes jugar esta carta en desgracia social", code=409)
                await session.commit()

                # Chequear victoria
                victory = await maybe_finish_game_and_broadcast(game, session)
                if victory:
                    return SocialDisgraceResponse(player_id=player.id, social_disgrace=True)

                return SocialDisgraceResponse(player_id=player.id, social_disgrace=True)

            case _:
                raise GameError("Acción inválida (sólo Enter, Exit o Play)", code=400)

    except GameError:
        await session.rollback()
        raise
    except Exception as exc:
        await session.rollback()
        raise GameError("Error al manejar la desgracia social", code=500) from exc
