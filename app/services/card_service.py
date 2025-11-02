from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.models.hand_model import Hand
from app.models.game_model import Game
from app.models.player_model import Player

from app.services.exceptions import GameError
from app.schemas.card_schema import (DrawFromDeckRequest, DrawFromDeckResponse, 
                                     DrawCardRequest, DrawCardResponse,
                                     LastDiscardedCardsRequest, LastDiscardedCardsResponse)
from app.utils.websockets_manager import manager
from app.utils.sqlalchemy_safe import safe_flag_modified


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
        raise GameError("Partida no encontrada", code=404)
    
    if not game.started:
        raise GameError("La partida no ha comenzado", code=400)

    # Validar jugador
    player = await session.get(Player, request.player_id)
    if not player or player.game_id != game_id:
        raise GameError("Jugador no está en la partida", code=404)
    
    # Obtener la mano del jugador
    result_hand = await session.execute(
        select(Hand).where(Hand.player_id == request.player_id, Hand.game_id == game_id)
    )
    hand = result_hand.scalars().first()
    if not hand:
        raise GameError("Mano no encontrada", code=404)

    # REFRESH para asegurar que cartas_por_levantar esté actualizado
    await session.refresh(game)

    # DEBUG: mostrar el estado de cartas_por_levantar y player id para diagnosticar
    try:
        print(f"[DEBUG draw_from_deck] game_id={game.id} cartas_por_levantar={repr(getattr(game, 'cartas_por_levantar', None))} player_id={player.id}")
    except Exception:
        # no bloquear en producción por el logging de diagnóstico
        pass

    # Validar que hay cartas en el mazo
    if not game.deck or len(game.deck) == 0:
        raise GameError("No hay cartas en el mazo", code=400)
    
    # Antes de permitir robar
    if not hasattr(game, "cartas_por_levantar") or game.cartas_por_levantar is None:
        game.cartas_por_levantar = {}
    puede_levantar = game.cartas_por_levantar.get(str(player.id), 0)
    faltan_para_seis = 6 - len(hand.cards)
    
    if puede_levantar <= 0 or faltan_para_seis <= 0:
        
        raise GameError("No puedes levantar más cartas este turno", code=400)
    # Permitir solo levantar una carta por llamada
    main = getattr(game, 'deck', []) or []
    if not main:
        raise GameError("No hay cartas en el mazo", code=400)
    added_card = main.pop(0)
    game.deck = main
    safe_flag_modified(game, "deck")
    hand.cards.append(added_card)
    safe_flag_modified(hand, "cards")
    game.cartas_por_levantar[str(player.id)] -= 1
    
    # Si ya levantó todas las que podía, pasar a discard_and_end_turn
    if game.cartas_por_levantar[str(player.id)] <= 0:
        game.turn_phase = "discard_and_end_turn"
    await session.commit()

    # Broadcast del evento
    await manager.broadcast(game_id, {
        "event": "draw_from_deck",
        "game_id": game_id,
        "player_id": request.player_id,
        "player_name": player.name,
        "added_card": added_card,
        "remaining_in_deck": len(game.deck)
    })

    return DrawFromDeckResponse(
        player_id=request.player_id,
        player_hand=hand.cards,
        added_card=added_card,
        remaining_deck=len(game.deck)
    )


async def tomar_carta(request: DrawCardRequest, session: AsyncSession) -> DrawCardResponse:
    """
    Tomar cartas específicas del mazo según los IDs proporcionados.
    """
    result_game = await session.execute(
        select(Game).options(selectinload(Game.players)).where(Game.id == request.game_id)
    )
    game = result_game.scalars().first()
    if not game.started:
        raise GameError("La partida no ha comenzado", code=400)

    player = await session.get(Player, request.player_id)
    if not player or player.game_id != request.game_id:
        raise GameError("Jugador no está en la partida", code=404)
    
    result_hand = await session.execute(
        select(Hand).where(Hand.player_id == request.player_id, Hand.game_id == request.game_id)
    )
    hand = result_hand.scalars().first()
    if not hand:
        raise GameError("Mano no encontrada", code=404)
    
    if not request.card_ids or len(request.card_ids) == 0:
        raise GameError("Debes tomar al menos una carta", code=400)
    if len(request.card_ids) > len(game.deck):
        raise GameError("Sin suficientes cartas en el mazo", code=400)

    if not game.deck or (len(game.deck) == 0):
        raise GameError("No hay cartas en el mazo", code=400)
    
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
        raise GameError("Error al tomar cartas del mazo", code=500) from e
    

async def take_last_discarded_logic(request: LastDiscardedCardsRequest, n_last: int, session: AsyncSession) -> LastDiscardedCardsResponse: 
    result = await session.execute(select(Game).options(selectinload(Game.players)).where(Game.id == request.game_id))
    game = result.scalars().first()
    player = await session.get(Player, request.player_id)
    length_discard_pile = len(game.discard_pile)

    if not player:
        raise GameError("El jugador no existe", code=404)
    if not game.started:
        raise GameError("La partida no ha comenzado", code=400)
    if length_discard_pile <= 0:
        raise GameError("No hay descarte", code=404)

    print(f"DEBUG discard_pile: {game.discard_pile}")
    try:
        # si hay menos cartas de las pedidas simplemente muestra las disponibles
        if n_last > length_discard_pile:
            last_n_discarded_cards = list(game.discard_pile)
        # caso ideal
        else:
            last_n_discarded_cards = list(game.discard_pile[-n_last:])

        return LastDiscardedCardsResponse(
            player_id=request.player_id,
            game_id=request.game_id,
            last_discarded_cards_id=last_n_discarded_cards
        )
    except Exception as e:
        await session.rollback()
        raise GameError("Error al tomar las últimas n cartas del descarte", code=500) from e