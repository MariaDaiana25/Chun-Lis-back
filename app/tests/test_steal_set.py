import pytest
from unittest.mock import AsyncMock, MagicMock
from app.services.game_service import steal_set_logic, GameError
from app.schemas.schemas import StealSetRequest
from app.models.game_model import Game
from app.models.hand_model import Hand
from app.models.player_model import Player

# Test caso exitoso: Cuando el jugador roba un set válido usando "Another Victim"
@pytest.mark.asyncio
async def test_steal_set_logic_success():
	
	session = AsyncMock()
	game_id = "game-1"
	player_id = 2
	target_player_id = 1
	set_index = 0
	
	# El set a robar pertenece al jugador objetivo
	played_sets = [{
		"player_id": target_player_id,
		"player_name": "juan",
		"cards": ["Hercule Poirot", "Hercule Poirot", "Harley Quin Wildcard"],
		"type": "Hercule Poirot",
	}]
	
	class GameMock(Game): pass
	game = GameMock()
	game.id = game_id
	game.started = True
	game.played_sets = played_sets
	game.turn_order = ["juan", "ana"]
    
	player = MagicMock(spec=Player)
	player.id = player_id
	player.name = "ana"
	player.game_id = game_id
	game.current_turn_index = game.turn_order.index(player.name)
	game.turn_phase = "main_action"
	
	target_player = MagicMock(spec=Player)
	target_player.id = target_player_id
	target_player.name = "juan"
	target_player.game_id = game_id
	
	# Mano del jugador que roba
	hand = MagicMock(spec=Hand)
	hand.cards = ["Another Victim", "Card1", "Card2"]
	hand.player_id = player_id
	hand.game_id = game_id

	# Mock de session.execute para Game y Hand
	async def mock_execute(statement, *args, **kwargs):
		# *args y **kwargs no se usan, pero se incluyen por motivos de compatibilidad con SQLAlchemy
		
		class MockScalars:
			def first(self_inner):
				if hasattr(statement, "column_descriptions"):
					model = statement.column_descriptions[0]["type"]
					if model is Game:
						return game
					elif model is Hand:
						return hand
				return None
		class Result:
			def scalars(self_inner):
				return MockScalars()
		return Result()
	session.execute.side_effect = mock_execute
	session.commit = AsyncMock()
	session.refresh = AsyncMock()
	
	# Mock de session.get para Player
	def get_player_side_effect(model, pk):
		# model: no se utiliza, solo se usa pk para identificar el jugador
		
		if pk == player_id:
			return player
		elif pk == target_player_id:
			return target_player
		return None
	
	session.get = AsyncMock(side_effect=get_player_side_effect)

	request = StealSetRequest(
		player_id=player_id,
		target_player_id=target_player_id,
		set_index=set_index
	)

	response = await steal_set_logic(game_id, request, session)
	# Éxito en la operación
	assert response.success is True
	assert "Set robado" in response.message
	# El set ahora pertenece al jugador que robó
	assert response.played_sets[0]["player_id"] == player_id
	# Metadata añadida por la operación
	assert response.played_sets[0].get("stolen") is True
	assert response.played_sets[0].get("stolen_from") == target_player_id
	assert response.played_sets[0].get("stolen_from_name") == "juan"
	assert response.played_sets[0].get("usable_from_turn") is not None
	# Se registró la carta jugada en table_cards para que la UI la muestre
	assert hasattr(game, 'table_cards') and any(tc.get('card') == 'Another Victim' and tc.get('player_id') == player_id for tc in getattr(game, 'table_cards', []))
	# La mano perdió una ocurrencia de 'Another Victim'
	assert response.player_hand.count('Another Victim') == 0


# Test en caso de error: cuando el jugador no tiene la carta "Another Victim"
@pytest.mark.asyncio
async def test_steal_set_logic_no_another_victim():
	
	session = AsyncMock()
	game_id = "game-1"
	player_id = 2
	target_player_id = 1
	set_index = 0
	played_sets = [{
		"player_id": target_player_id,
		"player_name": "juan",
		"cards": ["Hercule Poirot"],
		"type": "Hercule Poirot",
	}]
	
	game = MagicMock(spec=Game)
	game.id = game_id
	game.started = True
	game.played_sets = played_sets
	game.turn_order = ["juan", "ana"]
    
	player = MagicMock(spec=Player)
	player.id = player_id
	player.name = "ana"
	player.game_id = game_id
	game.current_turn_index = game.turn_order.index(player.name)
	game.turn_phase = "main_action"
	
	target_player = MagicMock(spec=Player)
	target_player.id = target_player_id
	target_player.name = "juan"
	target_player.game_id = game_id
	hand = MagicMock(spec=Hand)
	hand.cards = ["Card1", "Card2"]  # No tiene la carta "Another Victim"
	hand.player_id = player_id
	hand.game_id = game_id
	
	async def mock_execute(statement, *args, **kwargs):
		class MockScalars:
			def first(self_inner):
				if hasattr(statement, "column_descriptions"):
					model = statement.column_descriptions[0]["type"]
					if model is Game:
						return game
					elif model is Hand:
						return hand
				return None
			
		class Result:
			def scalars(self_inner):
				return MockScalars()
		return Result()
	
	session.execute.side_effect = mock_execute
	session.commit = AsyncMock()
	session.refresh = AsyncMock()
	
	def get_player_side_effect(model, pk):
		if pk == player_id:
			return player
		elif pk == target_player_id:
			return target_player
		return None
	session.get = AsyncMock(side_effect=get_player_side_effect)
	request = StealSetRequest(
		player_id=player_id,
		target_player_id=target_player_id,
		set_index=set_index
	)
	with pytest.raises(GameError) as excinfo:
		await steal_set_logic(game_id, request, session)
	assert "Another Victim" in str(excinfo.value)


# Test en caso de error: set_index fuera de rango
@pytest.mark.asyncio
async def test_steal_set_logic_set_index_out_of_range():
	
	session = AsyncMock()
	game_id = "game-1"
	player_id = 2
	target_player_id = 1
	set_index = 5  # fuera de rango
	played_sets = [{
		"player_id": target_player_id,
		"player_name": "juan",
		"cards": ["Hercule Poirot"],
		"type": "Hercule Poirot",
	}]
	
	game = MagicMock(spec=Game)
	game.id = game_id
	game.started = True
	game.played_sets = played_sets
	game.turn_order = ["juan", "ana"]
    
	player = MagicMock(spec=Player)
	player.id = player_id
	player.name = "ana"
	player.game_id = game_id
	game.current_turn_index = game.turn_order.index(player.name)
	game.turn_phase = "main_action"
	
	target_player = MagicMock(spec=Player)
	target_player.id = target_player_id
	target_player.name = "juan"
	target_player.game_id = game_id
	hand = MagicMock(spec=Hand)
	hand.cards = ["Another Victim", "Card1"]
	hand.player_id = player_id
	hand.game_id = game_id
	
	async def mock_execute(statement, *args, **kwargs):
		class MockScalars:
			def first(self_inner):
				if hasattr(statement, "column_descriptions"):
					model = statement.column_descriptions[0]["type"]
					if model is Game:
						return game
					elif model is Hand:
						return hand
				return None
		class Result:
			def scalars(self_inner):
				return MockScalars()
		return Result()
	
	session.execute.side_effect = mock_execute
	session.commit = AsyncMock()
	session.refresh = AsyncMock()
	
	def get_player_side_effect(_, pk):
		if pk == player_id:
			return player
		elif pk == target_player_id:
			return target_player
		return None
	
	session.get = AsyncMock(side_effect=get_player_side_effect)
	request = StealSetRequest(
		player_id=player_id,
		target_player_id=target_player_id,
		set_index=set_index
	)
	with pytest.raises(GameError) as excinfo:
		await steal_set_logic(game_id, request, session)
	error_msg = str(excinfo.value).lower()
	assert "indice" in error_msg or "índice" in error_msg or "index" in error_msg


# Test en caso de error: intentar robar un set a sí mismo
@pytest.mark.asyncio
async def test_steal_set_logic_steal_own_set():
	
	session = AsyncMock()
	game_id = "game-1"
	player_id = 2
	set_index = 0
	played_sets = [{
		"player_id": player_id,
		"player_name": "ana",
		"cards": ["Hercule Poirot"],
		"type": "Hercule Poirot",
	}]
	
	game = MagicMock(spec=Game)
	game.id = game_id
	game.started = True
	game.played_sets = played_sets
	game.turn_order = ["juan", "ana"]
    
	player = MagicMock(spec=Player)
	player.id = player_id
	player.name = "ana"
	player.game_id = game_id
	game.current_turn_index = game.turn_order.index(player.name)
	game.turn_phase = "main_action"
	
	hand = MagicMock(spec=Hand)
	hand.cards = ["Another Victim", "Card1"]
	hand.player_id = player_id
	hand.game_id = game_id
	
	async def mock_execute(statement, *args, **kwargs):
		class MockScalars:
			def first(self_inner):
				if hasattr(statement, "column_descriptions"):
					model = statement.column_descriptions[0]["type"]
					if model is Game:
						return game
					elif model is Hand:
						return hand
				return None
		class Result:
			def scalars(self_inner):
				return MockScalars()
		return Result()
	
	session.execute.side_effect = mock_execute
	session.commit = AsyncMock()
	session.refresh = AsyncMock()
	
	def get_player_side_effect(_, pk):
		if pk == player_id:
			return player
		return None
	session.get = AsyncMock(side_effect=get_player_side_effect)
	request = StealSetRequest(
		player_id=player_id,
		target_player_id=player_id,  # intenta robarse a sí mismo
		set_index=set_index
	)
	with pytest.raises(GameError) as excinfo:
		await steal_set_logic(game_id, request, session)
	assert "sí mismo" in str(excinfo.value) or "mismo" in str(excinfo.value) or "yourself" in str(excinfo.value)
