# Claude Code: qué usa el Gestor de él

Fase 0 del plan de varias herramientas: lo que el Gestor necesita de un agente de terminal, escrito
para Claude Code (la única integración que existe hoy). Es la plantilla con la que se investigan
Codex y OpenCode. Comprobado con Claude Code 2.1.352 (`claude --help` y las pruebas con el
`claude` de verdad, `herramientas/navegador/real.mjs`).

## Capacidades que el panel ofrece y de qué dependen

1. **Abrir una sesión nueva en la terminal del panel** (`lanzador.py`, `terminales.py`).
   Orden: `claude --add-dir <bóveda> --append-system-prompt-file <resumen>` y, si procede,
   `--settings <ganchos>`. Pide: pasar instrucciones adicionales por fichero, abrir una carpeta extra y
   arrancar interactivo en una terminal (pty).
2. **Reanudar** una sesión: `--resume <id>`. Pide: poder retomar una conversación por identificador.
3. **Nombrar** la sesión: `-n <nombre>`.
4. **Listar sesiones y medir su contexto y coste** (`sesiones.py`): lee los registros de
   `~/.claude/projects/<ruta con no alfanuméricos → «-»>/<id>.jsonl`. Cada línea es un objeto con
   `type` (`user`/`assistant`), `message.usage` (`input_tokens`, `cache_creation_input_tokens`,
   `cache_read_input_tokens`), `timestamp`, rama y modelo. Pide: un registro local legible y estable.
5. **«En vivo»** (`gancho.py`, `vivo.py`): ganchos que Claude Code ejecuta por suceso
   (`SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `PostToolUseFailure`, `Stop`),
   entregados por la entrada estándar como JSON. Viajan solo con la sesión del panel (`--settings`).
   Pide: ganchos por herramienta y suceso, configurables por sesión.
6. **Agente autónomo** (`agentes.py`): `--bg`, `-w <worktree>`, `-n`, `--permission-mode auto`,
   `--add-dir`, `--append-system-prompt-file`, `--model`; y `claude agents --json --all` (el filtro por
   carpeta lo hace el Gestor: desde la 2.1.353 la sesión del agente tiene por `cwd` su worktree y
   `--cwd <repo>` ya no la devuelve), `claude stop|attach|logs|rm`. Su informe
   (`informe.py`) lee de la transcripción `worktree-state.worktreeSession` (`originalHeadCommit`,
   `worktreeBranch`, `worktreePath`), `cost-state` (`totalCostUSD`, `totalDuration`), el fin de turno
   (`system`/`turn_duration`) y de cada `tool_result` su `is_error` y `toolUseResult`. El tope de tiempo es un temporizador de systemd que ejecuta
   `claude stop <id>`. Pide: sesión en segundo plano, aislamiento en worktree, modo sin preguntas,
   poder listarla y pararla.

## Condiciones que han dado problemas

- `--add-dir` sobre una carpeta sin confianza aceptada hace que `--bg` se niegue («Added folder not
  trusted…») con código 0 y sin identificador: el Gestor lo traduce (`agentes.explicar`).
- Si el Gestor se lanza desde una sesión de Claude Code, las sesiones del panel no deben heredar
  sus variables (`lanzador.entorno_de_sesion`).
- Cada sesión real deja una carpeta vacía en `~/.claude/session-env/`.
- La confianza no se hereda de la carpeta de arriba: un repo git nuevo dentro de `~/Projects` (que la
  tiene) da «Workspace not trusted» hasta abrir `claude` en él una vez (visto en 2.1.353); una carpeta
  sin git dentro de un repo de confianza no la pidió.
- Un agente parado por el tope después de acabar su turno puede salir como `stopped`, igual que uno
  cortado a medias (2026-12-20): el Gestor mira el fin de turno en la transcripción.
- Los formatos y flags cambian entre versiones: toda integración debe tener una prueba real mínima
  tras actualizar la herramienta (lección de proceso, 2026-12-18).

## Plantilla para investigar otra herramienta

Para cada una de las seis capacidades: ¿existe?, ¿con qué orden o fichero exactos?, ¿cómo se
comprueba?, ¿qué versión?. Y además: dónde guarda las sesiones y en qué formato; cómo se le pasan
las instrucciones del proyecto (flag, `AGENTS.md`, fichero de reglas); si tiene modo en segundo
plano o sin interfaz; si aísla en worktree; y qué pasa con la confianza de carpetas. Lo que no se
pueda comprobar con una ejecución real se marca «sin comprobar» y no se asume.

## Cuota restante (2026-12-19)

La línea de estado recibe `rate_limits.five_hour` y `seven_day` (`used_percentage`, `resets_at`), solo en
suscripciones Pro/Max y tras la primera respuesta (doc: code.claude.com/docs/en/statusline; hay un issue
abierto, anthropics/claude-code#45133, que dice que a veces falta). El Gestor la pasa por `--settings` en
las sesiones que abre (`vivo.ajustes`, `gestor/linea_de_estado.py`) y no toca los ajustes del usuario.

**Cuándo se pinta (medido el 2026-12-22 con la 2.1.354):** dos sesiones interactivas a la vez, con Haiku y
tres turnos cortos cada una: en los seis, la línea de estado se ejecutó entre 0,29 y 0,31 s después del
gancho `Stop`, ya con el coste del turno y con `rate_limits`. La página pide la cuota al acabar el turno,
que puede ser antes, y otra vez a los 4 s (`alAcabarTurno`), que llega de sobra. Sin comprobar: que el
porcentaje de ese pintado incluya ya el último turno (no se movió del 28 %) y los turnos largos.
