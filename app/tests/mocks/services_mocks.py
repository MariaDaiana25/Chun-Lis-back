"""Stubs opcionales para servicios externos usados por helpers en tests.

Ejemplos de funciones para parchear: `draw_from_deck`, `take_card_from_draft_logic`.
"""
from types import SimpleNamespace


async def fake_draw_from_deck(game_id, req, session):
    return SimpleNamespace(added_card="fake_deck_card")


async def fake_take_card_from_draft(req, session):
    return SimpleNamespace(taken_card="fake_draft_card")
