from typing import MutableSet
from sqlalchemy import Column
from sqlalchemy.ext.mutable import MutableList, MutableDict

from app.services.exceptions import GameError

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.utils.websockets_manager import manager
from app.utils.sqlalchemy_safe import safe_flag_modified

from app.models.game_model import Game
from app.models.player_model import Player

from app.schemas.secret_schema import HideSecretRequest, HideSecretResponse, RevealSecretRequest, RevealSecretResponse, StealSecretRequest, StealSecretResponse
from app.services.game_service import finish_game_logic

ACCOMPLICE = "You're the Accomplice!"
ACCOMPLICE_ALT = "You're the Accomplice!!"
ACCOMPLICE_VARIANTS = (ACCOMPLICE, ACCOMPLICE_ALT)
MURDERER = "You're the Murderer!!"

async def reveal_secret_logic(request: RevealSecretRequest, session: AsyncSession) -> RevealSecretResponse:
    result = await session.execute(select(Game).where(Game.id == request.game_id))
    game = result.scalars().first()
    player = await session.get(Player, request.player_id)

    if game is None:
        raise GameError(f"Game {request.game_id} not found")
    if player is None:
        raise GameError(f"Player {request.player_id} not found")

    # Validación: debe venir secret O secret_index (no ambos, no ninguno)
    if (request.secret is None and request.secret_index is None) or \
       (request.secret is not None and request.secret_index is not None):
        raise GameError("Provide either 'secret' or 'secret_index', but not both")

    revealed_secret = None
    player_key = str(request.player_id)
    game.secretos_por_jugador.setdefault(player_key, [])
    player.revealed_secrets.setdefault(player_key, [])

    player_secrets = game.secretos_por_jugador.get(player_key, [])

    if request.secret_index is not None:
        # Revelar por índice
        idx = int(request.secret_index)
        if idx < 0 or idx >= len(player_secrets):
            raise GameError(f"Secret index {idx} out of range for player {request.player_id}")
        revealed_secret = player_secrets.pop(idx)
        player.revealed_secrets[player_key].append(revealed_secret)
        safe_flag_modified(game, "secretos_por_jugador")
        safe_flag_modified(player, "revealed_secrets")
    else:
        # Revelar por string (lógica original)
        for secret in list(player_secrets):
            if secret == request.secret:
                player_secrets.remove(secret)
                player.revealed_secrets[player_key].append(secret)
                revealed_secret = secret
                break
        safe_flag_modified(game, "secretos_por_jugador")
        safe_flag_modified(player, "revealed_secrets")
    
    # Verificar que el jugador ha revelado todos sus secretos
    if not game.secretos_por_jugador.get(str(request.player_id)):
        player.is_in_social_disgrace = True
        await manager.broadcast(player.id, {"event": "social_disgrace", 
                                            "player_name": player.name,
                                            "game_id": game.id,
                                            "message": "El jugador se encuentra en desgracia social"})
    
    # Verificar si se ha revelado secreto de asesino o complice
    if revealed_secret == MURDERER:
        await finish_game_logic(game.id, session)

    if revealed_secret in ACCOMPLICE_VARIANTS:
        player.forever_disgraced = True
        # Voy a mandar un msj x WS para que el front le quede claro que el jugador está en desgracia social
        await manager.broadcast(player.id, {"event": "forever_social_disgrace", 
                                            "player_name": player.name,
                                            "game_id": game.id,
                                            "message": "El complice permanecera en desgracia social"})
    
    await session.commit()

    return RevealSecretResponse(success=True, revealed_secret=revealed_secret)

async def hide_secret_logic(request: HideSecretRequest, session: AsyncSession)->HideSecretResponse:
    result = await session.execute(select(Game).where(Game.id == request.game_id))
    game = result.scalars().first()

    player = await session.get(Player, request.player_id)

    if game is None:
        raise GameError(f"Game {request.game_id} not found")
    if player is None:
        raise GameError(f"Player {request.player_id} not found")
    if request.secret is None:
        raise GameError("Secret not found")
    if request.secret not in player.revealed_secrets.get(str(request.player_id), []):
        raise GameError(f"Secret {request.secret} not revealed by player {request.player_id}")

    player_game_secrets = game.secretos_por_jugador.get(str(request.player_id), [])
    if player_game_secrets and request.secret not in player_game_secrets:
        raise GameError(f"Secret {request.secret} not revealed by player {request.player_id}")

    # No se permite ocultar secretos especiales (acepta variantes del complice por los"!")
    if request.secret in (ACCOMPLICE, ACCOMPLICE_ALT, MURDERER):
        raise GameError(f"Secret {request.secret} cannot be hidden once revealed")
    try:
        player.revealed_secrets[str(request.player_id)].remove(request.secret)
        game.secretos_por_jugador.setdefault(str(request.player_id), []).append(request.secret)
        safe_flag_modified(player, "revealed_secrets")
        safe_flag_modified(game, "secretos_por_jugador")

        if player.is_in_social_disgrace:
            player.is_in_social_disgrace = False
            await manager.broadcast(player.id, {"event": "removed_social_disgrace", 
                                                "player_name": player.name,
                                                "game_id": game.id,
                                                "message": "El jugador ya no se encuentra en desgracia social"})
        
        await session.commit()
        return HideSecretResponse(hidden_secret=request.secret, success=True)
    except ValueError:
        raise GameError(f"Secret {request.secret} could not be hidden for player {request.player_id}")
    
async def steal_secret_logic(request: StealSecretRequest, session: AsyncSession) -> StealSecretResponse:
    result = await session.execute(select(Game).where(Game.id == request.game_id))
    game = result.scalars().first()
    origin_player = await session.get(Player, request.origin_player)
    destination_player = await session.get(Player, request.destination_player)
    players = (origin_player, destination_player)

    player_key = str(request.destination_player)
    secret_stolen = None

    if game is None or origin_player is None or destination_player is None or request.secret is None:
        raise GameError("Bad request")

    try:
        for secret in list(game.secretos_por_jugador.get(player_key, [])):
            if secret == request.secret:
                game.secretos_por_jugador[player_key].remove(secret)
                secret_stolen = secret
                break

        if secret_stolen is None:
            raise GameError(f"Secret {request.secret} not found for player {request.destination_player}")

        game.secretos_por_jugador.setdefault(str(request.origin_player), []).append(secret_stolen)
        safe_flag_modified(game, "secretos_por_jugador")

        if not game.secretos_por_jugador.get(str(request.destination_player)):
            destination_player.is_in_social_disgrace = True
            await manager.broadcast(destination_player.id, {"event": "social_disgrace", 
                                                "player_name": destination_player.name,
                                                "game_id": game.id,
                                                "message": "El jugador se encuentra en desgracia social"})
        await session.commit()
    except Exception:
        raise GameError(f"Server Error")

    return StealSecretResponse(stolen_secret=secret_stolen, success=True)








