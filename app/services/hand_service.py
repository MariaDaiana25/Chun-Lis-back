from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.models.hand import Hand
from app.models.game import Game
from app.models.player import Player
from app.schemas.schemas import DiscardCardRequest, DiscardCardResponse

async def obtener_mano(session: AsyncSession,
                       game_id: str, player_id: int) -> Hand | None:
    
    result = await session.execute(
        select(Hand).where(
        (Hand.game_id == game_id) &
        (Hand.player_id == player_id)
        )
    )
    return result.scalars_one_or_none()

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
    
    result_hand = await session.execute(
        select(Hand).where(Hand.player_id == request.player_id, Hand.game_id == request.game_id)
    )
    hand = result_hand.scalars().first()
    if not hand:
        raise HTTPException(status_code=404, detail="Mano no encontrada")
    
    if not request.card_ids or len(request.card_ids) == 0:
        raise HTTPException(status_code=400, detail="Debes descartar almenos una carta")
    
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
        
        await session.commit()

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

        return DiscardCardResponse(
            card_ids=discarded_cards,
            remaining_cards_in_hand=remaining_cards,
            remaining_in_discard_deck=remaining_discard,
            success=True
        )
        
    except ValueError as e:
        # Error específico si una carta no existe (no debería pasar por validación previa)
        await session.rollback()
        raise HTTPException(status_code=500, detail="Error inesperado: carta no encontrada en mano") from e
    except Exception as e:
        await session.rollback()
        raise HTTPException(status_code=500, detail="Error al descartar cartas") from e
    