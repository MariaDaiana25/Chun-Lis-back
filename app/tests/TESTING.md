# TESTING — Informe técnico


Documento técnico que describe la organización, convenciones y prácticas de testing en este repositorio. Está pensado como referencia para desarrolladores que deban añadir o mantener tests.

Alcance
-------

- Convenciones y estructura para tests unitarios relacionados con los helpers de servicios (principalmente en `app/services/helpers`).
- Ubicaciones de fixtures, mocks y factories centralizadas.
- Recomendaciones para distinguir unit tests de integration tests.

Resumen de cambios aplicados
---------------------------

- Reorganización de tests por dominio funcional (por ejemplo: `play`, `steal`, `validation`).
- Centralización de fixtures y factories en `app/tests/conftest.py` y `app/tests/mocks/`.
- Sustitución de placeholders por tests deterministas en rutas críticas (p. ej. ramas Ariadne, reposición de mano).
- Eliminación de duplicados y normalización de nombres de archivos de test.

Estructura del repositorio:
-----------------------------------------------

- Fixtures compartidas: `app/tests/conftest.py`
- Mocks y factories: `app/tests/mocks/`
- Tests unitarios agrupados por tema: `app/tests/unit/services/helpers/<tema>/`
- Tests de integración (cuando aplican): `app/tests/integration/` o archivos marcados con `@pytest.mark.integration`

Convenciones y buenas prácticas:
----------------------------------------------

1. Nombres y organización
   - Archivo: `test_<comportamiento>.py`.
   - Carpeta por dominio funcional: p.ej. `play`, `steal`, `validation`.

2. Fixtures y reutilización
   - Declarar fixtures reutilizables en `app/tests/conftest.py`.
   - Reusar factories desde `app/tests/mocks/` para evitar setups duplicados.

3. Aislamiento y mocks
   - Mockear efectos externos (websockets, BD, servicios externos) con objetos en `app/tests/mocks/`.
   - En unit tests, mockear interacciones I/O para mantener ejecución determinista.

4. Aserciones y robustez
   - Preferir comprobaciones estructurales (listas, sets, códigos, estados) sobre comparaciones textuales exactas.

5. Diferenciación Unit
   - Tests unitarios: `app/tests/unit/`.

Guía rápida para contribuir un test (técnica)
-----------------------------------------

1. Identificar el dominio funcional y la carpeta destino bajo `app/tests/unit/services/helpers/`.
2. Crear `test_<comportamiento>.py` y reutilizar fixtures/factories de `conftest.py` y `app/tests/mocks/`.
3. Mockear únicamente lo necesario. Mantener el test breve y determinista.
4. Añadir comentarios breves explicando el caso cuando sea necesario.

Notas de mantenimiento
---------------------

- Consolidar fixtures duplicadas en `conftest.py` cuando se detecten patrones repetidos.
- Al introducir tests de integración, documentar las dependencias externas y marcarlos apropiadamente.
- Revisar y actualizar `app/tests/mocks/` si cambian las interfaces de servicios externos.

Referencias
----------

- Principios consultados: "Writing Pretty Code — Testing" (patrones y criterios organizativos usados como referencia).

