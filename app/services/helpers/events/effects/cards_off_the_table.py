"""
Efecto de carta: Cards off the table

Regla:
"Their plans are discovered!
Choose a player, who must discard all the 'Not so fast...' cards in their hand.
The action cannot be cancelled by a 'Not so fast...' card."
"""
from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand
from app.services.exceptions import GameError

from app.utils.sqlalchemy_safe import safe_flag_modified
from app.utils.websockets_manager import manager
from fastapi import WebSocket
import asyncio


NOT_SO_FAST = "Not so fast"


async def effect_cards_off_the_table(
    game: Game,
    player: Player,
    extra_data: dict[str, Any],
    session: AsyncSession
) -> dict[str, Any]:
    """
    Cards off the table effect.
    
    Descarta todas las cartas 'Not so fast...' de la mano del jugador objetivo.
    Esta acción NO puede ser cancelada por 'Not so fast...'.
    
    Args:
        game: Instancia de Game
        player: Jugador que ejecuta el evento
        extra_data: {"target_player_id": int}
        session: AsyncSession
    
    Raises:
        GameError: Si no se especifica target_player_id o el jugador no existe
    """
    target_player_id = extra_data.get("target_player_id")
    if not target_player_id:
        raise GameError(
            "Debes especificar 'target_player_id' en extra_data", 
            code=400
        )
    
    # Cargar jugador objetivo
    target_player = await session.get(Player, target_player_id)
    if not target_player or target_player.game_id != game.id:
        raise GameError("Jugador objetivo no encontrado en la partida", code=404)
    
    # Cargar mano del jugador objetivo
    result = await session.execute(
        select(Hand).where(
            Hand.player_id == target_player_id,
            Hand.game_id == game.id
        )
    )
    target_hand = result.scalars().first()
    if not target_hand:
        raise GameError("Mano del jugador objetivo no encontrada", code=404)
    
    # Contar y remover todas las "Not so fast"
    discarded_cards = [card for card in target_hand.cards if card == NOT_SO_FAST]
    target_hand.cards = [card for card in target_hand.cards if card != NOT_SO_FAST]
    
    # Agregar al descarte
    if not hasattr(game, 'discard_pile') or game.discard_pile is None:
        game.discard_pile = []
    game.discard_pile.extend(discarded_cards)
    

    # Marcar modificaciones
    safe_flag_modified(target_hand, "cards")
    safe_flag_modified(game, "discard_pile")

    # Enviar evento WS personalizado a todos los jugadores, el frontend filtra por target_player_id
    game_id_str = str(game.id)
    if game_id_str in manager.active_connections:
        for ws in manager.active_connections[game_id_str]:
            await manager.send_personal_message(
                {
                    "type": "cards_off_the_table_targeted",
                    "message": "Te han jugado 'Cards off the table'. Se eliminarán tus 'Not so fast'.",
                    "game_id": game.id,
                    "target_player_id": target_player_id
                },
                ws
            )

    return {
        "target_player_id": target_player_id,
        "target_player_name": target_player.name,
        "cards_discarded": len(discarded_cards),
        "cannot_be_cancelled": True
    }
