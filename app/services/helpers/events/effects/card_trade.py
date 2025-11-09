import pdb
from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand

from app.services.exceptions import GameError
from app.utils.sqlalchemy_safe import safe_flag_modified

from app.utils.websockets_manager import manager


def _get_card_name(raw_card: object) -> str | None:
    """Normaliza y devuelve el nombre de la carta desde distintos formatos.

    Soporta:
    - string (nombre directamente)
    - dict (keys: 'name', 'card_name', 'card_type')
    - objetos con atributos 'name', 'card_name' o 'card_type'
    """
    if isinstance(raw_card, str):
        return raw_card
    if isinstance(raw_card, dict):
        return raw_card.get('name') or raw_card.get('card_name') or raw_card.get('card_type')
    return getattr(raw_card, 'name', None) or getattr(raw_card, 'card_name', None) or getattr(raw_card, 'card_type', None)


async def _notify_blackmailed(game_id: str, sender, receiver, card_name: str) -> None:
    """Envía un broadcast cuando una carta 'Blackmailed' es enviada entre jugadores.

    sender/receiver pueden ser dicts o objetos ORM; se extrae el id de forma segura.
    """
    sender_id = sender['id'] if isinstance(sender, dict) else getattr(sender, 'id', None)
    receiver_id = receiver['id'] if isinstance(receiver, dict) else getattr(receiver, 'id', None)
    _msg = {
        "type": "blackmailed_sent",
        "from_player_id": sender_id,
        "to_player_id": receiver_id,
        "card": card_name
    }
    try:
        await manager.broadcast(game_id, _msg)
    except Exception:
        # No queremos que falle el intercambio por un problema de WS
        return

async def effect_card_trade(
    game: Game,
    player: Player,
    extra_data: dict[str, Any],
    session: AsyncSession
) -> dict[str, Any]:
    """Selecciona un jugador e intercambia una carta de tu mano con él."""

    target_player_id = extra_data.get("target_player_id")
    if not target_player_id:
        raise GameError(
            "Debes especificar 'target_player_id' en extra_data", 
            code=400
        )

    target_player = await session.get(Player, target_player_id)
    if not target_player or target_player.game_id != game.id:
        raise GameError("Jugador objetivo no encontrado en la partida", code=404)

    indx = [int(extra_data.get("player_card_index")), int(extra_data.get("target_player_card_index"))]
    #pdb.set_trace()
    for i in indx:
        if i is None or i < 0 or i > game.max_players:
            raise GameError("Índice de carta no válido", code=400)

    players = [player, target_player]
    hands = []
    for p in players:
        # obtener player id de forma segura (soporta dicts y objetos)
        pid = p['id'] if isinstance(p, dict) else getattr(p, 'id', None)
        if pid is None:
            raise GameError("Jugador inválido: no se encontró 'id'", code=400)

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
        hands.append(hand)

    # Movimiento 1: jugador -> target
    aux = hands[0].cards.pop(indx[0])  # Carta del jugador
    card_name = _get_card_name(aux)
    if card_name == "Card Trade":
        raise GameError("No puedes intercambiar la carta 'Card Trade'", code=400)

    hands[1].cards.insert(indx[1], aux)

    # Si la carta enviada era 'Blackmailed', notificar via WS quién la envió y quién la recibió
    if card_name == "Blackmailed":
        await _notify_blackmailed(game.id, players[0], players[1], card_name)

    # Movimiento 2: target -> jugador (retorno)
    aux = hands[1].cards.pop(indx[1])  # Carta de jugador objetivo
    returned_card_name = _get_card_name(aux)
    hands[0].cards.insert(indx[0], aux)

    # Si la carta devuelta era 'Blackmailed', notificar también
    if returned_card_name == "Blackmailed":
        await _notify_blackmailed(game.id, players[1], players[0], returned_card_name)

    card_exchanged = [hands[0].cards[indx[0]], hands[1].cards[indx[1]]]
    

    await session.commit()

    return {
        "player_id": player.id,
        "target_player_id": target_player_id,
        "target_player_name": target_player.name,
        "cards_exchanged": card_exchanged,
        "cannot_be_cancelled": False
    }

