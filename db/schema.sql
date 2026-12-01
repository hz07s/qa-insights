-- Modelo de metricas de calidad (SQLite).
-- Hechos: resultado (una fila por caso y ejecucion).
-- Dimensiones: ejecucion, caso, defecto.  -> esquema estrella listo para Power BI.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS ejecucion (
    id            INTEGER PRIMARY KEY,
    iniciada_en   TEXT    NOT NULL,           -- ISO 8601
    origen        TEXT    NOT NULL DEFAULT 'local' CHECK (origen IN ('local', 'ci')),
    commit_sha    TEXT,
    rama          TEXT,
    duracion_s    REAL    NOT NULL,
    archivo       TEXT    NOT NULL,
    UNIQUE (iniciada_en, archivo)             -- cargar dos veces el mismo XML no duplica
);

CREATE TABLE IF NOT EXISTS caso (
    id       INTEGER PRIMARY KEY,
    nodeid   TEXT NOT NULL UNIQUE,            -- tests/e2e/test_auth.py::test_x[param]
    archivo  TEXT NOT NULL,
    nombre   TEXT NOT NULL,
    funcion  TEXT NOT NULL,                   -- nombre sin parametros: agrupa parametrizados
    tipo     TEXT NOT NULL,                   -- e2e | api
    modulo   TEXT NOT NULL,
    tecnica  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS resultado (
    ejecucion_id INTEGER NOT NULL REFERENCES ejecucion (id) ON DELETE CASCADE,
    caso_id      INTEGER NOT NULL REFERENCES caso (id),
    estado       TEXT    NOT NULL CHECK (
                     estado IN ('aprobado', 'fallido', 'error', 'omitido', 'defecto_conocido')
                 ),
    duracion_s   REAL    NOT NULL,
    mensaje      TEXT,
    PRIMARY KEY (ejecucion_id, caso_id)
);

CREATE TABLE IF NOT EXISTS defecto (
    id           TEXT PRIMARY KEY,            -- BUG-001
    titulo       TEXT NOT NULL,
    modulo       TEXT NOT NULL,
    severidad    TEXT NOT NULL CHECK (severidad IN ('baja', 'media', 'alta', 'critica')),
    prioridad    TEXT NOT NULL CHECK (prioridad IN ('baja', 'media', 'alta', 'critica')),
    tipo         TEXT NOT NULL,
    estado       TEXT NOT NULL,
    caso         TEXT,                        -- nodeid (o prefijo) de la prueba que lo reproduce
    detectado_en TEXT NOT NULL
);

-- ----------------------------------------------------------------- vistas

-- Tasa de aprobacion por ejecucion. Los defectos conocidos no cuentan como
-- fallas nuevas, pero si se informan aparte.
CREATE VIEW IF NOT EXISTS v_resumen_ejecucion AS
SELECT e.id                                                    AS ejecucion_id,
       e.iniciada_en,
       e.origen,
       e.commit_sha,
       COUNT(*)                                                AS total,
       SUM(r.estado = 'aprobado')                              AS aprobados,
       SUM(r.estado IN ('fallido', 'error'))                   AS fallidos,
       SUM(r.estado = 'defecto_conocido')                      AS defectos_conocidos,
       SUM(r.estado = 'omitido')                               AS omitidos,
       ROUND(100.0 * SUM(r.estado = 'aprobado')
             / NULLIF(SUM(r.estado <> 'omitido'), 0), 1)       AS tasa_aprobacion_pct,
       ROUND(e.duracion_s, 1)                                  AS duracion_s
FROM ejecucion e
JOIN resultado r ON r.ejecucion_id = e.id
GROUP BY e.id;

-- Fallas por modulo en todo el historial.
CREATE VIEW IF NOT EXISTS v_fallas_por_modulo AS
SELECT c.modulo,
       COUNT(DISTINCT c.id)                                    AS casos,
       COUNT(*)                                                AS ejecuciones_de_casos,
       SUM(r.estado IN ('fallido', 'error'))                   AS fallas,
       SUM(r.estado = 'defecto_conocido')                      AS defectos_conocidos,
       ROUND(100.0 * SUM(r.estado IN ('fallido', 'error'))
             / COUNT(*), 2)                                    AS tasa_falla_pct
FROM resultado r
JOIN caso c ON c.id = r.caso_id
GROUP BY c.modulo;

-- Pruebas inestables (flaky): casos que cambian de resultado entre ejecuciones
-- consecutivas sin que sea un defecto conocido. Usa la funcion ventana LAG.
CREATE VIEW IF NOT EXISTS v_casos_inestables AS
WITH secuencia AS (
    SELECT r.caso_id,
           r.estado,
           LAG(r.estado) OVER (PARTITION BY r.caso_id ORDER BY e.iniciada_en) AS estado_anterior
    FROM resultado r
    JOIN ejecucion e ON e.id = r.ejecucion_id
    WHERE r.estado IN ('aprobado', 'fallido', 'error')
)
SELECT c.nodeid,
       c.modulo,
       COUNT(*)                                                AS ejecuciones,
       SUM(estado_anterior IS NOT NULL AND estado <> estado_anterior) AS cambios,
       ROUND(100.0 * SUM(estado = 'aprobado') / COUNT(*), 1)   AS tasa_aprobacion_pct
FROM secuencia s
JOIN caso c ON c.id = s.caso_id
GROUP BY c.id
HAVING cambios > 0
ORDER BY cambios DESC;

-- Cobertura del diseño: cuantos casos aporta cada tecnica a cada modulo.
CREATE VIEW IF NOT EXISTS v_casos_por_tecnica AS
SELECT modulo, tecnica, tipo, COUNT(*) AS casos
FROM caso
GROUP BY modulo, tecnica, tipo;

-- Duracion media por tipo de prueba (e2e vs api) en la ultima ejecucion.
CREATE VIEW IF NOT EXISTS v_duracion_por_tipo AS
SELECT c.tipo,
       COUNT(*)                         AS casos,
       ROUND(AVG(r.duracion_s), 3)      AS media_s,
       ROUND(SUM(r.duracion_s), 1)      AS total_s
FROM resultado r
JOIN caso c ON c.id = r.caso_id
WHERE r.ejecucion_id = (SELECT MAX(id) FROM ejecucion)
GROUP BY c.tipo;
