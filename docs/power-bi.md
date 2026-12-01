# Guía: dashboard de calidad en Power BI (fase C)

Este paso lo construyes tú: es lo que vas a defender en la entrevista. La guía te dice qué hacer y por qué, no te da el `.pbix` hecho.

## 0. Requisitos
- Power BI Desktop (gratis, solo Windows): `winget install Microsoft.PowerBI`.
- Datos: `uv run qa-insights exportar` genera los CSV en `data/export/`. Antes carga varias ejecuciones; con una sola no hay tendencia.

## 1. Importar (Power Query)
1. *Obtener datos → Texto/CSV*: importa `ejecucion`, `caso`, `resultado` y `defecto`. Las vistas `v_*` son para validar tus números, no para el modelo.
2. En Power Query revisa los tipos: `iniciada_en` como **Fecha/hora con zona**, `duracion_s` como **decimal** y los ids como **entero**.
3. En `ejecucion` agrega una columna `Fecha = DateTime.Date([iniciada_en])` para agrupar por día.

## 2. Modelo estrella
`resultado` es la tabla de **hechos** (una fila por caso y ejecución). Las demás son **dimensiones**:

```
caso (1) ──< resultado >── (1) ejecucion
                │
defecto ── se relaciona por caso.modulo (opcional, de muchos a muchos: déjalo para después)
```

- `resultado[caso_id]` → `caso[id]`, de muchos a uno, con filtro en una sola dirección.
- `resultado[ejecucion_id]` → `ejecucion[id]`, de muchos a uno.

Pregunta típica de entrevista: *¿por qué un esquema estrella?* Porque los filtros fluyen de las dimensiones a los hechos, las medidas se calculan una sola vez y el modelo es más rápido y fácil de leer.

## 3. Medidas DAX (escríbelas tú y entiende cada una)

```DAX
Casos ejecutados = COUNTROWS ( FILTER ( resultado, resultado[estado] <> "omitido" ) )

Aprobados = CALCULATE ( COUNTROWS ( resultado ), resultado[estado] = "aprobado" )

Fallidos = CALCULATE ( COUNTROWS ( resultado ), resultado[estado] IN { "fallido", "error" } )

Defectos conocidos = CALCULATE ( COUNTROWS ( resultado ), resultado[estado] = "defecto_conocido" )

Tasa de aprobación = DIVIDE ( [Aprobados], [Casos ejecutados] )

Tasa de falla = DIVIDE ( [Fallidos], [Casos ejecutados] )

Duración media (s) = AVERAGE ( resultado[duracion_s] )

Defectos abiertos = CALCULATE ( COUNTROWS ( defecto ), defecto[estado] = "abierto" )
```

Formatea las tasas como porcentaje. **Medida vs. columna calculada**: una medida se evalúa en el contexto del filtro (por módulo, por fecha, etc.); una columna se calcula fila por fila al refrescar y ocupa memoria. Las tasas siempre van como medidas.

## 4. Página 1: Resumen
- Tarjetas: Tasa de aprobación (última ejecución), Casos ejecutados, Defectos abiertos, Duración total.
- Gráfico de líneas: Tasa de aprobación por `ejecucion[iniciada_en]` (la **tendencia**).
- Barras apiladas: Aprobados, Fallidos y Defectos conocidos por `caso[modulo]`.
- Segmentadores: `ejecucion[origen]` (local/ci) y `caso[tipo]` (e2e/api/unit).

## 5. Página 2: Diseño y riesgo
- Matriz `caso[modulo]` × `caso[tecnica]` con el conteo de casos: muestra la cobertura del diseño y qué técnica usaste en cada módulo.
- Tabla de defectos: id, título, severidad, prioridad y estado, con formato condicional por severidad.
- Barras: duración media por `caso[tipo]`. Así se ve cuánto cuesta un E2E frente a una prueba de API, y sirve para decidir qué automatizar en cada nivel.

## 6. Valida tus números
Compara las tarjetas con `uv run qa-insights resumen` y con los CSV `v_resumen_ejecucion` y `v_fallas_por_modulo`. Si no coinciden, el error está en una relación o en un filtro: encontrarlo es parte del aprendizaje.

## 7. Publicar en el portafolio
- Guarda el archivo como `dashboard/qa-insights.pbix` (se versiona).
- Exporta a PDF (*Archivo → Exportar → PDF*) y toma capturas de las 2 páginas en `docs/img/`.
- Agrega las capturas al README y 2 o 3 hallazgos escritos en una línea cada uno.
- *Publicar en la web* necesita una cuenta de trabajo o escuela. Prueba con tu correo de UNSA; si no te deja, bastan las capturas y el PDF.
