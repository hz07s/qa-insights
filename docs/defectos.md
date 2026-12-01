# Reportes de defectos: MediResist

Defectos encontrados con la suite automatizada. Los datos estructurados están en [`defectos.csv`](defectos.csv), que el cargador de métricas también importa. Cada defecto tiene una prueba marcada `xfail(strict=True)` que lo reproduce.

**Severidad** = impacto técnico en el sistema. **Prioridad** = urgencia de corregirlo para el negocio.

---

## BUG-001: Un horario cancelado aparece "Libre" pero no se puede volver a reservar

| Campo | Valor |
|---|---|
| Módulo | Cancelación / Reservas |
| Severidad / Prioridad | **Alta / Alta** |
| Tipo | Funcional (integridad de datos) |
| Prueba | `tests/api/test_hallazgos.py::test_horario_cancelado_se_puede_volver_a_reservar` |

**Pasos para reproducir**
1. El paciente A reserva con el Dr. Juan Perez un día hábil a las 10:30.
2. El paciente A cancela esa cita.
3. `GET /api/availability` para ese médico y fecha: las 10:30 figura como `Libre`.
4. El paciente B intenta reservar ese mismo horario.

**Resultado esperado:** la reserva del paciente B se registra.
**Resultado obtenido:** "Ya existe una cita en ese horario."

**Causa probable:** en `models.py`, la restricción `uq_cita_medico_fecha_hora` es única sobre `(medico_id, fecha, hora)` sin considerar `estado`. Cancelar no borra la fila, solo cambia `estado` a `cancelada`, así que la fila sigue ocupando el horario. La disponibilidad sí filtra por `estado = 'programada'`, y por eso la UI y la base de datos se contradicen.

**Impacto:** cada cancelación hace que el horario se pierda para siempre: el médico deja de atender en ese bloque y el paciente ve un horario "libre" que falla al reservarlo.

**Sugerencia:** usar un índice único parcial (`WHERE estado = 'programada'`) o borrar o archivar la cita al cancelarla.

---

## BUG-002: El bloqueo por IP se evade cambiando la cabecera X-Forwarded-For

| Campo | Valor |
|---|---|
| Módulo | Autenticación |
| Severidad / Prioridad | **Media / Alta** |
| Tipo | Seguridad (OWASP A07: fallas de identificación y autenticación) |
| Prueba | `tests/api/test_hallazgos.py::test_bloqueo_por_ip_no_se_evade_con_x_forwarded_for` |

**Pasos para reproducir**
1. Desde un mismo cliente, hacer 3 logins fallidos con 3 emails distintos. La IP queda bloqueada.
2. Un cuarto intento responde "Demasiados intentos. Espere 5 minutos.", que es lo correcto.
3. Repetir el intento con la cabecera `X-Forwarded-For: 203.0.113.77`.

**Resultado esperado:** sigue bloqueado; el cliente es el mismo.
**Resultado obtenido:** el login se procesa ("Email o contraseña incorrectos.") y se puede seguir probando contraseñas.

**Causa probable:** `_get_client_key()` usa `request.headers.get("X-Forwarded-For", ...)`, una cabecera que controla el cliente, sin verificar que provenga de un proxy de confianza.

**Impacto:** un atacante puede probar contraseñas contra muchas cuentas sin límite (*credential stuffing*) rotando la cabecera. El bloqueo por email sigue funcionando, pero solo protege una cuenta a la vez.

**Sugerencia:** usar `request.remote_addr`, o `ProxyFix` de Werkzeug configurado con el número real de proxies.

---

## BUG-003: El registro rechaza nombres con tildes

| Campo | Valor |
|---|---|
| Módulo | Registro |
| Severidad / Prioridad | **Media / Media** |
| Tipo | Usabilidad / defecto de requisitos |
| Prueba | `tests/api/test_hallazgos.py::test_registro_acepta_nombres_con_tildes` |

**Pasos para reproducir:** registrarse con nombre "José Pérez" o "María Gómez" y el resto de datos válidos.

**Resultado esperado:** el registro es exitoso.
**Resultado obtenido:** "El nombre solo puede contener letras y espacios."

**Causa probable:** `NAME_RE = ^[A-Za-zÑñ ]+$` en `validators.py`. El origen está en la especificación (`documento_tecnico.md`: "Letras y espacios (incluye Ñ/ñ)"), que no contempló las vocales acentuadas. Es un **defecto de requisitos**, no solo de código: la implementación cumple una regla que estaba mal definida.

**Impacto:** una parte importante de los pacientes en Perú no puede registrarse con su nombre real o tiene que escribirlo mal.

**Sugerencia:** aceptar letras Unicode (`[^\W\d_]` con `re.UNICODE`) más espacios, apóstrofo y guion, y actualizar la tabla de particiones del documento técnico.
