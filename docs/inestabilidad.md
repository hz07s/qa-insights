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

## F-002: clic interceptado solo en el CI (corregido)

| | |
|---|---|
| Síntoma | `ElementClickInterceptedException: element click intercepted: Element is not clickable at point (675, 847)` |
| Dónde | Los 27 casos de registro, **solo en GitHub Actions** (Ubuntu, Chrome 158). En Windows pasaban todos |
| Evidencia | La captura automática de la falla (`reports/capturas/`, en los artefactos del CI) mostró que en Linux el área visible es más baja y el botón "Registrarme" quedaba fuera de pantalla |

**Causa:** Bootstrap 5 activa `scroll-behavior: smooth` en `:root`. Selenium desplaza la página hasta el botón y hace clic, pero con el desplazamiento suave la página todavía se está moviendo y el clic cae sobre otro elemento. En Windows el formulario entraba completo en pantalla y no hacía falta desplazar, por eso no se veía.

**Intento de reproducción local:** con ventanas de 760 y 600 px en Windows no se reprodujo. El entorno del CI era la única fuente confiable, y la captura automática fue la que permitió diagnosticarlo sin poder reproducirlo.

**Corrección:** `BasePage.clic()` lleva el elemento al centro con `scrollIntoView({block: 'center', behavior: 'instant'})`, que ignora el desplazamiento suave, y recién entonces espera a que sea clicable. Además, la variable `VENTANA` (por ejemplo `VENTANA=1366,600`) permite probar otros tamaños.

**Lección:** que pase en tu máquina no basta. Hay que correr la suite en el CI desde el primer día y guardar evidencia (capturas, reportes) de cada falla.
