from fastapi import APIRouter, Depends, Request, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.database import get_session
from app.services.hand_service import obtener_mano_con_validaciones
from app.schemas.hand_schema import HandResponse

router = APIRouter(prefix="/{game_id}/players/{player_id}/cards",
                   tags=["hands"])


# Simulación de autenticación
async def get_current_user_id(request: Request) -> int:
    user_id = request.headers.get("X-Player-Id")
    if user_id is None:
        raise HTTPException(status_code=400, detail="X-Player-Id header is required")
    return int(user_id)

async def get_is_admin(request: Request) -> bool:
    admin = request.headers.get("X-Is-Admin", "false")
    return admin.lower() == "true"

@router.get("/", response_model=HandResponse)


async def obtener_mano_endpoint(game_id: str, player_id: int,
                                current_id: int = Depends(get_current_user_id),
                                is_admin: bool = Depends(get_is_admin),
                        session: AsyncSession = Depends(get_session)):
    
    cards = await obtener_mano_con_validaciones(
        session,
        game_id,
        player_id,
        current_id,
        is_admin
    )
    return HandResponse(player_id=player_id, cards=cards)