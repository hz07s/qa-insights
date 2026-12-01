# qa-insights

Proyecto de portafolio (QA + datos) del usuario: pruebas automatizadas sobre MediResist → resultados en SQLite → métricas de calidad → dashboard en Power BI.

## Stack
- Python 3.13 con uv. Selenium 4 (Chrome headless; Selenium Manager resuelve el driver), pytest, requests y pytest-html.
- SUT: MediResist (Flask), submódulo en `sut/mediresist`. **No se modifica** desde este repo: los defectos se reportan, no se corrigen aquí.
- Métricas: `src/qa_insights` (CLI `qa-insights`), esquema en `db/schema.sql`.

## Comandos
- Instalar: `git submodule update --init` y `uv sync`
- Pruebas: `uv run pytest` (ver el navegador: `$env:HEADLESS="0"; uv run pytest tests/e2e`)
- Con reportes: `uv run pytest --junitxml=reports/junit.xml --html=reports/reporte.html --self-contained-html`
- Métricas: `uv run qa-insights cargar reports/junit.xml`, luego `resumen` y `exportar`
- Lint: `uv run ruff check .` y `uv run ruff format .`

## Convenciones
- Todo caso lleva `@pytest.mark.modulo(...)` y `@pytest.mark.tecnica(...)`: alimentan las métricas.
- Page Object Model en `tests/pages/`. Sin `time.sleep` ni esperas implícitas: solo esperas explícitas. Los formularios se envían con `BasePage.enviar()` (ver `docs/inestabilidad.md`).
- Datos aislados: `paciente` crea un usuario único y `asignador` entrega horarios y días sin choques.
- Un defecto real del SUT = prueba `xfail(strict=True, reason="BUG-00X: ...")` + fila en `docs/defectos.csv` + reporte en `docs/defectos.md`.
- Nombres y mensajes en español; código idiomático en Python.
- Commits con el correo noreply de GitHub (ya configurado en el repo).

## Objetivo de aprendizaje
El usuario debe poder defender todo en una entrevista: explica el porqué de cada decisión. La fase C (Power BI) la construye el usuario siguiendo `docs/power-bi.md`; no generes el `.pbix`.
