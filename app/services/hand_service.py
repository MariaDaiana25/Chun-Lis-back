from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.models.hand_model import Hand
from app.models.game_model import Game
from app.models.player_model import Player

from fastapi import HTTPException
from app.schemas.schemas import (DiscardCardRequest, DiscardCardResponse, DiscardCardObligatedRequest, DiscardCardObligatedResponse)
from app.utils.websockets_manager import manager


async def obtener_mano(session: AsyncSession,
                       game_id: str, player_id: int) -> Hand | None:
    result = await session.execute(
        select(Hand).where(
            (Hand.game_id == game_id) &
            (Hand.player_id == player_id)
        )
    )
    return result.scalars().one_or_none()


async def obtener_mano_simple(session: AsyncSession,
                              game_id: str, 
                              player_id: int) -> list[str]:
    
    """Correción sobre: Obtiene las cartas de un jugador SIN validaciones de autenticación"""
    
    # Validar que la partida existe
    game = await session.get(Game, game_id)
    if not game:
        raise HTTPException(status_code=404, detail="Partida no encontrada")

    # Validar que el jugador pertenece a la partida  
    result_player = await session.execute(
        select(Player).where(Player.id == player_id,
                             Player.game_id == game_id)
    )
    player = result_player.scalars().first()
    if not player:
        raise HTTPException(status_code=404, detail="Jugador no encontrado en la partida")

    # Obtener la mano del jugador
    result_hand = await session.execute(
        select(Hand).where(Hand.player_id == player_id,
                           Hand.game_id == game_id)
    )
    hand = result_hand.scalars().first()
    if not hand:
        raise HTTPException(status_code=404, detail="Mano no encontrada")

    return hand.cards


async def descarte_carta(request: DiscardCardRequest, session: AsyncSession) -> DiscardCardResponse:
    result_game = await session.execute(
        select(Game).options(selectinload(Game.players)).where(Game.id == request.game_id)
    )
    game = result_game.scalars().first()

    if not game:
        raise HTTPException(status_code=404, detail="Partida no encontrada")

    if not game.started:
        raise HTTPException(status_code=400, detail="La partida no ha comenzado")

    player = await session.get(Player, request.player_id)
    if not player or player.game_id != request.game_id:
        raise HTTPException(status_code=404, detail="Jugador no está en la partida")


#==================================================================================        
    # VERIFICA QUE SEA EL TURNO DEL JUGADOR

    if game.turn_order and len(game.turn_order) > 0:
        current_player_name = game.turn_order[game.current_turn_index]
        if player.name != current_player_name:
            raise HTTPException(status_code=403, detail="No es tu turno")

#==================================================================================
    result_hand = await session.execute(
        select(Hand).where(Hand.player_id == request.player_id, Hand.game_id == request.game_id)
    )
    hand = result_hand.scalars().first()
    if not hand:
        raise HTTPException(status_code=404, detail="Mano no encontrada")

    if not request.card_ids or len(request.card_ids) == 0:
        raise HTTPException(status_code=400, detail="Debes descartar al menos una carta")

    for card_id in request.card_ids:
        if not card_id or card_id.strip() == "":
            raise HTTPException(status_code=400, detail="La carta no existe")
        if card_id not in hand.cards:
            raise HTTPException(status_code=400, detail=f"No posees la carta")

    if len(request.card_ids) != len(set(request.card_ids)):
        raise HTTPException(status_code=400, detail="No puedes descartar la misma carta varias veces")

    try:
        discarded_cards = []

        for card_id in request.card_ids:
            hand.cards.remove(card_id)
            game.discard_pile.append(card_id)
            discarded_cards.append(card_id)

        hand.cards = list(hand.cards)  # <-- Esta línea fuerza la actualización
        await session.commit()

        await session.refresh(hand)

        remaining_cards = len(hand.cards)
        remaining_discard = len(game.discard_pile)

        await manager.broadcast(request.game_id, {
            "event": "discard_cards",
            "game_id": request.game_id,
            "player_id": request.player_id,
            "player_name": player.name,
            "card_ids": discarded_cards,
            "cards_discarded_count": len(discarded_cards),
            "remaining_cards_in_hand": remaining_cards,
            "remaining_in_discard_deck": remaining_discard
        })

        # Después de descartar cartas, se cambia la fase del turno a "discard_and_end_turn"
        # para que el jugador pueda terminar el turno. Antes esto solo pasaba si se usaba el endpoint de pasar acción,
        # pero ahora también ocurre al descartar normalmente.
        descartadas = len(request.card_ids)
        if not hasattr(game, "cartas_por_levantar") or game.cartas_por_levantar is None:
            game.cartas_por_levantar = {}
        game.cartas_por_levantar[str(request.player_id)] = descartadas
        game.turn_phase = "discard_and_end_turn"
        await session.commit()

        return DiscardCardResponse(
            card_ids=discarded_cards,
            remaining_cards_in_hand=remaining_cards,
            remaining_in_discard_deck=remaining_discard,
            success=True
        )

    except ValueError as e:
        await session.rollback()
        raise HTTPException(status_code=500, detail="Error inesperado: carta no encontrada en mano") from e
    except Exception as e:
        await session.rollback()
        raise HTTPException(status_code=500, detail="Error al descartar cartas") from e

async def descarte_carta_obligatorio(request: DiscardCardObligatedRequest, session: AsyncSession) -> DiscardCardObligatedResponse:
    # Buscar la partida
    result_game = await session.execute(
        select(Game).options(selectinload(Game.players)).where(Game.id == request.game_id)
    )
    game = result_game.scalars().first()
    if not game:
        raise HTTPException(status_code=404, detail="Partida no encontrada")
    if not game.started:
        raise HTTPException(status_code=400, detail="La partida no ha comenzado")

    # Buscar el jugador
    player = await session.get(Player, request.player_id)
    if not player or player.game_id != request.game_id:
        raise HTTPException(status_code=404, detail="Jugador no está en la partida")

    # Verificar turno
    if game.turn_order and len(game.turn_order) > 0:
        current_player_name = game.turn_order[game.current_turn_index]
        if player.name != current_player_name:
            raise HTTPException(status_code=403, detail="No es tu turno")

    # Buscar la mano
    result_hand = await session.execute(
        select(Hand).where(Hand.player_id == request.player_id, Hand.game_id == request.game_id)
    )
    hand = result_hand.scalars().first()
    if not hand:
        raise HTTPException(status_code=404, detail="Mano no encontrada")

    # Validar carta
    card_id = request.card_id
    if not card_id or card_id.strip() == "":
        raise HTTPException(status_code=400, detail="La carta no existe")
    if card_id not in hand.cards:
        raise HTTPException(status_code=400, detail="No posees la carta")


async def descarte_carta_obligatorio(request: DiscardCardObligatedRequest, session: AsyncSession) -> DiscardCardObligatedResponse:
    # Buscar la partida
    result_game = await session.execute(
        select(Game).options(selectinload(Game.players)).where(Game.id == request.game_id)
    )
    game = result_game.scalars().first()
    if not game:
        raise HTTPException(status_code=404, detail="Partida no encontrada")
    if not game.started:
        raise HTTPException(status_code=400, detail="La partida no ha comenzado")

    # Buscar el jugador
    player = await session.get(Player, request.player_id)
    if not player or player.game_id != request.game_id:
        raise HTTPException(status_code=404, detail="Jugador no está en la partida")

    # Verificar turno
    if game.turn_order and len(game.turn_order) > 0:
        current_player_name = game.turn_order[game.current_turn_index]
        if player.name != current_player_name:
            raise HTTPException(status_code=403, detail="No es tu turno")

    # Buscar la mano
    result_hand = await session.execute(
        select(Hand).where(Hand.player_id == request.player_id, Hand.game_id == request.game_id)
    )
    hand = result_hand.scalars().first()
    if not hand:
        raise HTTPException(status_code=404, detail="Mano no encontrada")

    # Validar carta
    card_id = request.card_id
    if not card_id or card_id.strip() == "":
        raise HTTPException(status_code=400, detail="La carta no existe")
    if card_id not in hand.cards:
        raise HTTPException(status_code=400, detail="No posees la carta")

    try:
        hand.cards.remove(card_id)
        game.discard_pile.append(card_id)
        hand.cards = list(hand.cards)
        await session.commit()
        await session.refresh(hand)

        remaining_cards = len(hand.cards)
        remaining_discard = len(game.discard_pile)

        await manager.broadcast(request.game_id, {
            "event": "discard_card_obligated",
            "game_id": request.game_id,
            "player_id": request.player_id,
            "player_name": player.name,
            "card_id": card_id,
            "remaining_cards_in_hand": remaining_cards,
            "remaining_in_discard_deck": remaining_discard
        })

        # Acá también después de descartar la carta obligatoria,
        # se cambia la fase del turno a "discard_and_end_turn" para que el jugador pueda terminar el turno.
        if not hasattr(game, "cartas_por_levantar") or game.cartas_por_levantar is None:
            game.cartas_por_levantar = {}
        game.cartas_por_levantar[str(request.player_id)] = 1  # Solo una carta descartada
        game.turn_phase = "discard_and_end_turn"
        await session.commit()

        return DiscardCardObligatedResponse(
            card_id=card_id,
            remaining_cards_in_hand=remaining_cards,
            remaining_in_discard_deck=remaining_discard,
            success=True
        )
    except ValueError as e:
        await session.rollback()
        raise HTTPException(status_code=500, detail="Error inesperado: carta no encontrada en mano") from e
    except Exception as e:
        await session.rollback()
        raise HTTPException(status_code=500, detail="Error al descartar carta obligatoria") from e
