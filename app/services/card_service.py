from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.models.hand_model import Hand
from app.models.game_model import Game
from app.models.player_model import Player

from fastapi import HTTPException
from app.schemas.card_schema import (DrawFromDeckRequest, DrawFromDeckResponse, 
                                     DrawCardRequest, DrawCardResponse)
from app.utils.websockets_manager import manager


async def draw_from_deck(game_id: str, request: DrawFromDeckRequest, session: AsyncSession) -> DrawFromDeckResponse:
    """
    Sacar carta superior del mazo y agregarla a la mano del jugador.
    """
    # Obtener el juego con validaciones
    result_game = await session.execute(
        select(Game).options(selectinload(Game.players)).where(Game.id == game_id)
    )
    game = result_game.scalars().first()
    
    if not game:
        raise HTTPException(status_code=404, detail="Partida no encontrada")
    
    if not game.started:
        raise HTTPException(status_code=400, detail="La partida no ha comenzado")

    # Validar jugador
    player = await session.get(Player, request.player_id)
    if not player or player.game_id != game_id:
        raise HTTPException(status_code=404, detail="Jugador no está en la partida")
    
    # Obtener la mano del jugador
    result_hand = await session.execute(
        select(Hand).where(Hand.player_id == request.player_id, Hand.game_id == game_id)
    )
    hand = result_hand.scalars().first()
    if not hand:
        raise HTTPException(status_code=404, detail="Mano no encontrada")
    
    # Validar que hay cartas en el mazo
    if not game.deck or len(game.deck) == 0:
        raise HTTPException(status_code=400, detail="No hay cartas en el mazo")
    
    try:
        # Para guardar la última carta visible cuando queda una sola carta en el mazo es correcto.
        if len(game.deck) == 1:
            game.ultima_carta_visible = game.deck[0]
            await session.commit()
        # Tomar carta superior del mazo
        added_card = game.deck.pop(0)
        
        # Agregar la carta a la mano del jugador
        hand.cards.append(added_card)
        
        # Broadcast del evento
        await manager.broadcast(game_id, {
            "event": "draw_from_deck",
            "game_id": game_id,
            "player_id": request.player_id,
            "player_name": player.name,
            "added_card": added_card,
            "remaining_in_deck": len(game.deck)
        })
        
        # Commit de los cambios
        game.turn_phase = "discard_and_end_turn"
        await session.commit()
        
        return DrawFromDeckResponse(
            player_id=request.player_id,
            player_hand=hand.cards,
            added_card=added_card,
            remaining_deck=len(game.deck)
        )
        
    except Exception as e:
        await session.rollback()
        raise HTTPException(status_code=500, detail="Error al sacar carta del mazo") from e


async def tomar_carta(request: DrawCardRequest, session: AsyncSession) -> DrawCardResponse:
    """
    Tomar cartas específicas del mazo según los IDs proporcionados.
    """
    result_game = await session.execute(
        select(Game).options(selectinload(Game.players)).where(Game.id == request.game_id)
    )
    game = result_game.scalars().first()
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
        raise HTTPException(status_code=400, detail="Debes tomar al menos una carta")
    if len(request.card_ids) > len(game.deck):
        raise HTTPException(status_code=400, detail="Sin suficientes cartas en el mazo")

    if not game.deck or (len(game.deck) == 0):
        raise HTTPException(status_code=400, detail="No hay cartas en el mazo")
    
    try:
        draw_cards_ = []
        if game.deck:
            card = game.deck.pop(0)
            draw_cards_.append(card)
            game.draw_cards.append(card)
            hand.cards.extend(draw_cards_)

            await manager.broadcast(request.game_id, {
                "event": "draw_cards",
                "game_id": request.game_id,
                "player_id": request.player_id,
                "player_name": player.name,
                "card_ids": draw_cards_,
                "cards_discarded_count": len(draw_cards_),
                "remaining_in_deck": len(game.deck)
            })
            
        return DrawCardResponse(
            player_id=request.player_id,
            player_hand=hand.cards,
            draw_cards=draw_cards_,
            remaining_deck=len(game.deck)
        )
    except Exception as e:
        await session.rollback()
        raise HTTPException(status_code=500, detail="Error al tomar cartas del mazo") from e