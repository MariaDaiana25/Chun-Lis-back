from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand

import random
from app.services.exceptions import GameError
from app.utils.sqlalchemy_safe import safe_flag_modified
from app.schemas.secret_schema import RevealSecretRequest
from app.services.secret_logic import reveal_secret_logic

async def effect_point_your_suspicions(
    game: Game,
    player: Player,
    extra_data: dict[str, Any],
    session: AsyncSession
) -> dict[str, Any]:
    """Cuenta hasta 3, luego todos los jugadores deben señalar un 'sospechoso' (otro jugador), 
    el jugador mas votado debe revelar un secreto a eleccion"""
    
    players_id = []
    for p in game.players:
        if not p:
            raise GameError(f"Jugador {p} no encontrado en la partida", code=404)
        players_id.append(p.id)
    
    
    # Validar que este en fase de votacion
    votes = extra_data.get("votes", []) # dict con ids de jugadores votados ej: (3,3,1,2,3) o (1,2,3,4,5) o (1,2)
    if not votes:
        return {
            "phase": "voting",
            "message": "Todos los jugadores deben votar por un sospechoso (otro jugador)"
        }

    #Cargar jugadores
    if extra_data.get("phase") == "conclusion":
        suspect_count = {p: 0 for p in players_id}
        for vote in votes:
            if vote not in suspect_count:
                raise GameError(f"Voto inválido: jugador {vote}", code=400)
            suspect_count[vote] += 1

        count_sorted = sorted(suspect_count.items(), key=lambda kv: kv[1], reverse=True)
        suspect = count_sorted[0][0]
        if count_sorted[0][1] == count_sorted[1][1]:
            # Empate, se selecciona un jugador alazar entre los empatados
            tied_players = [pid for pid, cnt in count_sorted if cnt == count_sorted[0][1]]
            suspect = random.choice(tied_players)

        return {        
            "phase": "conclusion",
            "suspect": suspect,
            "message": f"El jugador {suspect} ha sido señalado como sospechoso."
        }
    
    if extra_data.get("phase") == "reveal_secret":
        suspect_id = extra_data.get("suspect_id")
        if not suspect_id:
            raise GameError("Debes especificar 'suspect_id' en extra_data", code=400)
        
        suspect_player = await session.get(Player, suspect_id)
        if not suspect_player or suspect_player.game_id != game.id:
            raise GameError("Jugador sospechoso no encontrado en la partida", code=404)
        
        secret_index = extra_data.get("secret_index")
        if secret_index is None or secret_index < 0 or secret_index >= len(game.secretos_por_jugador):
            raise GameError("Índice de secreto no válido", code=400)

        #Cargar la mano del sospechoso
        result = await session.execute(
            select(Hand).where(
                Hand.player_id == suspect_player.id,
                Hand.game_id == game.id
            )
        )
        hand = result.scalars().first()
        if not hand or secret_index >= len(hand.secrets):
            raise GameError("El jugador sospechoso no tiene ese secreto", code=404)
        # Delegar la lógica concreta de revelado al módulo centralizado
        req = RevealSecretRequest(player_id=suspect_id, game_id=game.id, secret_index=secret_index)
        resp = await reveal_secret_logic(req, session)

        return {
            "phase": "reveal_secret",
            "revealed_secret": resp.revealed_secret,
            "message": f"El jugador {suspect_id} ha revelado el secreto: {resp.revealed_secret}",
            "success": resp.success
        }