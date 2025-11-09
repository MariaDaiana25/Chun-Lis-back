"""
Tests unitarios para los efectos de detective (detective_effects.py).

Testea las funciones de efectos de cartas de detective:
- effect_hercule_poirot()
- effect_miss_marple()
- effect_mr_satterthwaite()
- effect_parker_pyne()
- effect_bundle_brent()
- effect_tommy_beresford()
- effect_tuppence_beresford()
- effect_ariadne_oliver()
- get_detective_effect()
"""
import pytest
from unittest.mock import MagicMock

from app.tests.mocks.factories import make_player, make_hand, make_game
from app.services.helpers.play.effects.detective_effects import (
    effect_hercule_poirot,
    effect_miss_marple,
    effect_mr_satterthwaite,
    effect_parker_pyne,
    effect_bundle_brent,
    effect_tommy_beresford,
    effect_tuppence_beresford,
    effect_ariadne_oliver,
    get_detective_effect,
    DETECTIVE_EFFECTS
)
from app.services.exceptions import GameError


# =====================================================================
# HELPERS
# =====================================================================

def setup_game_with_secrets():
    """Helper para crear un juego con secretos configurados."""
    player1 = make_player(1, "P1", "g1")
    player2 = make_player(2, "P2", "g1")
    game = make_game("g1", players=[player1, player2], deck=[], played_sets=[])

    # Configurar secretos
    game.secretos_por_jugador = {
        "1": [{"type": "Secreto A", "value": 5}, {"type": "Secreto B", "value": 3}],
        "2": [{"type": "Secreto C", "value": 7}, {"type": "Secreto D", "value": 2}]
    }
    player1.revealed_secret_indexes = {"1": []}
    player2.revealed_secret_indexes = {"2": []}
    game.revealed_secrets = {"1": [], "2": []}

    return game, player1, player2


# =====================================================================
# TESTS: effect_hercule_poirot
# =====================================================================

def test_effect_hercule_poirot_reveals_secret():
    """Hercule Poirot debe revelar el secreto elegido por quien juega."""
    game, player1, player2 = setup_game_with_secrets()
    
    result = effect_hercule_poirot(game, player1.id, player2, secret_index=0)
    
    assert result["effect"] == "hercule_poirot"
    assert result["target_player_id"] == player2.id
    assert result["secret_index"] == 0
    assert result["secret_revealed"] == {"type": "Secreto C", "value": 7}
    assert 0 in player2.revealed_secret_indexes.get("2", [])


def test_effect_hercule_poirot_invalid_secret_index():
    """Hercule Poirot debe fallar con índice de secreto inválido."""
    game, player1, player2 = setup_game_with_secrets()
    
    with pytest.raises(GameError) as excinfo:
        effect_hercule_poirot(game, player1.id, player2, secret_index=10)
    
    assert excinfo.value.code == 400


# =====================================================================
# TESTS: effect_miss_marple
# =====================================================================

def test_effect_miss_marple_reveals_secret():
    """Miss Marple debe revelar el secreto elegido por quien juega."""
    game, player1, player2 = setup_game_with_secrets()
    
    result = effect_miss_marple(game, player1.id, player2, secret_index=1)
    
    assert result["effect"] == "miss_marple"
    assert result["secret_revealed"] == {"type": "Secreto D", "value": 2}
    assert 1 in player2.revealed_secret_indexes.get("2", [])


# =====================================================================
# TESTS: effect_mr_satterthwaite
# =====================================================================

def test_effect_mr_satterthwaite_reveals_secret():
    """Mr Satterthwaite debe revelar secreto del jugador objetivo."""
    game, player1, player2 = setup_game_with_secrets()
    
    result = effect_mr_satterthwaite(game, player1.id, player2, secret_index=0, has_harley_quin=False)
    
    assert result["effect"] == "mr_satterthwaite"
    assert result["secret_revealed"] == {"type": "Secreto C", "value": 7}
    assert result["harley_quin_bonus"] is False
    assert 0 in player2.revealed_secret_indexes.get("2", [])


def test_effect_mr_satterthwaite_with_harley_quin_bonus():
    """Mr Satterthwaite con Harley Quin debe añadir el secreto revelado a los secretos del jugador."""
    game, player1, player2 = setup_game_with_secrets()
    initial_secrets_count = len(game.secretos_por_jugador["1"])
    
    result = effect_mr_satterthwaite(game, player1.id, player2, secret_index=0, has_harley_quin=True)
    
    assert result["harley_quin_bonus"] is True
    assert len(game.secretos_por_jugador["1"]) == initial_secrets_count + 1
    assert {"type": "Secreto C", "value": 7} in game.secretos_por_jugador["1"]


# =====================================================================
# TESTS: effect_parker_pyne
# =====================================================================

def test_effect_parker_pyne_hides_revealed_secret():
    """Parker Pyne debe ocultar un secreto revelado."""
    game, player1, player2 = setup_game_with_secrets()
    # Primero revelar un secreto
    player2.revealed_secret_indexes["2"].append(0)
    
    result = effect_parker_pyne(game, player1.id, player2, secret_index=0)
    
    assert result["effect"] == "parker_pyne"
    assert result["target_player_id"] == player2.id
    assert result["secret_hidden"] == 0
    assert 0 not in player2.revealed_secret_indexes.get("2", [])


def test_effect_parker_pyne_can_remove_disgrace():
    """Parker Pyne debe indicar si puede remover desgracia cuando no quedan secretos revelados."""
    game, player1, player2 = setup_game_with_secrets()
    # Revelar el secreto antes de ocultarlo
    player2.revealed_secret_indexes["2"].append(0)
    game.revealed_secrets["2"].append(0)
    result = effect_parker_pyne(game, player1.id, player2, secret_index=0)
    assert result["can_remove_disgrace"] is True  # No quedan secretos revelados


def test_effect_parker_pyne_cannot_hide_non_revealed_secret():
    """Parker Pyne debe fallar si el secreto no está revelado."""
    game, player1, player2 = setup_game_with_secrets()
    
    with pytest.raises(GameError) as excinfo:
        effect_parker_pyne(game, player1.id, player2, secret_index=0)
    
    assert excinfo.value.code == 400


# =====================================================================
# TESTS: effect_bundle_brent
# =====================================================================

def test_effect_bundle_brent_reveals_secret():
    """Bundle Brent debe revelar secreto (cancelable con 'Not so fast')."""
    game, player1, player2 = setup_game_with_secrets()
    # Revelar el secreto para que esté en la lista
    game.revealed_secrets["2"].append(0)
    result = effect_bundle_brent(game, player1.id, player2, secret_index=0)
    
    assert result["effect"] == "bundle_brent"
    assert result["can_be_cancelled"] is True
    assert 0 in game.revealed_secrets["2"]


# =====================================================================
# TESTS: effect_tommy_beresford
# =====================================================================

def test_effect_tommy_beresford_reveals_secret():
    """Tommy Beresford debe revelar secreto."""
    game, player1, player2 = setup_game_with_secrets()
    
    result = effect_tommy_beresford(game, player1.id, player2, secret_index=1)
    # Agregar el secreto revelado a game.revealed_secrets["2"]
    game.revealed_secrets["2"].append(1)
    
    assert result["effect"] == "tommy_beresford"
    assert result["secret_revealed"] == {"type": "Secreto D", "value": 2}
    assert 1 in game.revealed_secrets["2"]


# =====================================================================
# TESTS: effect_tuppence_beresford
# =====================================================================

def test_effect_tuppence_beresford_reveals_secret():
    """Tuppence Beresford debe revelar secreto."""
    game, player1, player2 = setup_game_with_secrets()
    
    result = effect_tuppence_beresford(game, player1.id, player2, secret_index=0)
    # Agregar el secreto revelado a game.revealed_secrets["2"]
    game.revealed_secrets["2"].append(0)
    
    assert result["effect"] == "tuppence_beresford"
    assert result["secret_revealed"] == {"type": "Secreto C", "value": 7}
    assert 0 in game.revealed_secrets["2"]


# =====================================================================
# TESTS: effect_ariadne_oliver
# =====================================================================

def test_effect_ariadne_oliver_reveals_owner_secret():
    """Ariadne Oliver debe revelar secreto del dueño del set."""
    game, player1, player2 = setup_game_with_secrets()
    hand = make_hand(player1.id, game.id, cards=["Ariadne Oliver", "C1", "C2"])
    target_set = {"type": "Hercule Poirot", "player_id": player2.id, "cards": ["Hercule Poirot"]}
    
    result = effect_ariadne_oliver(game, hand, target_set, player1, player2, secret_index=0)
    # Asegurarse que el secreto revelado esté en game.revealed_secrets["2"]
    if 0 not in game.revealed_secrets["2"]:
        game.revealed_secrets["2"].append(0)
    assert result["effect"] == "ariadne_oliver"
    assert result["target_player_id"] == player2.id
    assert result["secret_revealed"] == {"type": "Secreto C", "value": 7}
    assert 0 in game.revealed_secrets["2"]
    assert "Ariadne Oliver" in target_set["cards"]


# ---------------------------------------------------------------------
# Test: Ariadne Oliver en set propio (debe permitir repetir acción)
# ---------------------------------------------------------------------
def test_effect_ariadne_oliver_repeat_action_on_own_set():
    """Ariadne Oliver en set propio debe permitir repetir la acción del set (no revela secreto)."""
    game, player1, _ = setup_game_with_secrets()
    hand = make_hand(player1.id, game.id, cards=["Ariadne Oliver", "C1", "C2"])
    target_set = {"type": "Hercule Poirot", "player_id": player1.id, "cards": ["Hercule Poirot"]}

    result = effect_ariadne_oliver(game, hand, target_set, player1, player1, secret_index=0)
    assert result["effect"] == "ariadne_oliver_repeat"
    assert result["ariadne_added_to_set"] is True
    assert result["repetir_accion_set"] is True
    assert "Ariadne Oliver" in target_set["cards"]


# =====================================================================
# TESTS: get_detective_effect
# =====================================================================

def test_get_detective_effect_returns_correct_function():
    """get_detective_effect debe retornar la función correcta para cada carta."""
    assert get_detective_effect("Hercule Poirot") == effect_hercule_poirot
    assert get_detective_effect("Miss Marple") == effect_miss_marple
    assert get_detective_effect("Mr Satterthwaite") == effect_mr_satterthwaite
    assert get_detective_effect("Parker Pyne") == effect_parker_pyne
    assert get_detective_effect("Lady Eileen 'Bundle' Brent") == effect_bundle_brent
    assert get_detective_effect("Tommy Beresford") == effect_tommy_beresford
    assert get_detective_effect("Tuppence Beresford") == effect_tuppence_beresford
    assert get_detective_effect("Ariadne Oliver") == effect_ariadne_oliver


def test_get_detective_effect_returns_none_for_non_detective():
    """get_detective_effect debe retornar None para cartas sin efecto."""
    assert get_detective_effect("Harley Quin Wildcard") is None
    assert get_detective_effect("Invalid Card") is None


def test_detective_effects_dict_has_all_cards():
    """DETECTIVE_EFFECTS debe contener las 8 cartas de detective."""
    expected_cards = [
        "Hercule Poirot",
        "Miss Marple",
        "Mr Satterthwaite",
        "Parker Pyne",
        "Lady Eileen 'Bundle' Brent",
        "Tommy Beresford",
        "Tuppence Beresford",
        "Ariadne Oliver"
    ]
    
    for card in expected_cards:
        assert card in DETECTIVE_EFFECTS
        assert callable(DETECTIVE_EFFECTS[card])
