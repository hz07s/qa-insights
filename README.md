# qa-insights

Pipeline de calidad de punta a punta: **pruebas automatizadas → resultados en SQL → métricas que explican el impacto**.

No basta con encontrar un bug: hay que medirlo y comunicarlo. Este proyecto prueba una aplicación web real (MediResist, un sistema de reserva de citas médicas en Flask) con Selenium y pytest, guarda cada ejecución en una base de datos y calcula la tasa de aprobación, las fallas por módulo, las pruebas inestables y los defectos abiertos, listos para un dashboard en Power BI.

[![tests](https://github.com/hz07s/qa-insights/actions/workflows/tests.yml/badge.svg)](https://github.com/hz07s/qa-insights/actions/workflows/tests.yml)

## Resultados

| | |
|---|---|
| Casos automatizados | **81**: 45 E2E (Selenium), 29 de API/HTTP y 7 unitarios |
| Técnicas de diseño | particiones de equivalencia, valores límite, transición de estados, error guessing y pruebas de seguridad |
| Defectos reales encontrados | **3** en el SUT ([reportes](docs/defectos.md)): 1 de severidad alta, 1 de seguridad y 1 de requisitos |
| Pruebas inestables | 2 problemas de la propia suite diagnosticados y corregidos de raíz: una carrera de navegación y un clic que fallaba solo en el CI ([bitácora](docs/inestabilidad.md)) |
| Duración | ≈ 1 min la suite completa (Chrome headless) |
| Estabilidad | 3 corridas completas seguidas: 0 fallas, 0 casos inestables |

### Defectos encontrados

| Id | Defecto | Severidad |
|---|---|---|
| BUG-001 | Un horario cancelado aparece "Libre" pero nunca más se puede reservar: la restricción única de la tabla ignora el estado de la cita | Alta |
| BUG-002 | El bloqueo por intentos fallidos se evade enviando otra cabecera `X-Forwarded-For` | Media (seguridad) |
| BUG-003 | El registro rechaza nombres con tildes (José, María): la regla venía mal definida desde la especificación | Media |

Cada defecto tiene una prueba `xfail(strict=True)` que lo reproduce. Si alguien lo corrige, la prueba pasa y el CI avisa para cerrarlo.

## Arquitectura

```mermaid
flowchart LR
    subgraph Pruebas
        E2E["E2E · Selenium<br/>Page Object Model"]
        API["API · requests"]
        U["Unitarias"]
    end
    SUT["MediResist<br/>(Flask, SQLite temporal)"]
    E2E --> SUT
    API --> SUT
    Pruebas -->|JUnit XML<br/>+ módulo/técnica| L["qa-insights cargar"]
    L --> DB[("SQLite<br/>esquema estrella")]
    DB --> V["Vistas SQL<br/>tasa, fallas, flaky"]
    V --> CSV["CSV"] --> PBI["Power BI"]
    DB --> R["qa-insights resumen<br/>(resumen del CI)"]
```

- **SUT aislado:** pytest levanta MediResist en un hilo con una base temporal. Cada ejecución parte de datos limpios y no hay nada que instalar aparte.
- **Datos sin choques:** cada prueba crea su propio paciente y recibe horarios exclusivos, así el resultado no depende del orden de ejecución.
- **Metadatos:** cada caso declara su `modulo` y su `tecnica`, que viajan en el JUnit XML hasta la base de datos.
- **Métricas en SQL:** [`db/schema.sql`](db/schema.sql) define las vistas. La de pruebas inestables usa la función ventana `LAG` para contar los cambios de resultado entre ejecuciones consecutivas.

## Cómo ejecutarlo

Requisitos: [uv](https://docs.astral.sh/uv/) y Google Chrome.

```bash
git clone --recurse-submodules https://github.com/hz07s/qa-insights.git
cd qa-insights
uv sync

uv run pytest                                   # toda la suite (headless)
uv run pytest tests/api                         # solo API, sin navegador
HEADLESS=0 uv run pytest tests/e2e/test_auth.py # ver el navegador

# reportes + métricas
uv run pytest --junitxml=reports/junit.xml --html=reports/reporte.html --self-contained-html
uv run qa-insights cargar reports/junit.xml
uv run qa-insights resumen
uv run qa-insights exportar                     # CSV para Power BI en data/export/
```

En GitHub Actions cada push corre el lint y la suite completa, publica el resumen de métricas en la página de la ejecución y guarda los reportes HTML, los JUnit y los CSV como artefactos.

## Estructura

```
tests/
  pages/        Page Objects (BasePage con esperas explícitas, Login, Registro, Panel)
  e2e/          flujos de usuario en el navegador
  api/          reglas de negocio y seguridad validadas en el servidor
  unit/         pruebas del propio cargador de métricas
  support/      datos de prueba y cliente HTTP con manejo de CSRF
src/qa_insights/  cargador JUnit → SQLite, resumen y exportación
db/schema.sql     tablas y vistas de métricas
docs/             defectos, bitácora de inestabilidad y guía de Power BI
sut/mediresist    aplicación bajo prueba (submódulo)
```

## Decisiones técnicas

- **Probar el servidor, no solo la UI.** La interfaz solo ofrece horas válidas, pero cualquiera puede enviar un POST. Las pruebas de API comprueban que el backend aplica las reglas por su cuenta: horarios, almuerzo, CSRF y acceso a citas ajenas (IDOR).
- **Esperas explícitas, nunca `sleep`.** Cuando apareció una prueba inestable no se agregó un reintento: se encontró la causa (una carrera entre la navegación y `staleness_of` en Chrome 157) y se corrigió. Antes fallaban 8 de 108 casos; después, 0 de 135.
- **`xfail(strict=True)` para defectos conocidos.** El CI queda en verde sin esconder el defecto, y avisa cuando se corrige.
- **Esquema estrella.** `resultado` es la tabla de hechos; `ejecucion`, `caso` y `defecto` son las dimensiones. Es el modelo que Power BI espera.

## Próximos pasos

- [ ] Dashboard en Power BI ([guía](docs/power-bi.md)) con capturas en este README.
- [ ] Colección de Postman y Newman para la API.
- [ ] Acumular el historial del CI para ver la tendencia real de la tasa de aprobación.

---

<sub>Sistema bajo prueba: MediResist, desarrollado en grupo para el curso de Pruebas de Software (Ingeniería de Sistemas, UNSA). Este repositorio contiene solo el trabajo de QA.</sub>
