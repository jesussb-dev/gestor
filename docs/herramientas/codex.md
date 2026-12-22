# Codex en ManAgents

Qué lee ManAgents de [Codex CLI](https://learn.chatgpt.com/codex/cli) y qué haría falta para abrir sesiones con
él. El diseño general está en [`../diseno.md`](../diseno.md).

## Estado de la integración

ManAgents solo lee de Codex la **cuota** y los **tokens** de cada proyecto. No abre sus sesiones, no las lista
y no lanza agentes con él.

**Nada de esto se ha probado con una cuenta de Codex.** De la versión 0.179.0 se han comprobado las opciones
que muestra su ayuda y su comportamiento sin cuenta. Lo demás sale de su documentación, que iba por detrás de
la versión instalada, o de fuentes de la comunidad.

## Cuota y tokens

Se leen de los registros `<CODEX_HOME>/sessions/AAAA/MM/DD/rollout-*.jsonl` (`managents/herramientas/codex_cuota.py`).
La carpeta es `~/.codex`, salvo que la configuración de ManAgents diga otra en `codex`.

| Dato | Dónde se busca |
|---|---|
| Ventana de 5 horas | `token_count` → `rate_limits.primary` |
| Ventana semanal | `token_count` → `rate_limits.secondary` |
| Tokens de una sesión | `token_count` → `info.total_token_usage.total_tokens` |
| Proyecto | `session_meta` → `cwd` |

- De cada ventana se usan `used_percent` y `resets_at`. El dato es tan reciente como la última actividad.
- Los tokens van al libro de coste sin precio, porque los registros no lo traen.
- Este formato no está documentado por OpenAI. Si no se reconoce, el panel lo dice y no inventa una cifra.

## Qué haría falta para abrir sesiones

| Función del panel | Qué ofrece Codex | Qué falta |
|---|---|---|
| Sesión nueva | `codex -C <carpeta> --add-dir <ruta> -m <modelo>` | Probarla con una cuenta |
| Resumen de arranque | No hay opción para añadir un fichero de instrucciones. Candidata: `--profile`, con `developer_instructions` | Comprobar que el resumen llega |
| Reanudar | `codex resume <id o nombre>`, `--last` | Probarlo |
| Nombrar | `/rename`, dentro de la sesión | No se conoce una opción al abrir |
| Lista, contexto y coste | Los registros `rollout`; no hay orden para listar | Confirmar el formato |
| «En vivo» | Ganchos parecidos a los de Claude Code | Son de usuario o de proyecto, no de una sesión, y necesitan confianza |
| Agente autónomo | `codex exec --json`, `--worktree`, `--sandbox`, `--ask-for-approval never` | Cómo listarlo y pararlo; el tope podría llevarlo systemd, como con OpenCode |

Los dos puntos difíciles son el resumen de arranque y los ganchos. ManAgents los pasa solo a la sesión que
abre, sin tocar el repo ni los ajustes de la persona, y Codex no documenta una forma directa de hacerlo.

## Comportamientos a tener en cuenta

- `codex exec` se niega a trabajar en una carpeta sin confianza, salvo con `--skip-git-repo-check`.
- `-c clave=valor` figura como obsoleto en la ayuda. No conviene apoyarse en él.
- Las sesiones creadas sin interfaz no salen en `codex resume` si no se añade `--include-non-interactive`.
- Las instrucciones de proyecto van en `AGENTS.md`, con un tope de 32 KiB por defecto.
- Los proveedores de modelos propios tienen que admitir la API Responses.
- `codex debug prompt-input` enseña lo que recibe el modelo: serviría para comprobar el resumen de arranque.

## Sin comprobar

- El formato real de los registros `rollout`, incluida la unidad de `resets_at`.
- Crear y reanudar sesiones, y qué guarda Codex de cada una.
- Que los ganchos se ejecuten y reciban lo que dice la documentación.
- Que `--profile` lleve el resumen de arranque.
- Si acepta skills con el formato `SKILL.md`.
