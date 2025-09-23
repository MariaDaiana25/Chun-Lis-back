# pylint: disable=missing-function-docstring

from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.routers import game
from app.models.game import Base
from app.db.database import engine
from fastapi.middleware.cors import CORSMiddleware

from app.routers.game import router as create_game_router  # si lo pusiste en otro archivo

@asynccontextmanager

# Define la aplicación FastAPI con el ciclo de vida para crear las tablas al iniciar

async def lifespan(_app: FastAPI):
    # Código de inicio
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield

app = FastAPI(lifespan=lifespan)

# Registrar los endpoints
# Agrupa todas las rutas de 'game' bajo /game y en Swagger UI
app.include_router(game.router, prefix="/game", tags=["game"])
app.include_router(game.router, prefix="/hand", tags=["hand"])


# Habilitar CORS para el frontend en localhost:(a definir)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],#-Se pueden agregar mas URLs
    allow_credentials=True,                 #-en caso de ser necesario
    allow_methods=["*"], #permite todos los metodos GET POST, etc
    allow_headers=["*"], #permite todos los headers en las reuquests
)

app.include_router(create_game_router, prefix="/game", tags=["game"])

