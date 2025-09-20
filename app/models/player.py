from sqlalchemy import Column, String, Integer, Date, Text
from app.db.database import Base

class Player(Base):
    __tablename__ = "players"
    id = Column(Integer, primary_key=True, autoincrement=True)
    nombre = Column(String(100), nullable=False)
    fecha_nacimiento = Column(Date, nullable=False)
    avatar = Column(Text, nullable=True)
