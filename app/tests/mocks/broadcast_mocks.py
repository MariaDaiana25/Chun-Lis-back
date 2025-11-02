from contextlib import contextmanager
from unittest.mock import patch


@contextmanager
def patch_broadcast():
    """Context manager para parchear app.utils.websockets_manager.manager.broadcast.

    Uso:
        with patch_broadcast():
            # test body

    Devuelve un parche activo dentro del bloque.
    """
    with patch("app.utils.websockets_manager.manager.broadcast") as mocked:
        yield mocked


def get_broadcast_patch():
    """Devuelve el objeto patch para usar con 'with' si se prefiere:

    with get_broadcast_patch() as b:
        ...

    Es un simple alias para mantener compatibilidad con distintos estilos.
    """
    return patch("app.utils.websockets_manager.manager.broadcast")
