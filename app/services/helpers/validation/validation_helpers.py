
from app.services.exceptions import GameError
from app.utils.set_utils import classify_cards, JOKER

def validate_play_set_request(game, player, hand, request):
	"""
	Valida precondiciones del request para jugar un set y clasifica las cartas.
	Retorna (non_jokers, jokers, first_type, target_idx).
	Lanza GameError en caso de fallo.
	"""
	if not game:
		raise GameError("Partida no encontrada", code=404)
	if not hasattr(game, 'turn_order') or not game.turn_order:
		raise GameError("Orden de turnos no establecido", code=400)
	current_player_name = game.turn_order[game.current_turn_index]
	if player.name != current_player_name:
		raise GameError("No es tu turno", code=403)
	if not hand:
		raise GameError("Mano no encontrada", code=404)
	if not request.card_ids or len(request.card_ids) == 0:
		raise GameError("Debes enviar al menos una carta para jugar", code=400)

	# Verificar propiedad de cartas
	for c in request.card_ids:
		if c not in hand.cards:
			raise GameError(f"No posees la carta: {c}", code=400)

	# Clasificar cartas
	try:
		non_jokers, jokers = classify_cards(request.card_ids, joker=JOKER)
	except ValueError as e:
		raise GameError(str(e), code=400)

	if not non_jokers:
		raise GameError("No se detectaron cartas válidas en la jugada", code=400)

	first_type = non_jokers[0]
	target_idx = request.target_set_index

	if target_idx is not None and (not hasattr(game, 'played_sets') or not game.played_sets):
		target_idx = None

	return non_jokers, jokers, first_type, target_idx


def validate_steal_request(game, player, hand, request, target_player):
	"""Valida las precondiciones para robar un set. Lanza GameError si falla."""
	if not game:
		raise GameError("Partida no encontrada", code=404)
	if not game.started:
		raise GameError("La partida no ha comenzado", code=400)
	if not player or player.game_id != getattr(game, 'id', None):
		raise GameError("Jugador no está en la partida", code=404)
	if hasattr(game, 'turn_order') and hasattr(game, 'current_turn_index'):
		current_player_name = game.turn_order[game.current_turn_index]
		if player.name != current_player_name:
			raise GameError(f"No es tu turno para jugar 'Another Victim' (turno actual: {current_player_name})", code=403)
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
