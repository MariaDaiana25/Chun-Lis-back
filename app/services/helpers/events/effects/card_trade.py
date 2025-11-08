import pdb
from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand

from app.services.exceptions import GameError
from app.utils.sqlalchemy_safe import safe_flag_modified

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

    #if player.hand.cards.get(indx[0]) == "Card Trade":
    #    raise GameError("No puedes intercambiar la carta 'Card Trade'", code=400)

    # Cargar la mano de ambos jugadores.
    # `player` y `target_player` pueden ser objetos Player o dicts (en tests).
    # No intentar llamar al constructor Player(...) porque la clase ORM no espera
    # recibir otra instancia o dict como argumento.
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

    aux = hands[0].cards.pop(indx[0]) # Carta del jugador
    hands[1].cards.insert(indx[1], aux)
    aux = hands[1].cards.pop(indx[1]) # Carta de jugador objetivo
    hands[0].cards.insert(indx[0], aux)

    await session.commit()

    return {
        "player_id": player.id,
        "target_player_id": target_player_id,
        "target_player_name": target_player.name,
        "cards_exchanged": [hands[0].cards[indx[0]], hands[1].cards[indx[1]]],
        "cannot_be_cancelled": False
    }