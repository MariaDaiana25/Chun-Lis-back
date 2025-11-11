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

## **Cómo medir COVERAGE de los tests **

Ejecuta los tests con coverage desde la raíz del proyecto:

pytest --cov=app
