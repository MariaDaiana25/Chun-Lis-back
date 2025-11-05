"""
Helpers para configurar mocks en tests.

Siguiendo Writing Pretty Code:
- Funciones helper reutilizables
- Simplifican setup de tests
"""
from unittest.mock import MagicMock


def setup_session_mocks(session, game=None, player=None, hand=None):
    """
    Configura mocks estándar para session.query().filter().first/all.
    
    Args:
        session: Mock de session de SQLAlchemy
        game: Mock de Game (opcional)
        player: Mock de Player (opcional)
        hand: Mock de Hand (opcional)
    
    Returns:
        tuple: (mock_query, mock_filter) para configuraciones adicionales
    """
    mock_query = MagicMock()
    mock_filter = MagicMock()
    
    session.query.return_value = mock_query
    mock_query.filter.return_value = mock_filter
    
    # Configurar first() según los objetos provistos
    if game:
        mock_filter.first.return_value = game
    if player:
        session.get.return_value = player
    
    return mock_query, mock_filter
