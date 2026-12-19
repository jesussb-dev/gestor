# Codex CLI: qué ofrece de lo que usa el Gestor

Fase 0 del plan de varias herramientas, con la plantilla de `claude-code.md`. Investigado el
2026-12-18 con su documentación oficial y **con `codex-cli` 0.179.0 instalado por `npm`
(`@openai/codex`) en una carpeta desechable con `HOME` y `CODEX_HOME` aislados, ya borrada**. Solo se
ejecutaron `--version`, las ayudas (`--help`) y un `codex exec` sin cuenta, que no llegó a pedir
nada al modelo: **no hay cuenta de Codex en la prueba, así que ninguna sesión se creó y nada de lo
que toca el modelo se comprobó**.

Versión: la documentación enseña «v0.143.0» en un ejemplo; la instalada era **0.179.0**, así que
la documentación va por detrás. Las
direcciones `developers.openai.com/codex/*` redirigen (308) a `learn.chatgpt.com/codex/*`, y esa es
la fuente de abajo.

Qué tan firme es cada dato:
- **leído** = el texto de la página se leyó entero.
- **resumen** = la página venía truncada y esa parte la resumió un modelo: hay que releerla antes de
  construir encima.
- **comprobado** = visto en la ayuda de 0.179.0 o ejecutado (la ayuda comprueba que la opción existe,
  no que haga lo esperado).
- **no documentado** = las páginas leídas no lo dicen. No se asume.

Páginas leídas: `/codex/cli`, `/codex/developer-commands?surface=cli`, `/codex/non-interactive-mode`,
`/codex/hooks`, `/codex/agent-configuration/agents-md`, `/codex/config-file/config-reference`,
`/codex/agent-approvals-security`, `/codex/environments/git-worktrees`, `/codex/extend/mcp`. Sin leer:
comandos con barra, sandbox, entornos en la nube y el repositorio de GitHub.

## Las seis capacidades del panel

1. **Sesión nueva en la terminal del panel.** `codex` en el directorio del proyecto (leído).
   Carpeta de trabajo: `--cd, -C <ruta>`. Carpeta extra con escritura: `--add-dir <ruta>`, repetible
   (resumen). Modelo: `--model, -m` (resumen).
   - Instrucciones extra: **no hay una opción de la CLI para pasar un fichero**. Existen las claves de
     configuración `model_instructions_file` (sustituye las instrucciones internas, no `AGENTS.md`) y
     `developer_instructions` (texto), que se pueden dar por ejecución con `--config, -c clave=valor`
     (resumen). **Comprobado: en 0.179.0 `-c` figura como «Deprecated. Override a legacy configuration
     key. Prefer a dedicated flag or set the key in config.toml»**: no conviene construir sobre él.
     Alternativa comprobada en la ayuda: `-p, --profile <nombre>` superpone `$CODEX_HOME/<nombre>.config.toml`
     sobre la configuración de usuario, que serviría para llevar el resumen de arranque por sesión; sin
     probar.
2. **Reanudar.** `codex resume [ID]` por identificador o nombre; `codex resume --last` la última;
   `--all` sale del directorio actual. Sin interfaz: `codex exec resume [ID] "<texto>"` (resumen, leído).
3. **Nombrar.** Con `/rename <nombre>` dentro de la sesión, y `/clear <nombre>` o `/new <nombre>`.
   Un nombre al lanzar por opción de la CLI: no documentado.
4. **Listar sesiones y medir uso.** Los ficheros de sesión se guardan por defecto (`--ephemeral` lo
   evita), pero **su ruta y su formato no están documentados**. Solo se documenta `$CODEX_HOME` (por
   defecto `~/.codex`), `history.jsonl`, una base SQLite (`sqlite_home`) y `log_dir`. El uso por turno
   (`input_tokens`, `cached_input_tokens`, `output_tokens`, `reasoning_output_tokens`) aparece solo en
   la salida de `codex exec --json`, en el suceso `turn.completed` (resumen). No hay orden para listar
   sesiones, solo el selector de `codex resume`.
5. **«En vivo» (ganchos).** Sí hay ganchos: `SessionStart`, `SessionEnd`, `SubagentStart`,
   `SubagentStop`, `UserPromptSubmit`, `PreToolUse`, `PermissionRequest`, `PostToolUse`, `PreCompact`,
   `PostCompact`, `PreModelRequest`, `PostModelRequest`, `Stop`, `Interrupt` (resumen). Reciben un
   JSON por la entrada estándar con `session_id`, `transcript_path`, `cwd`, `hook_event_name`, `model`
   y, según el suceso, `tool_name`, `tool_input`, `prompt`… Se configuran en `hooks.json`
   (`/etc/codex/`, `$CODEX_HOME/` o `.codex/` del proyecto si es de confianza) o en `[hooks]` de
   `config.toml`. **Diferencia con Claude Code: no se documenta un `--settings` por sesión**; los
   ganchos son de usuario o de proyecto. Para el panel haría falta escribir un `hooks.json` propio, y
   eso afecta a todas las sesiones de ese proyecto.
6. **Agente autónomo.** `codex exec "<texto>"` sin interfaz, con `--json`, `-o <fichero>`,
   `--sandbox <modo>`; `--worktree` lo lanza en un worktree gestionado (resumen). Modos sin preguntas:
   `--sandbox workspace-write --ask-for-approval never`; `--dangerously-bypass-approvals-and-sandbox`
   (`--yolo`) quita todo (resumen). **No hay modo en segundo plano desligado ni orden para parar una
   sesión**: `/ps` y `/stop` son de terminales de fondo dentro de la interfaz, y listar o parar con
   `claude agents`/`claude stop` no tiene equivalente documentado. El tope de tiempo por temporizador
   de systemd habría que hacerlo matando el proceso.

## Lo extra de la plantilla

- **Instrucciones del proyecto:** `AGENTS.md`. Global en `$CODEX_HOME`, y en el proyecto desde la raíz
  hasta el directorio actual; un fichero por directorio (`AGENTS.override.md` primero); tope
  `project_doc_max_bytes`, 32 KiB por defecto (resumen). El resumen de arranque del Gestor (hoy
  `--append-system-prompt-file`) tendría que ir por `developer_instructions`/`-c` o escribirse en un
  `AGENTS.md`, que sí ensucia el repositorio.
- **Confianza de carpetas:** en el onboarding o con `/permissions`; se guarda como
  `[projects."/ruta"] trust_level` en la configuración de usuario. Los proyectos sin confianza ignoran
  su `.codex/` (configuración, ganchos, reglas). El texto del aviso y si escribe esa entrada, no están
  documentados (resumen).
- **Modelos y proveedores:** `model_provider` y `[model_providers.<id>]` (`base_url`, `env_key`…). El
  único `wire_api` admitido es `responses`, así que los endpoints que solo hablan Chat Completions
  **no figuran como compatibles**. DeepSeek: no documentado. `model_providers` se ignora en el
  `config.toml` del proyecto (resumen).
- **Skills:** no se han leído; no se sabe si Codex acepta el formato `SKILL.md`.

## Comprobado con 0.179.0 (ayudas y un `exec` sin cuenta)

- **Reanudar:** `codex resume [ID_o_nombre] [TEXTO]`, `--last`, `--all`, `--include-non-interactive`
  (las sesiones sin interfaz no salen en el selector ni en `--last` salvo con esa opción). Hay también
  `codex fork`, `codex exec resume|fork`, `archive`, `unarchive`, `delete`. Sin cuenta, `codex resume
  --last` falló con «stdin is not a terminal»: necesita terminal.
- **Opciones de lanzamiento:** `-C`, `--add-dir`, `-m`, `-s`, `-a on-request|never`, `--worktree`,
  `--approve-for-me`, `--dangerously-bypass-approvals-and-sandbox`, `--dangerously-bypass-hook-trust`
  (confirma que los ganchos necesitan confianza persistida), `--no-alt-screen`, `-i`, `--search`.
- **Servidor compartido:** existe `--no-daemon` («sin el servidor compartido en segundo plano»),
  `codex app-server`, `remote-control`, `--remote ws://…` y `codex agents` («centro de mando para ver y
  cambiar entre sesiones»). Parece que Codex tiene un servidor propio, y eso es lo que habría que
  estudiar para listar o parar sesiones; no se probó.
- **Confianza de carpetas:** comprobado en `codex exec`: «Not inside a trusted directory and
  --skip-git-repo-check was not specified» en una carpeta sin git. Es una condición que el Gestor
  tendría que cumplir al lanzarlo.
- **Dónde guarda cosas:** tras esas ejecuciones `$CODEX_HOME` solo tenía bases SQLite (`goals_1`,
  `logs_2`, `memories_1`, `queue_1`…); no se creó ninguna sesión. `codex migrate-rollouts` habla de
  «sesiones locales antiguas» frente a «historial paginado por hilos»: el formato cambió y no se
  conoce el actual.
- **Otras órdenes útiles:** `codex doctor` (diagnóstico), `codex queue` («encolar un mensaje en una
  sesión existente»), `codex debug prompt-input` (muestra lo que ve el modelo; serviría para comprobar
  que el resumen de arranque llega).

## Qué queda sin comprobar

Todo lo que necesita una cuenta de Codex: crear una sesión, reanudarla, el formato y la ruta de sus
ficheros, el uso de tokens, que los ganchos se ejecuten y reciban lo que dice la documentación, y que
`--profile`/`developer_instructions` lleven el resumen de arranque. Hace falta que el usuario inicie
sesión o aporte una clave, y probarlo en una carpeta desechable.

### Cuota y tokens por los registros (2026-12-19, sin comprobar con Codex real)

`gestor/herramientas/codex_cuota.py` lee `<CODEX_HOME>/sessions/AAAA/MM/DD/rollout-*.jsonl`: el último
`token_count` con `rate_limits` (`primary` = 5 h, `secondary` = semana; `used_percent`, `resets_at`) y el
total acumulado de tokens (`info.total_token_usage.total_tokens`, nunca la suma de `last_token_usage`).
**El formato sale de artículos de la comunidad, no de la documentación de OpenAI, y las pruebas usan
ficheros de ejemplo escritos a mano.** Al probar con una cuenta: abrir una sesión, mirar un `rollout`
real y comprobar que esos nombres y la época de `resets_at` son los del código.
