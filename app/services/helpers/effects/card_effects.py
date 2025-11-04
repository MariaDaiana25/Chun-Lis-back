
# Lógica de efectos especiales de cartas (dispatcher y handlers)
from datetime import datetime
from app.utils.sqlalchemy_safe import safe_flag_modified

def effect_ariadne(game, hand, target_set, player):
	"""Efecto especial: Añadir Ariadne Oliver a un set de otro jugador."""
	ARIADNE = "Ariadne Oliver"
	try:
		hand.cards.remove(ARIADNE)
	except ValueError:
		pass
	target_set['cards'].append(ARIADNE)
	target_set['created_at'] = datetime.utcnow().isoformat() + "Z"
	safe_flag_modified(hand, "cards")
	safe_flag_modified(game, "discard_pile")
	safe_flag_modified(game, "played_sets")

def effect_another_victim_steal_action(game, hand, player):
	"""
	Efecto especial: Remover 'Another Victim' de la mano durante acción de robar set.
	
	NOTA: Esta función es para el flujo de STEAL (endpoint /steal-set).
	Para cartas de EVENTO, usar app.services.helpers.events.effects.another_victim
	"""
	try:
		hand.cards.remove('Another Victim')
	except ValueError:
		pass
	safe_flag_modified(hand, "cards")

def dispatch_card_effect(card_name, *args, **kwargs):
	"""Despacha el efecto especial según el nombre de la carta."""
	if card_name == "Ariadne Oliver":
		return effect_ariadne(*args, **kwargs)
	elif card_name == "Another Victim":
		return effect_another_victim_steal_action(*args, **kwargs)
	# Agregar más efectos acá
	return None
