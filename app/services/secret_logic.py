from typing import MutableSet
from sqlalchemy import Column
from sqlalchemy.ext.mutable import MutableList, MutableDict

from app.services.exceptions import GameError

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.utils.websockets_manager import manager

from app.models.game_model import Game
from app.models.player_model import Player

from app.schemas.secret_schema import RevealSecretRequest, RevealSecretResponse
from app.services.game_service import finish_game_logic

async def reveal_secret_logic(request: RevealSecretRequest, session: AsyncSession) -> RevealSecretResponse:
    result = await session.execute(select(Game).where(Game.id == request.game_id))
    game = result.scalars().first()
    player = await session.get(Player, request.player_id)

    if game is None:
        raise GameError(f"Game {request.game_id} not found")
    if player is None:
        raise GameError(f"Player {request.player_id} not found")

    revealed_secret = None
    player_key = str(request.player_id)
    game.secretos_por_jugador.setdefault(player_key, [])
    player.revealed_secrets.setdefault(player_key, [])

    for secret in list(game.secretos_por_jugador.get(player_key, [])):
        if secret == request.secret:
            game.secretos_por_jugador[player_key].remove(secret)
            player.revealed_secrets[player_key].append(secret)
            revealed_secret = secret
            print(f"Player {request.player_id} revealed secret: {revealed_secret}")
            break
    # Verificar que el jugador ha revelado todos sus secretos
    if not game.secretos_por_jugador.get(str(request.player_id)):
        player.is_in_social_disgrace = True
        await manager.broadcast(player.id, {"event": "social_disgrace", 
                                            "player_name": player.name,
                                            "game_id": game.id,
                                            "message": "El jugador se encuentra en desgracia social"})
    
    #Verificar si se ha revelado secreto de asesino o complice
    if revealed_secret == "You're the Murderer!!":
        await finish_game_logic(game, player, session)

    if revealed_secret == "You're the Accomplice!!":
        player.forever_disgraced = True
        #Voy a mandar un msj x WS para que el front le quede claro que el jugador está en desgracia social
        await manager.broadcast(player.id, {"event": "forever_social_disgrace", 
                                            "player_name": player.name,
                                            "game_id": game.id,
                                            "message": "El complice permanecera en desgracia social"})
    
    await session.commit()

    return RevealSecretResponse(success=True, revealed_secret=revealed_secret)
