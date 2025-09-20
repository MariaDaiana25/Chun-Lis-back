import asyncio
from app.db.database import engine, Base
from app.models.game import Game, Player
from app.models.hand import Base as Hand

async def create_tables():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

if __name__ == "__main__":
    asyncio.run(create_tables())