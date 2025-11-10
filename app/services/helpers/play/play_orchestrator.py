"""
Orquestador principal para el manejo de jugadas de sets.
Coordina validaciones, efectos, persistencia y broadcasts.
"""
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.models.game_model import Game
from app.models.player_model import Player
from app.models.hand_model import Hand
from app.schemas.schemas import PlaySetResponse
from app.services.exceptions import GameError
from app.utils.sqlalchemy_safe import safe_flag_modified
from app.utils.websockets_manager import manager

from .validation.play_validations import validate_play_set_request
from .effects.play_effects import (
    process_new_set,
    process_existing_set
)
from .effects.detective_effects import get_detective_effect


async def orchestrate_play_set(session, request) -> PlaySetResponse:
    """
    Orquestador principal para jugar un set de cartas.
    
    Flujo:
    1. Cargar entidades (game, player, hand)
    2. Validar request
    3. Procesar nuevo set o añadir a set existente
    4. Commit y broadcast
    
    Args:
        session: AsyncSession de SQLAlchemy
        request: PlaySetRequest con los datos de la jugada
    
    Returns:
        PlaySetResponse con el resultado de la jugada
    
    Raises:
        GameError: Si alguna validación falla
    """
    # 1. Cargar entidades
    result = await session.execute(
        select(Game).options(selectinload(Game.players)).where(Game.id == request.game_id)
    )
    game = result.scalars().first()
    player = await session.get(Player, request.player_id)
    result_hand = await session.execute(
        select(Hand).where(Hand.player_id == request.player_id, Hand.game_id == request.game_id)
    )
    hand = result_hand.scalars().first()

    try:
        # 2. Validar request
        non_jokers, jokers, first_type, target_idx = validate_play_set_request(
            game, player, hand, request
        )

        # Inicializar effect_result para usarlo en broadcast
        effect_result = None

        # 3a. Procesar nuevo set
        if target_idx is None:
            process_new_set(game, hand, player, request, first_type)

            # 3a.1. Ejecutar efecto de detective si corresponde
            effect_func = get_detective_effect(first_type)
            
            # Detectar si es un REQUEST_REVEAL detective (el target elige el secreto después)
            request_reveal_detectives = [
                "Tommy Beresford", 
                "Tuppence Beresford", 
                "Lady Eileen 'Bundle' Brent",
                "Mr Satterthwaite"
            ]
            is_request_reveal = first_type in request_reveal_detectives
            
            if effect_func and not is_request_reveal:
                # REVEAL_SECRET: Ejecutar efecto inmediatamente (Poirot, Miss Marple)
                # Validar que se enviaron los datos necesarios para el efecto
                if request.effect_target_player_id is None or request.effect_secret_index is None:
                    raise GameError(
                        f"La carta {first_type} requiere especificar effect_target_player_id y effect_secret_index",
                        code=400
                    )
                
                # Obtener el objeto Player objetivo
                target_player = await session.get(Player, request.effect_target_player_id)
                if not target_player:
                    raise GameError(
                        f"No se encontró el jugador objetivo con ID {request.effect_target_player_id}",
                        code=404
                    )
                
                # Detectar bonus/mecánicas especiales
                has_harley_quin = False
                has_tuppence = False
                has_tommy = False
                
                # Buscar Harley Quin en los sets del jugador (para Satterthwaite)
                if first_type == "Mr Satterthwaite":
                    for played_set in game.played_sets:
                        if played_set.get("player_id") == player.id:
                            for card in played_set.get("cards", []):
                                if card == "Harley Quin Wildcard":
                                    has_harley_quin = True
                                    break
                            if has_harley_quin:
                                break
                
                # Buscar Tommy/Tuppence en los sets del jugador (para Beresford)
                if first_type in ["Tommy Beresford", "Tuppence Beresford"]:
                    for played_set in game.played_sets:
                        if played_set.get("player_id") == player.id:
                            for card in played_set.get("cards", []):
                                if card == "Tommy Beresford":
                                    has_tommy = True
                                elif card == "Tuppence Beresford":
                                    has_tuppence = True
                            if has_tommy and has_tuppence:
                                break
                
                # Ejecutar efecto según la carta
                try:
                    if first_type == "Mr Satterthwaite":
                        effect_result = effect_func(
                            game, player.id, target_player,
                            request.effect_secret_index, has_harley_quin=has_harley_quin
                        )
                    elif first_type in ["Tommy Beresford", "Tuppence Beresford"]:
                        # Tommy y Tuppence no tienen parámetros especiales en su efecto,
                        # pero si están juntos no son cancelables (lógica futura)
                        effect_result = effect_func(
                            game, player.id, target_player,
                            request.effect_secret_index
                        )
                        effect_result["has_partner"] = has_tommy and has_tuppence
                        effect_result["is_cancelable"] = not (has_tommy and has_tuppence)
                    elif first_type == "Parker Pyne":
                        # Parker Pyne es async y necesita session
                        effect_result = await effect_func(
                            game, player.id, target_player,
                            request.effect_secret_index,
                            session
                        )
                    else:
                        # Resto de efectos (Hercule, Miss Marple, Bundle)
                        effect_result = effect_func(
                            game, player.id, target_player,
                            request.effect_secret_index
                        )
                    
                    # Marcar game modificado para actualizar revealed_secrets/secretos_por_jugador
                    safe_flag_modified(game, "revealed_secrets")
                    safe_flag_modified(game, "secretos_por_jugador")
                    
                except Exception as e:
                    raise GameError(f"Error al ejecutar efecto de {first_type}: {str(e)}", code=500)
            
            # Persistir cambios
            safe_flag_modified(game, "turn_phase")
            await session.commit()
            await session.refresh(hand)
            await session.refresh(game)

            # Broadcast con información del efecto si hubo
            broadcast_data = {
                "event": "set_played",
                "game_id": request.game_id,
                "player_id": player.id,
                "player_name": player.name,
                "cards": request.card_ids,
                "set_type": first_type,
                "action": "new_set"
            }
            
            if effect_result:
                broadcast_data["detective_effect"] = effect_result

            await manager.broadcast(request.game_id, broadcast_data)
            
            # Si hubo un efecto de revelación de secreto, enviar broadcast específico
            if effect_result and "secret_revealed" in effect_result:
                await manager.broadcast(request.game_id, {
                    "event": "secret_revealed",
                    "game_id": request.game_id,
                    "revealer_id": player.id,
                    "revealer_name": player.name,
                    "target_player_id": effect_result.get("target_player_id"),
                    "secret_index": effect_result.get("secret_index"),
                    "secret": effect_result.get("secret_revealed"),
                    "effect_type": effect_result.get("effect")
                })
            
            # Si hubo un efecto de ocultar secreto (Parker Pyne), enviar broadcast específico
            if effect_result and "secret_hidden" in effect_result:
                # Obtener el nombre del jugador objetivo
                target_player_obj = await session.get(Player, effect_result.get("target_player_id"))
                target_player_name = target_player_obj.name if target_player_obj else "Unknown"
                
                await manager.broadcast(request.game_id, {
                    "event": "secret_hidden",
                    "game_id": request.game_id,
                    "player_id": player.id,
                    "player_name": player.name,
                    "target_player_id": effect_result.get("target_player_id"),
                    "target_player_name": target_player_name,
                    "secret_index": effect_result.get("secret_hidden"),
                    "was_in_social_disgrace": effect_result.get("was_in_social_disgrace", False),
                    "social_disgrace_removed": effect_result.get("social_disgrace_removed", False),
                    "effect_type": effect_result.get("effect")
                })


            return PlaySetResponse(
                success=True,
                message="Set jugado correctamente",
                player_hand=hand.cards,
                played_sets=game.played_sets
            )

        # 3b. Añadir a set existente
        result_info = await process_existing_set(
            game, hand, player, request, non_jokers, jokers, target_idx, session
        )
        
        # 3b.1. Ejecutar efecto de detective si se agregó una carta detective
        effect_result = None
        added_card_type = result_info.get("set_type") or first_type
        effect_func = get_detective_effect(added_card_type)
        
        # Detectar si es un REQUEST_REVEAL detective (igual que para sets nuevos)
        request_reveal_detectives = [
            "Tommy Beresford", 
            "Tuppence Beresford", 
            "Lady Eileen 'Bundle' Brent",
            "Mr Satterthwaite"
        ]
        is_request_reveal = added_card_type in request_reveal_detectives
        
        if effect_func and not is_request_reveal:
            # REVEAL_SECRET: Ejecutar efecto inmediatamente (Poirot, Miss Marple)
            # Validar que se enviaron los datos necesarios para el efecto
            if request.effect_target_player_id is None or request.effect_secret_index is None:
                raise GameError(
                    f"La carta {added_card_type} requiere especificar effect_target_player_id y effect_secret_index",
                    code=400
                )
            
            # Obtener el objeto Player objetivo
            target_player = await session.get(Player, request.effect_target_player_id)
            if not target_player:
                raise GameError(
                    f"No se encontró el jugador objetivo con ID {request.effect_target_player_id}",
                    code=404
                )
            
            # Ejecutar el efecto (simplificado, solo Poirot/Miss Marple por ahora)
            try:
                effect_result = effect_func(
                    game, player.id, target_player,
                    request.effect_secret_index
                )
                
                # Marcar game modificado
                safe_flag_modified(game, "revealed_secrets")
                safe_flag_modified(game, "secretos_por_jugador")
                
            except Exception as e:
                raise GameError(f"Error al ejecutar efecto de {added_card_type}: {str(e)}", code=500)
        
        # Persistir cambios
        safe_flag_modified(game, "turn_phase")
        await session.commit()
        await session.refresh(hand)
        await session.refresh(game)

        # Broadcast según el tipo de acción
        action = result_info.get("action")
        
        if action == "add_to_own_set":
            await manager.broadcast(request.game_id, {
                "event": "set_added_to",
                "game_id": request.game_id,
                "player_id": player.id,
                "player_name": player.name,
                "target_set_index": result_info.get("target_set_index"),
                "cards": result_info.get("cards"),
                "action": action
            })
            
            # Si hubo efecto de revelación, enviar broadcast adicional
            if effect_result and "secret_revealed" in effect_result:
                await manager.broadcast(request.game_id, {
                    "event": "secret_revealed",
                    "game_id": request.game_id,
                    "revealer_id": player.id,
                    "revealer_name": player.name,
                    "target_player_id": effect_result.get("target_player_id"),
                    "secret_index": effect_result.get("secret_index"),
                    "secret": effect_result.get("secret_revealed"),
                    "effect_type": effect_result.get("effect")
                })
            
            # Si hubo efecto de ocultar secreto (Parker Pyne), enviar broadcast adicional
            if effect_result and "secret_hidden" in effect_result:
                # Obtener el nombre del jugador objetivo
                target_player_obj = await session.get(Player, effect_result.get("target_player_id"))
                target_player_name = target_player_obj.name if target_player_obj else "Unknown"
                
                await manager.broadcast(request.game_id, {
                    "event": "secret_hidden",
                    "game_id": request.game_id,
                    "player_id": player.id,
                    "player_name": player.name,
                    "target_player_id": effect_result.get("target_player_id"),
                    "target_player_name": target_player_name,
                    "secret_index": effect_result.get("secret_hidden"),
                    "was_in_social_disgrace": effect_result.get("was_in_social_disgrace", False),
                    "social_disgrace_removed": effect_result.get("social_disgrace_removed", False),
                    "effect_type": effect_result.get("effect")
                })
            
            return PlaySetResponse(
                success=True,
                message="Cartas añadidas a tu set",
                player_hand=hand.cards,
                played_sets=game.played_sets
            )

        if action == "add_ariadne_to_other":
            broadcast_data = {
                "event": "set_added_by_ariadne",
                "game_id": request.game_id,
                "player_id": player.id,
                "player_name": player.name,
                "target_set_index": result_info.get("target_set_index"),
                "cards": result_info.get("cards"),
                "action": action
            }
            
            if effect_result:
                broadcast_data["detective_effect"] = effect_result
            
            await manager.broadcast(request.game_id, broadcast_data)
            return PlaySetResponse(
                success=True,
                message="Ariadne añadida al set",
                player_hand=hand.cards,
                played_sets=game.played_sets
            )

        raise GameError("Operación de añadir a set no permitida", code=400)

    except GameError:
        await session.rollback()
        raise
    except Exception as exc:
        await session.rollback()
        raise GameError("Error al procesar jugada de set", code=500) from exc
