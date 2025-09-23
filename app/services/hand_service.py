# pylint: disable=missing-function-docstring

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from fastapi import HTTPException

from app.utils.websockets_manager import manager
from app.schemas.schemas import DiscardCardRequest, DiscardCardResponse, DiscardCardObligatedRQ
from app.models.hand import Hand
from app.models.game import Game
from app.models.player import Player

async def obtener_mano(session: AsyncSession,
                       game_id: str, player_id: int) -> Hand | None:
    
    result = await session.execute(
        select(Hand).where(
        (Hand.game_id == game_id) &
        (Hand.player_id == player_id)
        )
    )
    return result.scalars_one_or_none()

async def obtener_mano_con_validaciones(session: AsyncSession,
                                       game_id: str,
                                       player_id: int,
                                       current_user_id: int,
                                       is_admin: bool = False) -> list[str]:
    
    # Se verifica que la partida exista
    result_game = await session.get(Game, game_id)
    game = result_game
    if not game:
        raise HTTPException(status_code=404, detail="Partida no encontrada")
    
    # Verifica que el jugador esté en la partida
    result_player = await session.execute(
        select(Player).where(Player.id == player_id,
                             Player.game_id == game_id)
    )
    player = result_player.scalars().first()

    if not player:
        raise HTTPException(status_code=404, detail="Jugador no encontrado en la partida")
    
    # Verifica acceso (solo el dueño o admin)
    if player.id != current_user_id and not is_admin:
        raise HTTPException(status_code=403,
                            detail="No tienes permiso para ver esta mano")
    
    # Obtiene mano del jugador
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
    
    # Validar partida
    if not game:
        raise HTTPException(status_code=404, detail="Partida no encontrada")
    
    if not game.started:
        raise HTTPException(status_code=400, detail="La partida no ha comenzado")

    # Validar jugador
    player = await session.get(Player, request.player_id)
    if not player or player.game_id != request.game_id:
        raise HTTPException(status_code=404, detail="Jugador no está en la partida")
    
    # Validar mano
    result_hand = await session.execute(
        select(Hand).where(Hand.player_id == request.player_id, Hand.game_id == request.game_id)
    )
    hand = result_hand.scalars().first()
    if not hand:
        raise HTTPException(status_code=404, detail="Mano no encontrada")
    
    # Validar lista de cartas
    if not request.card_ids or len(request.card_ids) == 0:
        raise HTTPException(status_code=400, detail="Debes descartar almenos una carta")
    
    # Validar cartas en mano jugador
    for card_id in request.card_ids:
        if not card_id or card_id.strip() == "":
            raise HTTPException(status_code=400, detail="La carta no existe")
        
        if card_id not in hand.cards:
            raise HTTPException(status_code=400, detail=f"No posees la carta")
    
    # Validar carta duplicada en request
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
    
async def descarte_obligatorio(request: DiscardCardObligatedRQ, session: AsyncSession) -> DiscardCardResponse:
    result_game = await session.execute(select(Game).options(selectinload(Game.players)).where(Game.id == request.game_id))
    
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
    
    # Validar que la mano tenga cartas
    if len(hand.cards) == 0:
        raise HTTPException(status_code=400, detail="No tienes cartas para descartar")
    
    try:
        discarded_cards = []
        
        card_to_discard = hand.cards.pop(0)#Aca descarta la primera carta podria ser cualquiera
        discarded_cards.append(card_to_discard)
        game.discard_pile.append(card_to_discard)
        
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
        await session.rollback()
        raise HTTPException(status_code=500, detail="Error inesperado: carta no encontrada en mano") from e
    except Exception as e:
        await session.rollback()
        raise HTTPException(status_code=500, detail="Error al descartar cartas") from e