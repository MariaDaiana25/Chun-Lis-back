"""Tests para los efectos especiales de cartas.

Estas pruebas comprueban cambios de estado simples (manos, sets y marcas)
sin depender de la base de datos. Usamos monkeypatch para sustituir
la función `safe_flag_modified` y poder validar que los handlers la
invocan cuando corresponde.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.services.helpers.effects import card_effects


def test_effect_ariadne_moves_card_and_marks_modified(monkeypatch):
    # Preparar objetos simples que representen game, hand y target_set
    hand = SimpleNamespace(cards=["Ariadne Oliver", "X", "Y"])
    target_set = {"cards": [], "player_id": 2}
    game = SimpleNamespace(played_sets=[target_set], discard_pile=[])
    player = SimpleNamespace(id=1, name="alice")

    # Parchear safe_flag_modified para no tocar SQLAlchemy y comprobar llamadas
    mock_safe = MagicMock()
    monkeypatch.setattr(card_effects, "safe_flag_modified", mock_safe)

    # Ejecutar el efecto
    card_effects.effect_ariadne(game, hand, target_set, player)

    # Ariadne debe quitarse de la mano y añadirse al set objetivo
    assert "Ariadne Oliver" not in hand.cards
    assert "Ariadne Oliver" in target_set["cards"]
    assert "created_at" in target_set

    # La función debe marcar como modificados hand y atributos del juego
    assert mock_safe.call_count >= 1


def test_effect_another_victim_steal_action_removes_card_and_marks(monkeypatch):
    hand = SimpleNamespace(cards=["Another Victim", "A", "B"])
    game = SimpleNamespace()
    player = SimpleNamespace(id=3, name="bob")

    mock_safe = MagicMock()
    monkeypatch.setattr(card_effects, "safe_flag_modified", mock_safe)

    card_effects.effect_another_victim_steal_action(game, hand, player)

    # La carta debe eliminarse de la mano
    assert "Another Victim" not in hand.cards
    # Y se debe haber intentado marcar la mano como modificada
    mock_safe.assert_called()


def test_module_exports_expected_functions():
    """Comprobar que el módulo exporta las funciones esperadas.

    Esto asegura que cualquier cambio en el módulo que elimine o renombre
    funciones será detectado por los tests.
    """
    assert hasattr(card_effects, "effect_ariadne")
    assert hasattr(card_effects, "effect_another_victim_steal_action")
    assert hasattr(card_effects, "dispatch_card_effect")

