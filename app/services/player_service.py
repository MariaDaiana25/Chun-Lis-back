from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.services.exceptions import GameError
from app.models.player_model import Player
from app.models.game_model import Game
from app.schemas.schemas import PlayerCreate, PlayerResponse, ActiveGameRequest, ActiveGameResponse, ActiveGameInfo

async def register_player(player: PlayerCreate, session: AsyncSession) -> PlayerResponse:
    # Check if name already exists
    result = await session.execute(select(Player).where(Player.name == player.name))
    if result.scalars().first():
        raise GameError("Nombre ya registrado", code=400)

    new_player = Player(
        name=player.name,
        birthdate=player.birthdate,
        avatar=player.avatar
    )
    session.add(new_player)
    await session.commit()
    await session.refresh(new_player)
    
    # Debug: verificar que el ID se asignó correctamente
    print(f"DEBUG: Player creado con ID: {new_player.id}")
    
    if new_player.id is None:
        raise GameError("Error: no se pudo asignar ID al jugador", code=500)
    
    return PlayerResponse(
        id=new_player.id,
        name=new_player.name,
        birthdate=new_player.birthdate,
        avatar=new_player.avatar
    )
    
async def list_active_games_logic (request: ActiveGameRequest, session: AsyncSession) -> ActiveGameResponse:
    player = await session.get(Player, request.player_id)
    if not player:
        raise GameError("Jugador con ID {player_id} no encontrado", code=404)
    
    if str(player.id) != str(request.player_id):
        raise GameError("Jugador con ID {request.player_id} no coincide con el solicitado", code=403)

    result = await session.execute(select(Game))
    games = result.scalars().all()
    
    active_games = []
    for game in games:
        player_ids = [plyr.id for plyr in game.players] if game.players else []
        
        if game.finished:
            raise GameError("El jugador con ID {player_id} continúa unido a una partida finalizada", code=503)
        if game.started:
            try:
                current_turn = game.turn_order[game.current_turn_index]
            except (IndexError, TypeError):
                current_turn = "desconocido"

        active_games.append(
            ActiveGameInfo(
                game_id=game.id,
                status=game.started,
                num_players=len(player_ids),
                actual_player_turn=current_turn,
            )
        )

    return ActiveGameResponse(player_id=player.id, active_games=active_games)
