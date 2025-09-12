# punto de entrada

from fastapi import FastAPI
from app.routers import partidas, ws

#Instancia de la aplicacion el nombre podria cambiarse despues
app = FastAPI(title="Death on the Cards", version="0.1")

#Aca inserto las rutas definidas en router partidas
app.include_router(partidas.router)

#Idem pero para ws
app.include_router(ws.router)

@app.get("/health")
def health():
    return {"status": "ok"}

