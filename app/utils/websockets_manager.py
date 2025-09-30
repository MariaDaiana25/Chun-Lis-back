# pylint: disable=missing-function-docstring

from typing import Dict, List
from fastapi import WebSocket

class ConnectionManager:
    def __init__(self):
        # Guardamos lista de websockets por game_id
        self.active_connections: Dict[str, List[WebSocket]] = {}
        self.players: Dict[str, List[str]] = {}

    async def connect(self, game_id: str, websocket: WebSocket, player_name: str):
        await websocket.accept()
        if game_id not in self.active_connections:
            self.active_connections[game_id] = []
        if game_id not in self.players:
            self.players[game_id] = []

        self.active_connections[game_id].append(websocket)
        # Evitar duplicados de nombre
        if player_name not in self.players[game_id]:
            self.players[game_id].append(player_name)

        await self.broadcast(game_id, {
            "event": "player_joined",
            "players": self.players[game_id],
            "count": len(self.players[game_id]),
            "host": self.players[game_id][0] if self.players[game_id] else None
        })

    def disconnect(self, game_id: str, websocket: WebSocket):
        if game_id in self.active_connections:
            try:
                self.active_connections[game_id].remove(websocket)
            except ValueError:
                pass
        # Eliminar el nombre del jugador asociado a este websocket
        if game_id in self.players:
            # Si hay más websockets abiertos para el mismo jugador, no eliminar el nombre
            # Si no, eliminar el nombre
            # (esto requiere que el frontend no abra múltiples conexiones con el mismo nombre)
            if not self.active_connections[game_id]:
                del self.active_connections[game_id]
                self.players.pop(game_id, None)

    async def send_personal_message(self, message: dict, websocket: WebSocket):
        await websocket.send_json(message)

    async def broadcast(self, game_id: str, message: dict):
        if game_id in self.active_connections:
            to_remove = []
            for connection in self.active_connections[game_id]:
                try:
                    await connection.send_json(message)
                except Exception as e:
                    # Si la conexión está cerrada, la marcamos para eliminar
                    to_remove.append(connection)
            # Eliminar conexiones cerradas
            for conn in to_remove:
                try:
                    self.active_connections[game_id].remove(conn)
                except ValueError:
                    pass

manager = ConnectionManager()