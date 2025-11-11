from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand

from app.services.exceptions import GameError
from app.utils.sqlalchemy_safe import safe_flag_modified
from app.utils.websockets_manager import manager

async def effect_card_trade(
    game: Game,
    player: Player,
    hand: Hand, # <--- Aceptar la mano del jugador (player.hand)
    extra_data: dict[str, Any],
    session: AsyncSession
) -> dict[str, Any]:
    
    """Selecciona un jugador e intercambia una carta de tu mano con él."""

    target_player_id = extra_data.get("target_player_id")
    if not target_player_id:
        raise GameError("Debes especificar 'target_player_id'", code=400)
    
    target_player = await session.get(Player, target_player_id)
    if not target_player or target_player.game_id != game.id:
        raise GameError("Jugador objetivo no encontrado", code=404)
    
    if target_player.id == player.id:
        raise GameError("No puedes intercambiar cartas contigo mismo", code=400)

    player_card_index = extra_data.get("player_card_index")
    target_card_index = extra_data.get("target_player_card_index")
    if player_card_index is None or player_card_index < 0:
        raise GameError("Índice de carta propia inválido", code=400)
    
    if target_card_index is None or target_card_index < 0:
        raise GameError("Índice de carta objetivo inválido", code=400)

    target_hand_result = await session.execute(
        select(Hand).where(
            Hand.player_id == target_player.id,
            Hand.game_id == game.id
        )
    )
    target_hand = target_hand_result.scalars().first()
    if not target_hand:
        raise GameError("Mano del jugador objetivo no encontrada", code=404)

    if player_card_index >= len(hand.cards):
        raise GameError("Índice de tu carta fuera de rango", code=400)
    if target_card_index >= len(target_hand.cards):
        raise GameError("Índice de la carta objetivo fuera de rango", code=400)

    if hand.cards[player_card_index] == "Card trade":
        raise GameError("No puedes intercambiar la propia carta 'Card trade'", code=400)

    try:
        card_from_player = hand.cards.pop(player_card_index)
        card_from_target = target_hand.cards.pop(target_card_index)
        hand.cards.insert(player_card_index, card_from_target)
        target_hand.cards.insert(target_card_index, card_from_player)
        # Marcar ambas manos como modificadas para SQLAlchemy
        safe_flag_modified(hand, "cards")
        safe_flag_modified(target_hand, "cards")

        # Detectar si se intercambió "Social Faux Pas" y notificar al receptor
        if card_from_player == "Social Faux Pas" or card_from_player == "Social Faux Pass":
            await manager.broadcast(game.id, {
                "event": "social_faux_pas_received",
                "player_id": target_player.id,
                "player_name": target_player.name,
                "from_player_id": player.id,
                "from_player_name": player.name,
                "source": "Card Trade",
                "message": f"{target_player.name} recibió 'Social Faux Pas' de {player.name} mediante Card Trade"
            })
        
        if card_from_target == "Social Faux Pas" or card_from_target == "Social Faux Pass":
            await manager.broadcast(game.id, {
                "event": "social_faux_pas_received",
                "player_id": player.id,
                "player_name": player.name,
                "from_player_id": target_player.id,
                "from_player_name": target_player.name,
                "source": "Card Trade",
                "message": f"{player.name} recibió 'Social Faux Pas' de {target_player.name} mediante Card Trade"
            })

    except IndexError:
        raise GameError("Error de índices durante el intercambio", code=500)
    
    except Exception as e:
        raise GameError(f"Error inesperado al intercambiar: {e}", code=500)
    return {
        "player_id": player.id,
        "target_player_id": target_player_id,
        "target_player_name": target_player.name,
        "cards_exchanged": [card_from_player, card_from_target],
        "cannot_be_cancelled": False,
        "message": f"{player.name} intercambió una carta con {target_player.name}."
    }