from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import pdb


from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand

from app.services.exceptions import GameError
from app.services.helpers.events.devious import devious_notify_manager
from app.utils.sqlalchemy_safe import safe_flag_modified

async def effect_dead_card_folly(
    game: Game,
    player: Player,
    extra_data: dict[str, Any],
    session: AsyncSession
) -> dict[str, Any]:
    """Todos los jugadores deben pasar una carta de su mano al jugador a su izquierda o derecha, 
    el jugador activo decide en que direccion"""

    players_id = []
    gp = game.__dict__.get('players')
    if gp is None:
        result = await session.execute(select(Player).where(Player.game_id == game.id))
        gp = result.scalars().all()
    #pdb.set_trace()


    for p in gp:
        pid = p['id'] if isinstance(p, dict) else getattr(p, 'id', None)
        if pid is not None:
            players_id.append(pid)

    direction = extra_data.get("direction")  # 'left' o 'right'
    if direction not in ("left", "right"):
        raise GameError("Debes especificar 'direction' en extra_data como 'left' o 'right'", code=400)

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
    if not extra_data.get("card_index"):
        return {
            "phase": "selecting_cards",
            "message": "Todos los jugadores deben pasar una carta a su izquierda o derecha"
        }
    card_index_map = extra_data.get("card_index", {}) or {}
    # normalizar: a veces el cliente puede enviar el mapping como JSON-string
    if isinstance(card_index_map, str):
        try:
            import json
            card_index_map = json.loads(card_index_map)
        except Exception:
            # Intentar parsear formatos tolerantes como "{(5,0),(6,0)}" o "[(5,0),(6,0)]"
            try:
                import re
                pairs = re.findall(r"\(?\s*(\d+)\s*,\s*(\d+)\s*\)?", card_index_map)
                if pairs:
                    card_index_map = {int(k): int(v) for k, v in pairs}
                else:
                    # intento alternativo tipo "5:0,6:0"
                    kvs = re.findall(r"(\d+)\s*[:=]\s*(\d+)", card_index_map)
                    if kvs:
                        card_index_map = {int(k): int(v) for k, v in kvs}
                    else:
                        card_index_map = {}
            except Exception:
                card_index_map = {}


    # Ejecutar intercambio
    if extra_data.get("phase") == "card_swap":
        length = len(players_id)
        exchanged_cards = []
        for player_id in players_id:
            hand = hands.get(player_id)
            if not hand:
                raise GameError(f"Mano del jugador {player_id} no encontrada", code=404)

            # Obtener índice (puede venir como str key o int key)
            idx = None
            if isinstance(card_index_map, dict) and str(player_id) in card_index_map:
                idx = int(card_index_map[str(player_id)])
            elif isinstance(card_index_map, dict) and player_id in card_index_map:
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
                await devious_notify_manager(game.id, player_id, target_id, aux)
            else:
                target_id = players_id[(pos + 1) % length]
                await devious_notify_manager(game.id, player_id, target_id, aux)

            hands[target_id].cards.append(aux)
            safe_flag_modified(hand, "cards")
            exchanged_cards.append({"from": player_id, "to": target_id, "card": aux})

        await session.commit()
        return {
            "phase": "card_swap",
            "message": "Todas las cartas han sido intercambiadas correctamente",
            "exchanged_cards": exchanged_cards
        }
