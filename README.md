# Agatha Christie: Death on the Cards – Backend

**Grupo:** Chun-Lis  
**Institución:** Universidad Nacional de Córdoba (UNC)

API REST del juego de cartas **Agatha Christie: Death on the Cards**, desarrollada en equipo. Gestiona la lógica de negocio del juego, los endpoints, la persistencia de datos y la validación mediante pruebas automatizadas con medición de cobertura.

* **Repositorio Frontend:** [Ver repositorio de Frontend](https://github.com/MariaDaiana25/Chun-Lis-front)

## Tecnologías y herramientas

* **Backend:** Python, FastAPI, Uvicorn
* **Documentación:** OpenAPI / Swagger UI
* **Testing:** Pytest, Pytest-cov (cobertura de código)
* **Flujo de trabajo:** Git, Pull Requests y gestión de tickets en Jira

## Cómo ejecutar el proyecto localmente

### 1. Crear y activar el entorno virtual

```bash
python -m venv venv
```

* **Linux / Mac:**
  ```bash
  source venv/bin/activate
  ```
* **Windows:**
  ```bash
  venv\Scripts\activate
  ```

### 2. Instalar dependencias

```bash
pip install -r requirements.txt
```

### 3. Ejecutar el servidor

```bash
uvicorn app.main:app --reload
```

La API quedará disponible en:
* **URL Base:** `http://127.0.0.1:8000`
* **Documentación interactiva (Swagger):** `http://127.0.0.1:8000/docs`

## Tests y cobertura

Ejecutar la suite de pruebas automatizadas:

```bash
pytest app/tests
```

Medir el coverage desde la raíz del proyecto:

```bash
pytest --cov=app
```
