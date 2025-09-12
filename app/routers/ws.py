#Logica de websocket
from fastapi import APIRouter, WebSocket

router = APIRouter()

@router.websocket("/ws/partida/{partida_id}")
async def websocket_partida(ws: WebSocket, partida_id: int):
    await ws.accept()
    try:
        while True:
            data = await ws.receive_text()
            # procesar mensaje
            await ws.send_text(f"Mensaje recibido: {data}")
    except WebSocketDisconnect:
        #Aca va limpiar la conexion
        pass

        
