from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import pdb


from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand

from app.services.exceptions import GameError
from app.utils.sqlalchemy_safe import safe_flag_modified
from app.utils.websockets_manager import manager

async def effect_dead_card_folly(
    game: Game,
    player: Player,
    extra_data: dict[str, Any],
    session: AsyncSession
) -> dict[str, Any]:
    """Todos los jugadores deben pasar una carta de su mano al jugador a su izquierda o derecha, 
    el jugador activo decide en que direccion"""

    players_id = []
    gp = game.__dict__.get('players')
    if gp is None:
        result = await session.execute(select(Player).where(Player.game_id == game.id))
        gp = result.scalars().all()

    for p in gp:
        pid = p['id'] if isinstance(p, dict) else getattr(p, 'id', None)
        if pid is not None:
            players_id.append(pid)

    direction = extra_data.get("direction")  # 'left' o 'right'
    if direction not in ("left", "right"):
        raise GameError("Debes especificar 'direction' en extra_data como 'left' o 'right'", code=400)

    hands: dict[int, Hand] = {}
    for pid in players_id:
        result = await session.execute(
            select(Hand).where(
                Hand.player_id == pid,
                Hand.game_id == game.id
            )
        )
        hand = result.scalars().first()
        if not hand:
            hand = Hand(player_id=pid, game_id=game.id)
            session.add(hand)
        hands[pid] = hand

    # FASE 1: Jugador activo selecciona dirección
    # Verificar si es la primera llamada (solo dirección, sin card_index)
    if not extra_data.get("card_index") and extra_data.get("phase") != "card_swap":
        # Inicializar el estado de Dead Card Folly en el juego
        safe_flag_modified(game, "dead_card_folly_state")
        game.dead_card_folly_state = {
            "direction": direction,
            "card_selections": {},
            "total_players": len(players_id)
        }
        await session.commit()
        
        # BROADCAST DIRECTO como lo hacen los detectives
        await manager.broadcast(game.id, {
            "event": "dead_card_folly_selection_started",
            "player_name": player.name,
            "direction": direction,
            "message": "Todos los jugadores deben pasar una carta a su izquierda o derecha"
        })
        
        return {
            "phase": "selecting_cards",
            "direction": direction,
            "message": "Todos los jugadores deben pasar una carta a su izquierda o derecha"
        }

    # FASE 2: Jugadores envían sus selecciones individuales
    # Si viene card_index pero no es la fase final de swap
    if extra_data.get("card_index") and extra_data.get("phase") != "card_swap":
        # Cargar estado actual
        state = game.dead_card_folly_state or {}
        card_selections = state.get("card_selections", {})
        
        # Agregar la selección de este jugador
        player_card_index = extra_data.get("card_index")
        if isinstance(player_card_index, dict):
            # Si viene como dict, extraer el valor para este jugador
            card_selections[str(player.id)] = list(player_card_index.values())[0] if player_card_index else 0
        else:
            # Si viene como int, usar directamente
            card_selections[str(player.id)] = int(player_card_index)
        
        state["card_selections"] = card_selections
        game.dead_card_folly_state = state
        safe_flag_modified(game, "dead_card_folly_state")
        await session.commit()
        
        # Verificar si todos han seleccionado
        total_players = state.get("total_players", len(players_id))
        if len(card_selections) >= total_players:
            # ¡Todos han seleccionado! Proceder al intercambio automáticamente
            # Convertir las claves a int para el procesamiento
            card_index_map = {int(k): int(v) for k, v in card_selections.items()}
            
            # Ejecutar intercambio
            length = len(players_id)
            exchanged_cards = []
            social_faux_pas_receivers = []  # Rastrear quién recibió Social Faux Pas
            
            for player_id in players_id:
                hand = hands.get(player_id)
                if not hand:
                    raise GameError(f"Mano del jugador {player_id} no encontrada", code=404)

                # Obtener índice
                idx = card_index_map.get(player_id)
                if idx is None:
                    raise GameError(f"Índice de carta no proporcionado para jugador {player_id}", code=400)

                if idx < 0 or idx >= len(hand.cards):
                    raise GameError(f"Índice de carta no válido para jugador {player_id}", code=400)

                aux = hand.cards.pop(idx)
                # calcular target
                pos = players_id.index(player_id)
                if direction == "left":
                    target_id = players_id[(pos - 1) % length]
                else:
                    target_id = players_id[(pos + 1) % length]

                hands[target_id].cards.append(aux)
                safe_flag_modified(hand, "cards")
                exchanged_cards.append({"from": player_id, "to": target_id, "card": aux})
                
                # Detectar si la carta intercambiada es Social Faux Pas
                if aux == "Social Faux Pas" or aux == "Social Faux Pass":
                    social_faux_pas_receivers.append({
                        "player_id": target_id,
                        "from_player_id": player_id
                    })

            # Limpiar estado
            game.dead_card_folly_state = {}
            safe_flag_modified(game, "dead_card_folly_state")
            await session.commit()
            
            # Notificar a los jugadores que recibieron Social Faux Pas
            for receiver_info in social_faux_pas_receivers:
                receiver_player = await session.get(Player, receiver_info["player_id"])
                sender_player = await session.get(Player, receiver_info["from_player_id"])
                if receiver_player and sender_player:
                    await manager.broadcast(game.id, {
                        "event": "social_faux_pas_received",
                        "player_id": receiver_player.id,
                        "player_name": receiver_player.name,
                        "from_player_id": sender_player.id,
                        "from_player_name": sender_player.name,
                        "source": "Dead Card Folly",
                        "message": f"{receiver_player.name} recibió 'Social Faux Pas' de {sender_player.name} mediante Dead Card Folly"
                    })
            
            # BROADCAST para que todos actualicen sus manos
            await manager.broadcast(game.id, {
                "event": "dead_card_folly_completed",
                "message": "Todas las cartas han sido intercambiadas",
                "direction": direction
            })
            
            return {
                "phase": "card_swap",
                "message": "Todas las cartas han sido intercambiadas correctamente",
                "exchanged_cards": exchanged_cards
            }
        else:
            # Aún faltan jugadores por seleccionar
            return {
                "phase": "waiting_for_selections",
                "players_selected": len(card_selections),
                "total_players": total_players,
                "message": f"Esperando selecciones ({len(card_selections)}/{total_players})"
            }

    # FASE 3: Intercambio directo (para compatibilidad con tests que envían todo de una vez)
    card_index_map = extra_data.get("card_index", {}) or {}
    # normalizar: a veces el cliente puede enviar el mapping como JSON-string
    if isinstance(card_index_map, str):
        try:
            import json
            card_index_map = json.loads(card_index_map)
        except Exception:
            try:
                import re
                pairs = re.findall(r"\(?\s*(\d+)\s*,\s*(\d+)\s*\)?", card_index_map)
                if pairs:
                    card_index_map = {int(k): int(v) for k, v in pairs}
                else:
                    kvs = re.findall(r"(\d+)\s*[:=]\s*(\d+)", card_index_map)
                    if kvs:
                        card_index_map = {int(k): int(v) for k, v in kvs}
                    else:
                        card_index_map = {}
            except Exception:
                card_index_map = {}

    # Ejecutar intercambio (modo legacy para tests)
    if extra_data.get("phase") == "card_swap":
        length = len(players_id)
        exchanged_cards = []
        social_faux_pas_receivers = []  # Rastrear quién recibió Social Faux Pas
        
        for player_id in players_id:
            hand = hands.get(player_id)
            if not hand:
                raise GameError(f"Mano del jugador {player_id} no encontrada", code=404)

            # Obtener índice (puede venir como str key o int key)
            idx = None
            if isinstance(card_index_map, dict) and str(player_id) in card_index_map:
                idx = int(card_index_map[str(player_id)])
            elif isinstance(card_index_map, dict) and player_id in card_index_map:
                idx = int(card_index_map[player_id])
            else:
                raise GameError(f"Índice de carta no proporcionado para jugador {player_id}", code=400)

            if idx is None or idx < 0 or idx >= len(hand.cards):
                raise GameError(f"Índice de carta no válido para jugador {player_id}", code=400)

            aux = hand.cards.pop(idx)
            # calcular target
            pos = players_id.index(player_id)
            if direction == "left":
                target_id = players_id[(pos - 1) % length]
            else:
                target_id = players_id[(pos + 1) % length]

            hands[target_id].cards.append(aux)
            safe_flag_modified(hand, "cards")
            exchanged_cards.append({"from": player_id, "to": target_id, "card": aux})
            
            # Detectar si la carta intercambiada es Social Faux Pas
            if aux == "Social Faux Pas" or aux == "Social Faux Pass":
                social_faux_pas_receivers.append({
                    "player_id": target_id,
                    "from_player_id": player_id
                })

        await session.commit()
        
        # Notificar a los jugadores que recibieron Social Faux Pas
        for receiver_info in social_faux_pas_receivers:
            receiver_player = await session.get(Player, receiver_info["player_id"])
            sender_player = await session.get(Player, receiver_info["from_player_id"])
            if receiver_player and sender_player:
                await manager.broadcast(game.id, {
                    "event": "social_faux_pas_received",
                    "player_id": receiver_player.id,
                    "player_name": receiver_player.name,
                    "from_player_id": sender_player.id,
                    "from_player_name": sender_player.name,
                    "source": "Dead Card Folly",
                    "message": f"{receiver_player.name} recibió 'Social Faux Pas' de {sender_player.name} mediante Dead Card Folly"
                })
        
        return {
            "phase": "card_swap",
            "message": "Todas las cartas han sido intercambiadas correctamente",
            "exchanged_cards": exchanged_cards
        }
