from sqlalchemy.orm.attributes import flag_modified as _flag_modified

def safe_flag_modified(obj, attr: str) -> None:
    # Marca cambios en columnas JSON solo si es una instancia instrumentada de SQLAlchemy.
    try:
        if hasattr(obj, "_sa_instance_state"):
            _flag_modified(obj, attr)
    except Exception:
        pass