# Cuota restante y libro de coste: plan de implementación

> **Para agentes:** SUB-SKILL OBLIGATORIA: usar superpowers:subagent-driven-development o superpowers:executing-plans para llevar este plan tarea a tarea. Los pasos usan casillas (`- [ ]`).

**Objetivo:** mostrar cuánto queda de la ventana de 5 h y la semanal de cada herramienta, y guardar el coste por proyecto en un libro que no se pierde al borrar sesiones.

**Arquitectura:** un libro que solo se añade (`gestor/libro.py`) alimentado al listar sesiones; lectores de cuota por herramienta con una salida común (`gestor/cuota.py`); Claude Code la saca de su línea de estado (ajustes por sesión, como los ganchos de `vivo.py`), Codex de sus `rollout-*.jsonl`, OpenCode solo da gasto aproximado. Dos endpoints (`/api/cuota`, `/api/coste`) y una franja en la cabina.

**Tecnología:** Python con solo la biblioteca estándar, `unittest`, JS sin dependencias en `gestor/web/app.js`.

**Spec:** `docs/superpowers/specs/2026-12-19-cuota-y-libro-de-coste-design.md`

## Restricciones globales

- Solo biblioteca estándar de Python; ejecución de pruebas: `cd ~/Projects/Gestor && python3 -m unittest discover -s tests -t .` (hoy 431 en verde, no puede bajar).
- Sin dato fiable se muestra «sin datos»: nunca un porcentaje inventado ni uno cuyo `resets_at` ya pasó.
- El libro solo se añade; nunca se reescribe ni se borra. Ruta por defecto `~/.local/share/gestor/libro.jsonl` (campo `datos` de `Configuracion`).
- No se tocan los ajustes personales del usuario: la línea de estado va por `claude --settings` de cada sesión.
- Toda prueba nueva se ve fallar antes de dar el código por bueno (regla de la bóveda).

## Review Focus

- Libro con la misma sesión anotada varias veces y coste que baja (se ignora la bajada: vale el máximo).
- Dos procesos anotando a la vez: una línea por escritura, sin mezclarse.
- Línea corrupta o a medias en el libro (por un corte): se salta, no tumba el panel.
- Cuota con `rate_limits` ausente, solo una ventana, o `resets_at` pasado: «sin datos» de esa ventana.
- Rollout de Codex con `rate_limits: null` al final: se busca hacia atrás; rollout enorme: se lee solo la cola.
- Sesión de Claude lanzada sin Pro/Max (sin `rate_limits`): el panel no falla.

---

### Tarea 1: El libro de coste

**Archivos:**
- Crear: `gestor/libro.py`, `tests/test_libro.py`
- Modificar: `gestor/config.py` (campo `datos: Path = Path.home() / ".local" / "share" / "gestor"`; añadirlo a `_RUTAS`)

**Interfaces:**
- Produce: `class Libro(ruta)` con
  `anotar(proyecto: str, herramienta: str, sesion: str, coste: float | None, tokens: int | None, instante: float) -> bool` (True si añadió línea),
  `totales() -> dict[str, dict]` con `{proyecto: {"coste": float, "tokens": int, "por_mes": {"AAAA-MM": {"coste": float, "tokens": int}}, "sin_precio": bool}}`.
  Línea del fichero: `{"p","h","s","c","k","t"}` en JSON.

- [ ] **Paso 1: pruebas** en `tests/test_libro.py`, con carpeta temporal:
  `test_anota_y_suma_por_proyecto_y_mes`, `test_la_misma_sesion_cuenta_una_vez_con_su_maximo` (anotar 1.0 y luego 3.0 y luego 2.0 → total 3.0 y solo dos líneas en el fichero), `test_no_anota_si_no_sube` (devuelve False), `test_salta_las_lineas_rotas` (escribir a mano `{"p":` a medias entre dos buenas), `test_dos_hilos_no_mezclan_lineas` (20 hilos × 50 anotaciones; cada línea parsea), `test_coste_none_con_tokens_marca_sin_precio`.
- [ ] **Paso 2:** ejecutarlas: fallan por `ModuleNotFoundError: gestor.libro`.
- [ ] **Paso 3:** implementar `Libro`. Escritura con `os.open(..., O_APPEND)` y un solo `os.write` por línea (como `gancho.py`); la última lectura de cada (herramienta, sesión) se guarda en memoria al cargar. El mes sale de `instante` (hora local).
- [ ] **Paso 4:** pasan; ejecutar la suite entera.
- [ ] **Paso 5:** commit «Libro de coste que solo se añade».

### Tarea 2: Alimentar el libro desde las sesiones de Claude Code

**Archivos:**
- Modificar: `gestor/servidor.py` (`Panel.__init__`, `Panel.proyectos`, `Panel.proyecto`, `main`), `tests/test_herramientas.py` o `tests/test_servidor.py`

**Interfaces:**
- Consumes: `Libro.anotar`, `Sesion.id`, `Sesion.coste`, `Sesion.fecha` (`gestor/sesiones.py`).
- Produce: `Panel.libro: Libro`; `Panel.volcar(proyecto) -> None` (anota cada sesión de `self._sesiones(proyecto)` con `herramienta.nombre`, tokens `None`, instante = ahora); `Panel.volcar_todo() -> None` (todos los proyectos de `config.descubrir`). `proyectos()` y `proyecto()` llaman a `volcar` de lo que listan; `main` llama a `volcar_todo()` antes de servir.

- [ ] **Paso 1: pruebas** (con `ConServidor`): `test_listar_proyectos_anota_el_coste_en_el_libro`; `test_el_coste_sigue_en_el_libro_al_borrar_la_sesion` (listar, borrar el `.jsonl`, listar de nuevo, `totales()` igual); `test_volcar_todo_importa_lo_que_hay_al_arrancar`.
- [ ] **Paso 2:** verlas fallar (no existe `Panel.libro`).
- [ ] **Paso 3:** implementar; `Panel` recibe `libro=None` y crea `Libro(configuracion.datos / "libro.jsonl")`. Sesión con `coste is None` no se anota.
- [ ] **Paso 4:** suite entera en verde. Commit «El panel vuelca el coste de las sesiones al libro».

### Tarea 3: El tipo común de cuota y su caducidad

**Archivos:**
- Crear: `gestor/cuota.py`, `tests/test_cuota.py`

**Interfaces:**
- Produce:
  `@dataclass(frozen=True) class Ventana: porcentaje: float; reinicia: float` (epoch s);
  `@dataclass(frozen=True) class Cuota: cinco_horas: Ventana | None; semanal: Ventana | None; actualizada: float | None; nota: str | None`;
  `vigente(ventana: Ventana | None, ahora: float) -> Ventana | None` (None si `reinicia <= ahora`);
  `a_json(cuota: Cuota, ahora: float) -> dict` con `{"cinco_horas": {"porcentaje","reinicia"}|None, "semanal": …, "actualizada", "nota"}` ya filtrado por `vigente`.

- [ ] **Paso 1: pruebas:** `test_ventana_pasada_es_sin_datos`, `test_ventana_vigente_se_conserva`, `test_a_json_con_las_dos_ventanas_ausentes_lleva_la_nota`.
- [ ] **Paso 2:** fallan; **Paso 3:** implementar; **Paso 4:** pasan. Commit «Tipo común de cuota».

### Tarea 4: Cuota de Claude Code por su línea de estado

**Archivos:**
- Crear: `gestor/linea_de_estado.py` (script suelto como `gancho.py`: `python -I -S linea_de_estado.py <fichero_de_cuota>`), `tests/test_linea_de_estado.py`
- Modificar: `gestor/vivo.py` (`ajustes` y `preparar`), `gestor/herramientas/claude_code.py` y `base.py` (capacidad `cuota`), `tests/test_vivo.py`, `tests/test_herramientas.py`

**Interfaces:**
- Consumes: `cuota.Cuota`, `cuota.Ventana`.
- Produce:
  `linea_de_estado.main(argumentos, entrada=None) -> int`: lee el JSON de la entrada estándar; si trae `rate_limits`, escribe de forma atómica (fichero temporal + `os.replace`) `{"t": ahora, "five_hour": {"used_percentage","resets_at"}|null, "seven_day": …}` en el fichero; imprime `5 h 62 %` (o nada si no hay datos); sale siempre con 0.
  `vivo.ajustes(avisos, python, gancho, linea=None, cuota=None)`: si se dan `linea` y `cuota`, añade `"statusLine": {"type": "command", "command": shlex.join([python, "-I", "-S", linea, cuota])}`.
  `vivo.preparar(cache, python)` pasa `cuota = Path(cache)/"cuota"/"claude-code.json"` (creando la carpeta).
  `Capacidades.cuota: bool = False`; `ClaudeCode.capacidades.cuota = True`; `ClaudeCode.cuota(configuracion, ahora) -> Cuota` lee ese fichero.

- [ ] **Paso 1: pruebas:** del script: `test_guarda_las_dos_ventanas`, `test_sin_rate_limits_no_escribe_ni_falla`, `test_json_roto_sale_con_cero`, `test_solo_una_ventana`; de `vivo`: `test_los_ajustes_llevan_la_linea_de_estado`, `test_sin_linea_los_ajustes_son_los_de_antes`; de `ClaudeCode`: `test_cuota_lee_el_fichero`, `test_cuota_sin_fichero_es_sin_datos_con_nota` (la nota dice que hace falta una sesión Pro/Max abierta desde el panel). Ajustar el test de `declara_lo_que_ofrece` a `cuota=True`.
- [ ] **Paso 2:** verlas fallar. **Paso 3:** implementar. **Paso 4:** suite entera.
- [ ] **Paso 5: comprobación real:** lanzar `claude -p "di hola" --settings <ajustes>` no pinta línea de estado; abrir una sesión desde el panel (`gestor`), esperar la primera respuesta y mirar que `~/.cache/gestor/cuota/claude-code.json` aparece. Apuntar si no aparece (issue #45133) y dejar la nota en `docs/herramientas/claude-code.md`.
- [ ] **Paso 6:** commit «Cuota de Claude Code por la línea de estado de la sesión».

### Tarea 5: `/api/cuota`, `/api/coste` y la franja de la cabina

**Archivos:**
- Modificar: `gestor/servidor.py` (`Panel.cuotas()`, `Panel.costes()`, rutas GET en `_api`), `gestor/web/app.js` (franja en la cabina y suma por proyecto en la vista del proyecto), `tests/test_servidor.py`

**Interfaces:**
- Consumes: `cuota.a_json`, `Libro.totales`, `herramienta.cuota`.
- Produce: `GET /api/cuota` → `{"herramientas": [{"nombre", "cuota": a_json(...) | None, "gasto_5h": float | None}]}` (una entrada por herramienta de `_herramientas_de_sesion` con `capacidades.cuota` o con `gasto_5h`); `GET /api/coste` → `{"proyectos": Libro.totales()}`.

- [ ] **Paso 1: pruebas** de los dos endpoints con una herramienta falsa (`Falsa` de `test_herramientas.py`): cuota presente, ausente, y proyecto sin coste.
- [ ] **Paso 2:** verlas fallar; **Paso 3:** implementar los endpoints y la interfaz: en la cabina, una barra por ventana con «5 h: 62 % · reinicia 18:40» y «semana: 19 %», o «sin datos» con la nota; en la vista de proyecto, «Coste acumulado» (total y por mes, con «sin precio» si procede). Refresco cada 60 s con el mismo mecanismo que usa la cabina para lo demás.
- [ ] **Paso 4:** suite en verde. **Paso 5:** verlo en el navegador con la skill `grabar-prueba` (cabina con dato, con «sin datos», y tras borrar una sesión que el coste sigue). **Paso 6:** commit «Franja de cuota y coste acumulado en el panel».

### Tarea 6: Cuota y tokens de Codex desde sus rollouts

**Archivos:**
- Crear: `gestor/herramientas/codex_cuota.py`, `tests/test_codex_cuota.py`
- Modificar: `gestor/config.py` (campo `codex: Path = Path.home() / ".codex"`), `gestor/servidor.py` (`cuotas()` y `volcar`)

**Interfaces:**
- Produce:
  `leer_cuota(home: Path, ahora: float) -> Cuota`: busca el `rollout-*.jsonl` más reciente de `home/sessions/AAAA/MM/DD/`, lee solo su cola (hasta 1 MiB) y toma el último `token_count` con `rate_limits` no nulo (`primary` → cinco horas, `secondary` → semanal; `used_percent`, `resets_at`). Si no hay carpeta, fichero o campo reconocible: `Cuota(None, None, None, nota)` con el motivo.
  `uso_de_sesiones(home: Path) -> list[UsoCodex]` con `UsoCodex(sesion: str, proyecto_ruta: str, tokens: int, instante: float)`: el total acumulado más reciente de cada rollout (nunca la suma de `last_token_usage`), y la carpeta de trabajo de su evento `session_meta`.
- El panel anota esos tokens en el libro con `coste=None` bajo el proyecto cuya ruta coincide (los demás se ignoran).

- [ ] **Paso 1: pruebas** con rollouts de ejemplo escritos a mano según el formato descrito por la comunidad (`token_count` con `info.total_token_usage.total_tokens` y `rate_limits`): `test_ultima_cuota_no_nula` (el último evento tiene `null`), `test_ventana_pasada_es_sin_datos`, `test_sin_carpeta_dice_por_que`, `test_campo_desconocido_da_nota_y_no_falla`, `test_fichero_grande_solo_lee_la_cola`, `test_tokens_son_el_acumulado_y_no_la_suma`, `test_el_proyecto_sale_de_session_meta`.
- [ ] **Paso 2:** fallan; **Paso 3:** implementar; **Paso 4:** suite en verde.
- [ ] **Paso 5:** apuntar en `docs/herramientas/codex.md` («Qué queda sin comprobar») que el formato de rollout viene de fuentes de la comunidad y falta verlo con un Codex real; abrir esa tarea en la bóveda (`Tareas.md`).
- [ ] **Paso 6:** commit «Cuota y tokens de Codex desde sus rollouts».

### Tarea 7: Gasto de las últimas 5 horas en OpenCode

**Archivos:**
- Modificar: `gestor/herramientas/opencode.py`, `tests/test_opencode.py`, `gestor/servidor.py` (`cuotas()` rellena `gasto_5h`)

**Interfaces:**
- Produce: `OpenCode.gasto_5h(ahora: float, ejecutar=subprocess.run) -> float | None`: `opencode session list --format json`, y de las sesiones con `updated` (ms) en las últimas 5 h suma el `cost` de los mensajes del asistente de `opencode export <id>`. Aproximado: cuenta la sesión entera si se tocó en la ventana. Si la orden falla o no existe, `None`.

- [ ] **Paso 1: pruebas** con `ejecutar` falso: `test_suma_solo_sesiones_de_las_ultimas_5_horas`, `test_sin_opencode_es_none`, `test_salida_que_no_es_json_es_none`.
- [ ] **Paso 2–4:** fallar, implementar, suite en verde. **Paso 5:** el panel lo enseña como «gasto 5 h ≈ 1,20 $» sin barra; probar con el `opencode` real cuando se instale (tarea ya abierta en la bóveda).
- [ ] **Paso 6:** commit «Gasto aproximado de 5 h en OpenCode».

### Tarea 8: Documentación y bóveda

**Archivos:**
- Modificar: `docs/herramientas/claude-code.md`, `docs/herramientas/codex.md`, `docs/herramientas/opencode.md`, `docs/diseno.md` (al final: lo decidido), `~/Boveda/Proyectos/Gestor/Mapa.md` (tema → ruta para libro, cuota, línea de estado, lector de Codex)

- [ ] **Paso 1:** buscar con `grep` toda mención de «uso», «coste» y «cuota» en esos documentos y ponerla al día en el mismo commit.
- [ ] **Paso 2:** recomendar al usuario, sin cambiarlo, `cleanupPeriodDays` más alto en `~/.claude/settings.json` si quiere conservar los `.jsonl` (el libro ya guarda el coste).
- [ ] **Paso 3:** suite entera; commit «Documenta la cuota y el libro de coste». Cierre con `/bitacora` lo pide el usuario.
