from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand

from app.services.exceptions import GameError
from app.utils.sqlalchemy_safe import safe_flag_modified

async def effect_dead_card_folly(
    game: Game,
    player: Player,
    extra_data: dict[str, Any],
    session: AsyncSession
) -> dict[str, Any]:
    """Todos los jugadores deben pasar una carta de su mano al jugador a su izquierda o derecha, 
    el jugador activo decide en que direccion"""

    # Preparar datos
    players_id = [p.id for p in game.players if p]

    direction = extra_data.get("direction")  # 'left' o 'right'
    if direction not in ("left", "right"):
        raise GameError("Debes especificar 'direction' en extra_data como 'left' o 'right'", code=400)

    # Cargar las manos de todos los jugadores (incluye la del actor que ya fue cargada por orchestrate_event)
    hands: dict[int, Hand] = {}
    for pid in players_id:
        result = await session.execute(
            select(Hand).where(
                Hand.player_id == pid,
                Hand.game_id == game.id
            )
        )
        hand = result.scalars().first()
        if not hand:
            hand = Hand(player_id=pid, game_id=game.id)
            session.add(hand)
        hands[pid] = hand

    # Verificar si todos los jugadores han seleccionado un índice (fase de selección)
    card_index_map = extra_data.get("card_index", {}) or {}
    missing = [pid for pid in players_id if str(pid) not in card_index_map and pid not in card_index_map]
    if missing:
        return {
            "phase": "selecting_cards",
            "message": "Todos los jugadores deben pasar una carta a su izquierda o derecha"
        }

    # Ejecutar intercambio
    if extra_data.get("phase") == "card_swap":
        length = len(players_id)
        exchanged_cards = []
        for player_id in players_id:
            hand = hands.get(player_id)
            if not hand:
                raise GameError(f"Mano del jugador {player_id} no encontrada", code=404)

            # Obtener índice (puede venir como str key)
            idx = None
            if str(player_id) in card_index_map:
                idx = int(card_index_map[str(player_id)])
            elif player_id in card_index_map:
                idx = int(card_index_map[player_id])
            else:
                raise GameError(f"Índice de carta no proporcionado para jugador {player_id}", code=400)

            if idx is None or idx < 0 or idx >= len(hand.cards):
                raise GameError(f"Índice de carta no válido para jugador {player_id}", code=400)

            aux = hand.cards.pop(idx)
            # calcular target
            pos = players_id.index(player_id)
            if direction == "left":
                target_id = players_id[(pos - 1) % length]
            else:
                target_id = players_id[(pos + 1) % length]

            hands[target_id].cards.append(aux)
            safe_flag_modified(hand, "cards")
            exchanged_cards.append({"from": player_id, "to": target_id, "card": aux})

        await session.commit()
        return {
            "phase": "card_swap",
            "message": "Todas las cartas han sido intercambiadas correctamente",
            "exchanged_cards": exchanged_cards
        }
