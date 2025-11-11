class MockScalars:
    def __init__(self, value):
        self._value = value

    def first(self):
        return self._value


class DummyResult:
    def __init__(self, value):
        self._value = value

    def scalars(self):
        return MockScalars(self._value)


def make_mock_select(game=None, hand=None):
    async def _mock_select(statement, *args, **kwargs):
        # Inspecciona statement.column_descriptions para decidir qué devolver
        if hasattr(statement, "column_descriptions"):
            model = statement.column_descriptions[0]["type"].__name__
            if model == "Game" and game is not None:
                return DummyResult(game)
            if model == "Hand" and hand is not None:
                return DummyResult(hand)
        return DummyResult(None)

    return _mock_select
