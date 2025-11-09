from fastapi import APIRouter, status, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.schemas.schemas import (PlayerCreate, PlayerResponse, PlayerSchema,
                                ActiveGameRequest, ActiveGameInfo, ActiveGameResponse)
from app.db.database import get_session, get_async_session
from app.services.player_service import register_player
from app.models.player_model import Player
from typing import List
from app.services.exceptions import GameError
from app.services.player_service import list_active_games_logic

router = APIRouter()


@router.post("/register", response_model=PlayerResponse, status_code=status.HTTP_201_CREATED)
async def create_player(player: PlayerCreate, session: AsyncSession = Depends(get_session)):
    return await register_player(player, session)

# Nuevo endpoint: listar todos los jugadores
@router.get("/players", response_model=List[PlayerSchema])
async def list_all_players(session: AsyncSession = Depends(get_async_session)):
    result = await session.execute(select(Player))
    players = result.scalars().all()
    return players

# Nuevo endpoint: listar jugadores por partida
@router.get("/game/{game_id}/players")
async def list_players_by_game(game_id: str, session: AsyncSession = Depends(get_async_session)):
    from app.models.game_model import Game
    
    # Obtener el juego
    game_result = await session.execute(select(Game).where(Game.id == game_id))
    game = game_result.scalars().first()
    
    # Obtener jugadores
    result = await session.execute(select(Player).where(Player.game_id == game_id))
    players = result.scalars().all()
    
    # Enriquecer con informaci�n de secretos
    players_with_secrets = []
    for player in players:
        player_key = str(player.id)
        
        # NUEVO: Obtener todos los secretos del jugador (en sus posiciones originales)
        all_secrets = game.secretos_por_jugador.get(player_key, []) if game and game.secretos_por_jugador else []
        
        # NUEVO: Obtener índices de secretos revelados
        # revealed_secret_indexes es un dict {player_id: [indexes]}, así que usamos player_key
        # Si player.revealed_secret_indexes es None o no existe, usar dict vacío
        revealed_indexes_dict = player.revealed_secret_indexes if (hasattr(player, 'revealed_secret_indexes') and player.revealed_secret_indexes) else {}
        revealed_indexes = revealed_indexes_dict.get(player_key, [])
        
        # DEBUG: Log para verificar que los índices revelados se están leyendo correctamente
        if revealed_indexes:
            print(f"🔍 Player {player.name} (ID: {player_key}) tiene secretos revelados en índices: {revealed_indexes}")
        
        # Construir array de secretos manteniendo las posiciones originales
        secrets = []
        for idx, secret in enumerate(all_secrets):
            is_revealed = idx in revealed_indexes
            secrets.append({
                "type": secret,
                "value": secret,
                "revealed": is_revealed,
                "is_revealed": is_revealed,
                "visible": is_revealed,
                "status": "revealed" if is_revealed else "hidden"
            })
        
        # Total de secretos
        total_secrets = len(all_secrets)
        
        # Crear diccionario con todos los campos del jugador
        player_dict = {
            "id": player.id,
            "name": player.name,
            "birthdate": player.birthdate.isoformat() if player.birthdate else None,
            "avatar": player.avatar,
            "game_id": player.game_id,
            "is_host": player.is_host if hasattr(player, 'is_host') else False,
            "is_in_social_disgrace": player.is_in_social_disgrace if hasattr(player, 'is_in_social_disgrace') else False,
            "forever_disgraced": player.forever_disgraced if hasattr(player, 'forever_disgraced') else False,
            "secrets": secrets,
            "secretsCount": total_secrets
        }
        
        players_with_secrets.append(player_dict)
    
    return players_with_secrets


@router.get("/{player_id}/games/active", status_code=status.HTTP_200_OK)
async def list_active_games(player_id: int, session: AsyncSession = Depends(get_session)):

    try:
        request = ActiveGameRequest(player_id=player_id)
        return await list_active_games_logic(request, session)
    except GameError as e:
        raise HTTPException(status_code=e.code, detail=str(e))
