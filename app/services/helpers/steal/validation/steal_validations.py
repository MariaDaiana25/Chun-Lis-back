"""
Validaciones específicas para robar sets (Another Victim).
Para validaciones comunes ver: app.services.helpers.common
"""
from app.services.exceptions import GameError
from app.services.helpers.common import validate_player_turn


def validate_steal_request(game, player, hand, request, target_player):
	"""Valida las precondiciones para robar un set. Lanza GameError si falla."""
	if not game:
		raise GameError("Partida no encontrada", code=404)
	if not game.started:
		raise GameError("La partida no ha comenzado", code=400)
	if not player or player.game_id != getattr(game, 'id', None):
		raise GameError("Jugador no está en la partida", code=404)
	
	# Validar turno y fase (usando función común)
	if hasattr(game, 'turn_order') and hasattr(game, 'current_turn_index'):
		validate_player_turn(game, player)
		
		current_phase = getattr(game, 'turn_phase', None)
		if current_phase != "main_action":
			raise GameError(f"La carta 'Another Victim' debe jugarse durante tu acción principal (fase actual: {current_phase})", code=400)
	
	if not hand or 'Another Victim' not in hand.cards:
		raise GameError("Debes jugar la carta 'Another Victim' para robar un set", code=400)
	if not target_player or target_player.game_id != getattr(game, 'id', None):
		raise GameError("Jugador objetivo no está en la partida", code=404)
	if player.id == target_player.id:
		raise GameError("No puedes robarte a ti mismo", code=400)
	if not hasattr(game, 'played_sets') or not game.played_sets:
		raise GameError("No hay sets jugados en la partida", code=409)
	if request.set_index < 0 or request.set_index >= len(game.played_sets):
		raise GameError("Índice de set inválido", code=409, data={"played_sets": game.played_sets})
	target_set = game.played_sets[request.set_index]
	if target_set.get('player_id') != target_player.id:
		raise GameError("El set no pertenece al jugador objetivo", code=400)
