# Comparativa de Fase 0: Claude Code, Codex y OpenCode

Resumen de `claude-code.md`, `codex.md` y `opencode.md` (2026-12-18). Versiones: Claude Code 2.1.352,
Codex 0.179.0 y OpenCode 1.19.6; las dos últimas se instalaron en una carpeta desechable, ya borrada.
**OpenCode se ejecutó de verdad** (sesiones reales con un modelo gratuito). **Codex solo hasta las
ayudas**, porque no había cuenta: lo que toca el modelo queda sin comprobar.

Capacidad del panel: Claude Code / Codex / OpenCode

- Sesión nueva con carpeta extra: `--add-dir` / `--add-dir` (comprobado en la ayuda) / **no hay**.
- Instrucciones del resumen de arranque por sesión: `--append-system-prompt-file` / **ninguna directa**;
  `-c` está obsoleto; probable `--profile` / **comprobado: `OPENCODE_CONFIG_CONTENT` u `OPENCODE_CONFIG`
  con `instructions`**, sin tocar el repositorio.
- Reanudar por identificador: sí / `codex resume [id|nombre]`, `--last` (ayuda) / **`-s <id>`, `-c`,
  `--fork`: comprobado, funciona**.
- Nombrar al lanzar: `-n` / no; `/rename` dentro / **`run --title`: comprobado** (en la interfaz, no).
- Listar sesiones y medir uso: `.jsonl` legibles / formato y ruta desconocidos; no hay orden para
  listar / **`session list --format json`, `export <id>` con tokens y coste por mensaje, `stats`: comprobado**
  (pero `session list` solo da las del proyecto de la carpeta desde la que se lanza; el panel lee su base SQLite).
- «En vivo»: ganchos por orden con JSON y por sesión (`--settings`) / ganchos parecidos, pero de
  usuario o proyecto y con confianza persistida; no por sesión; sin comprobar / **comprobado: plugin de
  código (formato `server()`), por sesión con `OPENCODE_CONFIG_CONTENT` (clave `plugin`), con sesión,
  mensaje, herramienta, `busy`/`idle` y tokens; sin gancho propio de fallo**.
- Agente autónomo: `--bg`, `agents`, `stop` / `codex exec`, `--worktree`, `--no-daemon`, `codex agents`;
  parar y listar sin comprobar / **comprobado: `run --format json`, `--auto`, `serve` con clave,
  `run --attach`, `GET /session/status` para ver lo ocupado y `POST /session/{id}/abort` para parar**.
- Confianza de carpetas: sí / **`exec` exige carpeta de confianza o `--skip-git-repo-check`:
  comprobado** / ni `run` ni la interfaz preguntaron.
- Instalación: ya está / `npm` sin sorpresas / **npm 12 no ejecuta su `postinstall`; hay que lanzarlo a mano**.

## Lectura

- **OpenCode es el único del que ya hay evidencia real**, y es buena para el panel: reanudar, titular,
  listar y medir uso funcionan por órdenes con salida JSON; el resumen de arranque se pasa por sesión con
  una variable de entorno; la interfaz corre en una pseudoterminal; y el servidor permite ver lo ocupado y
  parar. Le falta la carpeta extra (`--add-dir`); «En vivo» es posible, con un plugin en vez de una orden.
- **Codex** es el más cercano a Claude Code por sus opciones y ganchos, pero sin cuenta no se pudo
  ver lo importante: formato de sesiones y si el resumen de arranque llega. Tiene un servidor compartido
  (`app-server`, `--no-daemon`) que puede ser la vía para listar sesiones.
- **La documentación no basta:** en OpenCode contradecía a la herramienta en casi todo lo de la CLI y en
  Codex iba una versión por detrás (`-c` ya obsoleto). Hay que repetir la prueba real con cada
  actualización, como ya dice `claude-code.md`.
- **Provisional:** el orden de la fase 2 depende de qué pese más: OpenCode tiene lo que hace falta para
  lanzar, reanudar, listar y medir uso, hoy comprobado; Codex necesita antes una cuenta para decidirlo.
  Las skills de la bóveda se quedarían solo para Claude Code. **Decisión del usuario.**
- **DeepSeek** sigue sin comprobarse: no está en la documentación de ninguna de las dos. Es un modelo,
  no una herramienta: no condiciona la elección.
- **Privacidad:** el modelo gratuito de OpenCode funciona sin clave y envía el contenido de la sesión a
  su servicio. Si se usa, fijar siempre el modelo con `-m`.
