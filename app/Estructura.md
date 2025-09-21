# Estructura del Proyecto FastAPI - Juego Multijugador


app/
├── db/
│ └── database.py              # Configuración de la base de datos y sesión
│
├── models/
│ └── game.py                  # Modelos de SQLAlchemy (Game, Player)
│
├── schemas/
│ └── schemas.py               # Modelos de Pydantic (JoinGameRequest, GameStateResponse)
│
├── routers/
│ └── game.py                  # Rutas/Endpoints (join-game, WebSocket)
│
├── services/
│ └── game_service.py          # Lógica de negocio relacionada a partidas
│
├── utils/
│ └── websockets_manager.py    # Manejo de conexiones WebSocket
│
└── main.py                    # Inicialización de FastAPI e inclusión de routers



## Descripción de carpetas

- **db/**:  
  Aquí se configura la conexión a la base de datos y la sesión para manejar transacciones.

- **models/**:  
  Contiene los modelos ORM con SQLAlchemy, que representan las tablas de la base de datos (ej. `Game` y `Player`).

- **schemas/**:  
  Modelos de Pydantic para validar y serializar los datos que entran y salen de la API.

- **routers/**:  
  Define los endpoints REST y WebSocket. Cada archivo agrupa rutas relacionadas, en este caso, `game.py` maneja la lógica de partidas.

- **services/**:  
  Contiene la lógica de negocio que no corresponde directamente a las rutas ni a los modelos, como operaciones complejas sobre partidas, validaciones avanzadas o reglas del juego.

- **utils/**:  
  Funciones y clases auxiliares, como el administrador de conexiones WebSocket para notificaciones en tiempo real.

- **main.py**:  
  Archivo principal que crea la instancia de FastAPI y registra los routers.

## Flujo general de una petición

1. El cliente hace una petición a un endpoint definido en `routers/`.
2. El router valida el request con los esquemas de `schemas/`.
3. El router llama funciones o clases de `services/` para ejecutar la lógica de negocio.
4. Estas funciones interactúan con los modelos de `models/` y la base de datos configurada en `db/`.
5. Si corresponde, se envían notificaciones en tiempo real mediante `utils/websockets_manager.py`.
6. Se devuelve la respuesta validada al cliente.
