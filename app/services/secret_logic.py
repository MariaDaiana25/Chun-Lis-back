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

    # Validacion: debe venir secret O secret_index (no ambos, no ninguno)
    if (request.secret is None and request.secret_index is None) or \
       (request.secret is not None and request.secret_index is not None):
        raise GameError("Provide either 'secret' or 'secret_index', but not both")

    revealed_secret = None
    revealed_index = None
    player_key = str(request.player_id)
    
    # Inicializar estructuras si no existen
    game.secretos_por_jugador.setdefault(player_key, [])
    player.revealed_secret_indexes.setdefault(player_key, [])

    player_secrets = game.secretos_por_jugador.get(player_key, [])

    if request.secret_index is not None:
        # Revelar por �ndice
        idx = int(request.secret_index)
        if idx < 0 or idx >= len(player_secrets):
            raise GameError(f"Secret index {idx} out of range for player {request.player_id}")
        
        # Verificar que no est� ya revelado
        if idx in player.revealed_secret_indexes.get(player_key, []):
            raise GameError(f"Secret at index {idx} is already revealed")
        
        # NUEVO: Guardar el �ndice en lugar de mover el secreto
        revealed_secret = player_secrets[idx]
        revealed_index = idx
        player.revealed_secret_indexes[player_key].append(idx)
        
        safe_flag_modified(player, "revealed_secret_indexes")
    else:
        # Revelar por string - buscar el �ndice del secreto
        for idx, secret in enumerate(player_secrets):
            if secret == request.secret:
                # Verificar que no est� ya revelado
                if idx in player.revealed_secret_indexes.get(player_key, []):
                    raise GameError(f"Secret '{request.secret}' is already revealed")
                
                revealed_secret = secret
                revealed_index = idx
                player.revealed_secret_indexes[player_key].append(idx)
                break
        
        if revealed_secret is None:
            raise GameError(f"Secret '{request.secret}' not found for player {request.player_id}")
        
        safe_flag_modified(player, "revealed_secret_indexes")

    # Verificar que el jugador ha revelado todos sus secretos
    total_secrets = len(player_secrets)
    revealed_count = len(player.revealed_secret_indexes.get(player_key, []))
    
    if revealed_count >= total_secrets:
        player.is_in_social_disgrace = True
        await manager.broadcast(game.id, {"event": "social_disgrace", "player_name": player.name, "game_id": game.id, "message": "El jugador se encuentra en desgracia social"})
    
    # Verificar si se ha revelado secreto de asesino o complice
    if revealed_secret == MURDERER:
        # NO enviar el evento "secret_revealed" normal, solo el evento especial de asesino
        await manager.broadcast(game.id, {
            "event": "murderer_revealed",
            "player_id": request.player_id,
            "player_name": player.name,
            "game_id": game.id,
            "secret": revealed_secret,
            "secret_index": revealed_index,
            "message": f"¡El asesino {player.name} ha sido revelado!"
        })
        # El frontend debe llamar al endpoint /game/{game_id}/finish-game cuando esté listo
        await session.commit()
        return RevealSecretResponse(success=True, revealed_secret=revealed_secret)

    if revealed_secret in ACCOMPLICE_VARIANTS:
        player.forever_disgraced = True
        await manager.broadcast(game.id, {"event": "forever_social_disgrace", "player_name": player.name, "game_id": game.id, "message": "El complice permanecera en desgracia social"})
    
    await session.commit()

    # Broadcast a toda la mesa que se revele un secreto (solo para secretos NO asesinos)
    if revealed_secret:
        broadcast_data = {
            "event": "secret_revealed",
            "player_id": request.player_id,
            "player_name": player.name,
            "game_id": game.id,
            "secret": revealed_secret,
            "secret_index": revealed_index,
            "message": f"{player.name} ha revelado un secreto"
        }
        print(f" Broadcasting secret_revealed to game {game.id}: {broadcast_data}")
        await manager.broadcast(game.id, broadcast_data)

    return RevealSecretResponse(success=True, revealed_secret=revealed_secret)

async def hide_secret_logic(request: HideSecretRequest, session: AsyncSession) -> HideSecretResponse:
    result = await session.execute(select(Game).where(Game.id == request.game_id))
    game = result.scalars().first()
    player = await session.get(Player, request.player_id)

    if game is None:
        raise GameError(f"Game {request.game_id} not found")
    if player is None:
        raise GameError(f"Player {request.player_id} not found")
    if request.secret is None:
        raise GameError("Secret not found")
    
    player_key = str(request.player_id)
    player_secrets = game.secretos_por_jugador.get(player_key, [])
    revealed_indexes = player.revealed_secret_indexes.get(player_key, [])
    
    # Buscar el �ndice del secreto a ocultar
    secret_index = None
    for idx, secret in enumerate(player_secrets):
        if secret == request.secret and idx in revealed_indexes:
            secret_index = idx
            break
    
    if secret_index is None:
        raise GameError(f"Secret {request.secret} not found or not revealed by player {request.player_id}")
    
    # No se permite ocultar secretos especiales
    if request.secret in (ACCOMPLICE, ACCOMPLICE_ALT, MURDERER):
        raise GameError(f"Secret {request.secret} cannot be hidden once revealed")
    
    try:
        # NUEVO: Remover el �ndice de la lista de revelados
        player.revealed_secret_indexes[player_key].remove(secret_index)
        safe_flag_modified(player, "revealed_secret_indexes")

        if player.is_in_social_disgrace:
            player.is_in_social_disgrace = False
            await manager.broadcast(game.id, {"event": "removed_social_disgrace", "player_name": player.name, "game_id": game.id, "message": "El jugador ya no se encuentra en desgracia social"})
        
        await session.commit()
        return HideSecretResponse(hidden_secret=request.secret, success=True)
    except ValueError:
        raise GameError(f"Secret {request.secret} could not be hidden for player {request.player_id}")

async def steal_secret_logic(request: StealSecretRequest, session: AsyncSession) -> StealSecretResponse:
    result = await session.execute(select(Game).where(Game.id == request.game_id))
    game = result.scalars().first()
    origin_player = await session.get(Player, request.origin_player)
    destination_player = await session.get(Player, request.destination_player)

    if game is None or origin_player is None or destination_player is None or request.secret is None:
        raise GameError("Bad request")

    origin_key = str(request.origin_player)
    dest_key = str(request.destination_player)
    
    dest_secrets = game.secretos_por_jugador.get(dest_key, [])
    secret_stolen = None
    stolen_index = None

    try:
        # Buscar el secreto a robar
        for idx, secret in enumerate(dest_secrets):
            if secret == request.secret:
                # Verificar que no est� revelado (no se pueden robar secretos revelados)
                dest_revealed_indexes = destination_player.revealed_secret_indexes.get(dest_key, [])
                if idx in dest_revealed_indexes:
                    raise GameError(f"Cannot steal revealed secret")
                
                secret_stolen = secret
                stolen_index = idx
                break

        if secret_stolen is None:
            raise GameError(f"Secret {request.secret} not found for player {request.destination_player}")
        
        # NUEVO: Remover el secreto de la posici�n del jugador destino
        dest_secrets.pop(stolen_index)
        
        # Actualizar los �ndices revelados del jugador destino (restar 1 a �ndices mayores)
        dest_revealed_indexes = destination_player.revealed_secret_indexes.get(dest_key, [])
        updated_revealed = []
        for idx in dest_revealed_indexes:
            if idx < stolen_index:
                updated_revealed.append(idx)
            elif idx > stolen_index:
                updated_revealed.append(idx - 1)
            # Si idx == stolen_index, no agregamos (el secreto robado estaba revelado, caso raro)
        
        destination_player.revealed_secret_indexes[dest_key] = updated_revealed
        
        # Agregar el secreto al jugador origen
        game.secretos_por_jugador.setdefault(origin_key, []).append(secret_stolen)
        
        safe_flag_modified(game, "secretos_por_jugador")
        safe_flag_modified(destination_player, "revealed_secret_indexes")

        # Verificar desgracia social
        if len(dest_secrets) == 0:
            destination_player.is_in_social_disgrace = True
            await manager.broadcast(game.id, {"event": "social_disgrace", "player_name": destination_player.name, "game_id": game.id, "message": "El jugador se encuentra en desgracia social"})
        
        await session.commit()
    except Exception as e:
        raise GameError(f"Server Error: {str(e)}")

    return StealSecretResponse(stolen_secret=secret_stolen, success=True)
