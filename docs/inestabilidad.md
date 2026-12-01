# Bitácora de inestabilidad (flaky tests)

Una prueba inestable falla a veces sin que cambie el código. Es peor que no tener la prueba: el equipo aprende a ignorar el rojo. Aquí se registra cada caso encontrado en esta suite, su causa y cómo se corrigió.

## F-001: espera de recarga basada en `staleness_of` (corregido)

| | |
|---|---|
| Síntoma | `WebDriverException: unknown error: unhandled inspector error: Node with given id does not belong to the document` |
| Dónde | `BasePage.enviar()`, al enviar formularios (sobre todo en el registro, el módulo con más envíos) |
| Frecuencia antes | 8 fallas en 108 casos (4 corridas del módulo de registro, 7,4 %). En 3 corridas completas previas no apareció ninguna vez |
| Frecuencia después | 0 fallas en 135 casos (5 corridas del módulo) |
| Entorno | Windows 11, Chrome 157 headless, Selenium 4.54 |

**Causa:** para no leer los mensajes de la página anterior, `enviar()` guardaba el `<html>` actual, hacía clic y esperaba con `EC.staleness_of(html)`. Esa condición consulta el nodo viejo y solo reconoce la excepción `StaleElementReferenceException`. Si la consulta cae justo durante la navegación, Chrome responde con otro error ("Node with given id does not belong to the document"). La condición no lo atrapa y la espera aborta.

**Por qué no salió al principio:** depende del instante exacto en que se cruzan la consulta y la navegación. Por eso tres corridas completas pasaron limpias. Una sola ejecución verde no prueba que una suite sea estable.

**Corrección:** antes del clic se marca la página con `window.__qaPaginaAnterior = true`, y después se espera a que el documento nuevo no tenga la marca y que `document.readyState` sea `complete`. No se consulta ningún nodo de la página vieja, y los errores transitorios del driver durante la navegación se ignoran en la espera (`ignored_exceptions`).

**Lo que no se hizo, a propósito:** agregar `time.sleep()` o reintentar la prueba completa (`pytest-rerunfailures`). Las dos cosas esconden el síntoma, hacen la suite más lenta y la causa sigue ahí.

**Cómo se detecta a futuro:** la vista `v_casos_inestables` (en `db/schema.sql`) marca todo caso que cambia de resultado entre ejecuciones consecutivas. Por eso conviene cargar cada corrida del CI.
