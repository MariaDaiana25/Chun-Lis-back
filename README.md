# Chun-Lis-back

## ¿Cómo correr el proyecto?

### **1. Crear entorno virtual**

```bash
python -m venv venv
```

# Linux/Mac

source venv/bin/activate

# Windows

venv\Scripts\activate

**2. Instalar dependencias**

pip install -r requirements.txt

**3. Ejecutar Servidor**

uvicorn app.main:app --reload

## **La API estará disponible en: **

URL Base: http://127.0.0.1:8000

Documentación Interactiva SWAGGER: http://127.0.0.1:8000/docs

## **Como correr TESTS **

pytest app/tests

## **Cómo medir COVERAGE de los tests**

1. Instala la extensión de coverage para pytest:
   ```bash
   pip install pytest-cov
   ```

2. Ejecuta los tests con coverage desde la raíz del proyecto:
   ```bash
   pytest --cov=app
   ```
   (Reemplaza `app` por el nombre de tu carpeta principal si es distinto.)

3. Para ver un reporte HTML:
   ```bash
   pytest --cov=app --cov-report=html
   ```
   El reporte estará en la carpeta `htmlcov/index.html`.
