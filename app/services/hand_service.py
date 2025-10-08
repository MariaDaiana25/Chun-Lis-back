from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.models.hand_model import Hand
from app.models.game_model import Game
from app.models.player_model import Player

from app.services.exceptions import GameError  # Usar GameError en vez de HTTPException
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
    """Obtiene las cartas de un jugador SIN validaciones de autenticación"""
    game = await session.get(Game, game_id)
    if not game:
        raise GameError("Partida no encontrada", code=404)

    result_player = await session.execute(
        select(Player).where(Player.id == player_id,
                             Player.game_id == game_id)
    )
    player = result_player.scalars().first()
    if not player:
        raise GameError("Jugador no encontrado en la partida", code=404)

    result_hand = await session.execute(
        select(Hand).where(Hand.player_id == player_id,
                           Hand.game_id == game_id)
    )
    hand = result_hand.scalars().first()
    if not hand:
        raise GameError("Mano no encontrada", code=404)

    return hand.cards


async def descarte_carta(request: DiscardCardRequest, session: AsyncSession) -> DiscardCardResponse:
    result_game = await session.execute(
        select(Game).options(selectinload(Game.players)).where(Game.id == request.game_id)
    )
    game = result_game.scalars().first()

    if not game:
        raise GameError("Partida no encontrada", code=404)
    if not game.started:
        raise GameError("La partida no ha comenzado", code=400)

    player = await session.get(Player, request.player_id)
    if not player or player.game_id != request.game_id:
        raise GameError("Jugador no está en la partida", code=404)

    if game.turn_order and len(game.turn_order) > 0:
        current_player_name = game.turn_order[game.current_turn_index]
        if player.name != current_player_name:
            raise GameError("No es tu turno", code=403)

    result_hand = await session.execute(
        select(Hand).where(Hand.player_id == request.player_id, Hand.game_id == request.game_id)
    )
    hand = result_hand.scalars().first()
    if not hand:
        raise GameError("Mano no encontrada", code=404)

    if not request.card_ids or len(request.card_ids) == 0:
        raise GameError("Debes descartar al menos una carta", code=400)

    for card_id in request.card_ids:
        if not card_id or card_id.strip() == "":
            raise GameError("La carta no existe", code=400)
        if card_id not in hand.cards:
            raise GameError("No posees la carta", code=400)

<<<<<<< HEAD
=======
    if len(request.card_ids) != len(set(request.card_ids)):
        raise GameError("No puedes descartar la misma carta varias veces", code=400)
>>>>>>> 19933ad (Refactor: reemplaza HTTPException por GameError en lógica y tests)

    try:
        discarded_cards = []

        for card_id in request.card_ids:
            hand.cards.remove(card_id)
            game.discard_pile.append(card_id)
            discarded_cards.append(card_id)

        hand.cards = list(hand.cards)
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
        raise GameError("Error inesperado: carta no encontrada en mano", code=500) from e
    except Exception as e:
        await session.rollback()
        raise GameError("Error al descartar cartas", code=500) from e

async def descarte_carta_obligatorio(request: DiscardCardObligatedRequest, session: AsyncSession) -> DiscardCardObligatedResponse:
    result_game = await session.execute(
        select(Game).options(selectinload(Game.players)).where(Game.id == request.game_id)
    )
    game = result_game.scalars().first()
    if not game:
        raise GameError("Partida no encontrada", code=404)
    if not game.started:
        raise GameError("La partida no ha comenzado", code=400)

    player = await session.get(Player, request.player_id)
    if not player or player.game_id != request.game_id:
        raise GameError("Jugador no está en la partida", code=404)

    if game.turn_order and len(game.turn_order) > 0:
        current_player_name = game.turn_order[game.current_turn_index]
        if player.name != current_player_name:
            raise GameError("No es tu turno", code=403)

    result_hand = await session.execute(
        select(Hand).where(Hand.player_id == request.player_id, Hand.game_id == request.game_id)
    )
    hand = result_hand.scalars().first()
    if not hand:
        raise GameError("Mano no encontrada", code=404)

    card_id = request.card_id
    if not card_id or card_id.strip() == "":
        raise GameError("La carta no existe", code=400)
    if card_id not in hand.cards:
        raise GameError("No posees la carta", code=400)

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

        if not hasattr(game, "cartas_por_levantar") or game.cartas_por_levantar is None:
            game.cartas_por_levantar = {}
        game.cartas_por_levantar[str(request.player_id)] = 1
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
        raise GameError("Error inesperado: carta no encontrada en mano", code=500) from e
    except Exception as e:
        await session.rollback()
        raise GameError("Error al descartar carta obligatoria", code=500) from e
