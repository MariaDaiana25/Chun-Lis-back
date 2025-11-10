from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.game_model import Game
from app.models.player_model import Player
from app.services.exceptions import GameError
from app.utils.sqlalchemy_safe import safe_flag_modified
from app.schemas.secret_schema import RevealSecretRequest
from app.services.secret_logic import reveal_secret_logic
from app.utils.websockets_manager import manager

async def effect_point_your_suspicions(
    game: Game,
    player: Player,
    extra_data: dict[str, Any],
    session: AsyncSession
) -> dict[str, Any]:
    """Todos los jugadores votan por quien consideran sospechoso.
    El jugador con más votos debe revelar un secreto.
    Si hay empate, el jugador que jugó la carta elige quien debe revelar.
    
    Patrón DEAD CARD FOLLY:
    - FASE 1: Jugador activo inicia votación -> broadcast voting_started
    - FASE 2: Cada jugador envía su voto individualmente -> se acumulan
    - FASE 3: Cuando todos votaron -> determinar sospechoso -> broadcast completed
    """
    
    # Obtener lista de jugadores con nombres
    players_id = []
    players_dict = {}  # {player_id: player_name}
    gp = game.__dict__.get('players')
    if gp is None:
        result = await session.execute(select(Player).where(Player.game_id == game.id))
        gp = result.scalars().all()
    
    for p in gp:
        pid = p['id'] if isinstance(p, dict) else getattr(p, 'id', None)
        pname = p['name'] if isinstance(p, dict) else getattr(p, 'name', f'Jugador {pid}')
        if pid is not None:
            players_id.append(pid)
            players_dict[pid] = pname
    
    # FASE 1: Iniciar votación (solo cuando no hay voted_player_id ni secret_index)
    if "voted_player_id" not in extra_data and "secret_index" not in extra_data:
        print(f"[POINT YOUR SUSPICIONS] FASE 1: Inicializando votación")
        
        # Inicializar estado
        game.point_your_suspicions_state = {
            "votes": {},
            "total_players": len(players_id),
            "card_player_id": player.id
        }
        safe_flag_modified(game, "point_your_suspicions_state")
        await session.commit()
        
        # BROADCAST DIRECTO como Dead Card Folly
        await manager.broadcast(str(game.id), {
            "event": "point_your_suspicions_voting_started",
            "player_name": player.name,
            "card_player_id": player.id,
            "available_players": players_id,
            "message": "Todos deben votar por quien consideran sospechoso"
        })
        
        return {
            "phase": "voting",
            "message": "Todos los jugadores deben votar por quien consideran sospechoso"
        }
    
    # FASE 2: Jugadores envían sus votos individuales
    if "voted_player_id" in extra_data and "secret_index" not in extra_data:
        # Cargar estado actual
        state = getattr(game, 'point_your_suspicions_state', None)
        
        if not state:
            raise GameError("Estado de votación no encontrado", code=500)
        
        vote_selections = state.get("votes", {})
        
        # Agregar el voto de este jugador
        voted_player_id = extra_data.get("voted_player_id")
        vote_selections[str(player.id)] = int(voted_player_id)
        
        state["votes"] = vote_selections
        game.point_your_suspicions_state = state
        safe_flag_modified(game, "point_your_suspicions_state")
        await session.commit()
        
        print(f"[POINT YOUR SUSPICIONS] Voto agregado. {player.id} votó por {voted_player_id}")
        print(f"[POINT YOUR SUSPICIONS] Progreso: {len(vote_selections)}/{state.get('total_players')}")
        
        # Verificar si todos han votado
        total_players = state.get("total_players", len(players_id))
        if len(vote_selections) >= total_players:
            print(f"[POINT YOUR SUSPICIONS] ¡Todos votaron! Procesando...")
            
            # Contar votos
            from collections import Counter
            suspect_count = Counter(vote_selections.values())
            
            # Determinar sospechoso(s) con más votos
            if suspect_count:
                max_votes = max(suspect_count.values())
                suspects = [pid for pid, count in suspect_count.items() if count == max_votes]
                
                # Si hay empate, seleccionar UNO AL AZAR automáticamente
                if len(suspects) > 1:
                    import random
                    suspect_id = int(random.choice(suspects))
                    print(f"[POINT YOUR SUSPICIONS] EMPATE: {suspects} - Elegido al azar: {suspect_id}")
                else:
                    suspect_id = int(suspects[0])
                    print(f"[POINT YOUR SUSPICIONS] Sospechoso: {suspect_id}")
            else:
                raise GameError("No hay votos válidos", code=400)
            
            # Obtener nombre del sospechoso
            suspect_name = players_dict.get(suspect_id, f"Jugador {suspect_id}")
            
            # Guardar sospechoso y limpiar votos
            state["suspect_id"] = suspect_id
            state["votes"] = {}
            game.point_your_suspicions_state = state
            safe_flag_modified(game, "point_your_suspicions_state")
            await session.commit()
            
            # BROADCAST DIRECTO como Dead Card Folly - votación completada
            await manager.broadcast(str(game.id), {
                "event": "point_your_suspicions_completed",
                "suspect_id": suspect_id,
                "suspect_name": suspect_name,
                "message": f"{suspect_name} debe revelar un secreto"
            })
            
            return {
                "phase": "reveal_secret",
                "suspect_id": suspect_id,
                "message": f"{suspect_name} debe revelar un secreto"
            }
        else:
            # Aún faltan jugadores
            return {
                "phase": "waiting_for_votes",
                "players_voted": len(vote_selections),
                "total_players": total_players,
                "message": f"Esperando votos ({len(vote_selections)}/{total_players})"
            }
    
    # FASE 3: Revelación de secreto (el tiebreaker ahora es automático)
    if "secret_index" in extra_data:
        state = getattr(game, 'point_your_suspicions_state', None)
        
        if not state:
            raise GameError("Estado de votación no encontrado", code=500)
        
        suspect_id = state.get("suspect_id")
        
        if not suspect_id:
            raise GameError("No se ha determinado el sospechoso", code=400)
        
        # Verificar que el jugador actual sea el sospechoso
        if player.id != suspect_id:
            raise GameError("Solo el sospechoso puede revelar un secreto", code=403)
        
        secret_index = int(extra_data.get("secret_index"))
        
        print(f"[POINT YOUR SUSPICIONS] Sospechoso {suspect_id} revelando secreto {secret_index}")
        
        # Usar la lógica existente de revelación de secretos
        reveal_request = RevealSecretRequest(
            target_player_id=suspect_id,
            secret_index=secret_index
        )
        
        try:
            result = await reveal_secret_logic(
                game_id=game.id,
                revealer_player=player,
                reveal_request=reveal_request,
                session=session
            )
            
            # Limpiar estado
            game.point_your_suspicions_state = {}
            safe_flag_modified(game, "point_your_suspicions_state")
            await session.commit()
            
            return {
                "phase": "completed",
                "message": "Secreto revelado",
                "revealed_secret": result.get("revealed_secret")
            }
        except Exception as e:
            print(f"[POINT YOUR SUSPICIONS] Error al revelar secreto: {e}")
            raise GameError(f"Error al revelar secreto: {str(e)}", code=500)
    
    # Si llegamos aquí, algo salió mal
    raise GameError("Estado de Point your Suspicions inválido", code=400)
