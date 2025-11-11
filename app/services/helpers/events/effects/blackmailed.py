import pdb
from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand

from app.services.exceptions import GameError
from app.utils.sqlalchemy_safe import safe_flag_modified

async def effect_blackmailed(
    game: Game,
    player: Player,
    secret_index: int | None,
    session: AsyncSession
):
    """Si has recivido esta carta de otro jugador 
    debes mostrarle uno de tus secretos, luego el secreto permanecera oculto"""

    if secret_index is None:
        return {
            "phase": "selection",
            "message": "Debes seleccionar un secreto para mostrar al jugador que te ha chantajeado"
        }

    secretos = game.secretos_por_jugador.get(player.id, [])
    if secret_index < 0 or secret_index >= len(secretos):
        raise GameError("Índice de secreto no válido", code=400)

    secret = secretos[secret_index]

    # Marcar el secreto como revelado al jugador chantajista
    chantajista_id = getattr(player, 'id', None)

    safe_flag_modified(game, 'secrets_revealed')

    return {
        "phase": "conclusion",
        "message": f"Has revelado tu secreto al jugador {chantajista_id}",
        "secret": secret
    }