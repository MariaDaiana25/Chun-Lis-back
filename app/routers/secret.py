from fastapi import APIRouter, status, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.schemas.secret_schema import HideSecretRequest, HideSecretResponse, RevealSecretRequest, RevealSecretResponse, StealSecretRequest, StealSecretResponse
from app.db.database import get_session
from app.services.secret_logic import hide_secret_logic, reveal_secret_logic, steal_secret_logic

router = APIRouter()

@router.post("/game/{game_id}/secrets/reveal", response_model = RevealSecretResponse, status_code=status.HTTP_200_OK)
async def reveal_secret(request: RevealSecretRequest, session: AsyncSession = Depends(get_session)):
    return await reveal_secret_logic(request, session)

@router.post("/game/{game_id}/secrets/hide", response_model=HideSecretResponse, status_code=status.HTTP_200_OK)
async def hide_secret(request: HideSecretRequest, session: AsyncSession = Depends(get_session)):
    return await hide_secret_logic(request, session)

@router.post("/game/{game_id}/secrets/steal", response_model=StealSecretResponse, status_code=status.HTTP_200_OK)
async def steal_secret(request: StealSecretRequest, session: AsyncSession = Depends(get_session)):
    return await steal_secret_logic(request, session)