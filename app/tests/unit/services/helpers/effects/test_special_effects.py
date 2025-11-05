"""Tests para el dispatcher de efectos especiales.

Verificamos que `dispatch_card_effect` llame al handler correcto según
el nombre de la carta y que para cartas desconocidas devuelva None.
"""

from unittest.mock import MagicMock

from types import SimpleNamespace

from app.services.helpers.effects import card_effects


def test_dispatch_calls_ariadne(monkeypatch):
    # Sustituir el handler por un mock y comprobar que se invoca
    mock_handler = MagicMock()
    monkeypatch.setattr(card_effects, "effect_ariadne", mock_handler)

    player = SimpleNamespace(id=1, name="p")
    game = SimpleNamespace()
    hand = SimpleNamespace()
    target = {}

    card_effects.dispatch_card_effect("Ariadne Oliver", game, hand, target, player)

    mock_handler.assert_called_once_with(game, hand, target, player)


def test_dispatch_calls_another_victim(monkeypatch):
    mock_handler = MagicMock()
    monkeypatch.setattr(card_effects, "effect_another_victim_steal_action", mock_handler)

    player = SimpleNamespace(id=2, name="q")
    game = SimpleNamespace()
    hand = SimpleNamespace()

    card_effects.dispatch_card_effect("Another Victim", game, hand, player)

    mock_handler.assert_called_once_with(game, hand, player)


def test_dispatch_unknown_returns_none():
    res = card_effects.dispatch_card_effect("Unknown Card")
    assert res is None
