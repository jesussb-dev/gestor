# Claude Code en ManAgents

Cómo usa ManAgents [Claude Code](https://claude.com/claude-code), qué opciones y ficheros necesita de él y
qué comportamientos hay que conocer. Es la herramienta por defecto y la única que ofrece todas las funciones
del panel. Última versión probada: **2.1.354**. El diseño general está en [`../diseno.md`](../diseno.md).

## De qué depende cada función

| Función | Qué usa de Claude Code | Código |
|---|---|---|
| Sesión nueva | `--add-dir`, `--append-system-prompt-file`, `--session-id`, `-n` | `managents/lanzador.py` |
| Reanudar | `--resume <id>` | `managents/lanzador.py` |
| Lista, contexto y coste | Transcripciones `.jsonl` | `managents/sesiones.py` |
| «En vivo» | Ganchos, con `--settings` | `managents/vivo.py`, `gancho.py` |
| Cuota | Línea de estado, con `--settings` | `managents/linea_de_estado.py` |
| Agente autónomo | `--bg`, `-w`, `--permission-mode auto`, `--model`; `claude agents`, `stop`, `attach`, `rm` | `managents/agentes.py` |
| Informe del agente | Transcripción de su sesión | `managents/informe.py` |

Las opciones y los formatos cambian entre versiones. Tras actualizar Claude Code conviene abrir una sesión y
lanzar un agente de prueba antes de fiarse.

## Abrir una sesión

```
claude --add-dir <bóveda> --append-system-prompt-file <resumen> --settings <ajustes>
       --session-id <uuid> -n "<Proyecto> · <fecha>"
```

- El resumen de arranque se añade a las instrucciones de la sesión y `--add-dir` da acceso a la bóveda.
- `--session-id` permite saber cuál es la sesión antes del primer turno. Al reanudar va `--resume <id>` en
  lugar del identificador y el nombre.
- `--settings` lleva los ganchos y la línea de estado solo a esa sesión. Los ajustes de la persona y el repo
  no cambian. En la terminal externa no se usa.

## Transcripciones

Claude Code guarda cada sesión en `~/.claude/projects/<carpeta>/<id>.jsonl`. El nombre de la carpeta es la
ruta del proyecto con todo lo que no es letra o cifra cambiado por `-`. Cada línea es un objeto JSON.

| Dato | Dónde está |
|---|---|
| Contexto | `message.usage`: `input_tokens`, `cache_creation_input_tokens` y `cache_read_input_tokens` |
| Coste y duración | `cost-state`: `totalCostUSD` y `totalDuration` |
| Fin de un turno | `system` con `turn_duration` |
| Worktree y rama de un agente | `worktree-state.worktreeSession` |
| Resultado de cada orden | `tool_result`: `is_error` y `toolUseResult`. Un código 1 que no da por error (`grep`, `diff`, `test`, `find`) llega con `is_error: false` y su motivo en `returnCodeInterpretation` |

Claude Code las borra a los 30 días (`cleanupPeriodDays`). El libro de coste conserva lo gastado. Las
sesiones de un agente están en la carpeta de su worktree: cuentan en el libro del proyecto, pero no salen en
su lista de sesiones.

## Ganchos

ManAgents usa `SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `PostToolUseFailure` y `Stop`.
Los de herramienta solo se activan con `Read`, `Edit`, `Write`, `NotebookEdit` y `Skill`. Cada uno recibe el
aviso como JSON por la entrada estándar. Qué se apunta y qué no está en
[«Los ganchos»](../diseno-sesion-en-navegador.md#los-ganchos).

## Cuota

La línea de estado recibe `rate_limits` con dos ventanas, `five_hour` y `seven_day`, y de cada una el
porcentaje usado y cuándo se reinicia. Solo llega con una suscripción Pro o Max y después de la primera
respuesta. ManAgents guarda lo último que ve; sin datos, no pisa lo anterior.

Se ejecuta unos 0,3 segundos después de acabar el turno. Por eso el panel pide la cuota al terminar y otra
vez a los 4 segundos.

## Agente autónomo

El agente es una sesión en segundo plano (`claude --bg`) en su propio worktree (`-w`). Un temporizador de
systemd ejecuta `claude stop <id>` al cumplirse el tope.

`claude agents --json --all` da el estado de cada sesión:

| Estado | Significado | En el panel |
|---|---|---|
| `working` | Trabaja | Trabajando… |
| `blocked` | Acabó el turno con una pregunta | Espera una respuesta |
| `done` | Acabó | Ha terminado |
| `stopped` | La pararon | Parado sin acabar, o «Ha terminado» si su turno ya había acabado |

## Comportamientos a tener en cuenta

- **Confianza.** `--bg` se niega a trabajar si no se ha aceptado el aviso de confianza de la carpeta del
  proyecto y de la bóveda. Un repo no la hereda de la carpeta superior. A veces se niega con código 0, así que
  ManAgents busca el identificador de la sesión en la respuesta y, si no está, explica el motivo.
- **Modelos.** Un modelo desconocido no se rechaza al arrancar, sino al trabajar. El panel ofrece una lista
  cerrada: `fable`, `opus`, `sonnet` y `haiku`, que abren el último de cada familia.
- **Carpeta del agente.** Su sesión tiene como carpeta el worktree, no el repo. ManAgents pide todas las
  sesiones y filtra las del proyecto.
- **Sesiones dentro de sesiones.** Claude Code marca el entorno de lo que lanza. Una sesión que hereda esas
  marcas no guarda su transcripción, así que ManAgents las quita.
- **Borrar un agente.** Sin remoto, `claude rm` se niega si la rama tiene commits, aunque ya estén mezclados.
  ManAgents los descarta solo si están también en otra rama y no quedan cambios sin commit.
- **Servicio de fondo.** `stop` y `rm` pueden necesitarlo y no lo arrancan. Si falta, lo arranca ManAgents.

## Sin comprobar

- Que el porcentaje de cuota que llega al acabar un turno incluya ya ese turno.
- El borrado que necesita arrancar el servicio de fondo, con un caso real de principio a fin.
