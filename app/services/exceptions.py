class GameError(Exception):
    def __init__(self, message, code=400, data=None):
        """Excepción de negocio para la aplicación.

        message: str - mensaje de error legible
        code: int - código HTTP sugerido
        data: dict|None - payload adicional para enviar al cliente (opcional)
        """
        super().__init__(message)
        self.code = code
        self.data = data