from fastapi.responses import JSONResponse
# pylint: disable=missing-function-docstring

from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from app.services.exceptions import GameError
from app.routers import game
from app.routers import hand
from app.routers import player
from app.routers import card
from app.routers import secret
from app.routers import event
from app.models.game_model import Base
from app.db.database import engine
from fastapi.middleware.cors import CORSMiddleware
from fastapi import Request, Response
import traceback
import json

#from app.routers.game import router as create_game_router  # si lo pusiste en otro archivo

@asynccontextmanager

# Define la aplicación FastAPI con el ciclo de vida para crear las tablas al iniciar

async def lifespan(_app: FastAPI):
    # Código de inicio
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield

app = FastAPI(lifespan=lifespan)

# Handler global para GameError
@app.exception_handler(GameError)
async def game_error_handler(request: Request, exc: GameError):
    return JSONResponse(
        status_code=exc.code if hasattr(exc, 'code') else 400,
        content={"detail": str(exc)}
    )

# Endpoint raíz para evitar 404
@app.get("/")
async def root():
    return {"message": "API Chun-Lis-back funcionando"}

@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return Response(content="", media_type="image/x-icon")


app.add_middleware(
   CORSMiddleware,
   allow_origins=[
       "http://127.0.0.1:8000",
       "http://localhost:5173",
       "*"
   ],          # Orígenes permitidos
   allow_credentials=True,
   allow_methods=["*"],            # Permitir todos los métodos (GET, POST, OPTIONS, etc.)
   allow_headers=["*"],            # Permitir todos los headers
)

# Registrar los endpoints
# Agrupa todas las rutas de 'game' bajo /game y en Swagger UI

app.include_router(player.router, prefix="/player", tags=["Player"])

app.include_router(game.router, prefix="/game", tags=["Game"])

#app.include_router(create_game_router, prefix="/game", tags=["game"])

app.include_router(hand.router, prefix="/game", tags=["Hands"])

app.include_router(card.router, prefix="/game", tags=["Cards"])

app.include_router(secret.router, tags=["Secret"])

app.include_router(event.router, prefix="/game", tags=["Events"])

@app.get("/health")
async def health():
    return {"status": "ok", "message": "Servidor funcionando correctamente"}

@app.get("/ws-info")
async def websocket_info():
    return {"message": "WebSocket endpoint: /game/ws/{game_id}?name={player_name}"}

