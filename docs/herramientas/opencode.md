# OpenCode en ManAgents

Cómo usa ManAgents [OpenCode](https://opencode.ai), qué hay que saber de su comportamiento y qué límites
tiene la integración. Todo lo que sigue está comprobado con la versión **1.19.6**, salvo lo que se indica
en [«Sin comprobar»](#sin-comprobar). El diseño general está en [`../diseno.md`](../diseno.md).

## Qué ofrece

| Función | Con OpenCode |
|---|---|
| Sesión nueva, en el panel o en la terminal externa | Sí |
| Continuar la última sesión de la carpeta | Sí |
| Lista de sesiones con contexto y coste; reanudar una | Sí |
| «En vivo» | Contexto, modelo y archivos; no avisa de sus skills |
| Agente autónomo con informe | Sí, con el modelo detectado |
| Cuota | No tiene; se enseña el uso de las últimas 5 horas |
| Borrar conversaciones y agentes | Sí |
| Poner nombre a la sesión al abrirla | No; el título lo genera OpenCode |
| «Crear ficha» y «Definirlo con Claude» | No; se hace siempre con Claude Code |

Código: `managents/herramientas/opencode.py` (adaptador), `opencode_base.py` (lectura de su base),
`opencode_vivo.js` (plugin de «En vivo»), `opencode_agentes.py` (agente autónomo) y `detectar.py`.

## Detección

ManAgents busca OpenCode una sola vez, al arrancar. Si se instala o se configura después, hay que
reiniciar `managents`.

- **Ejecutable:** el que diga la configuración o, si no dice ninguno, `opencode` en el `PATH`.
- **Modelo:** el que diga la configuración o, si no, el `model` que resuelve la propia herramienta con
  `opencode debug config --pure`.

Sin modelo, OpenCode sale tachado en «Abrir con» y con el motivo. ManAgents nunca lo abre así porque
usaría un modelo gratuito sin avisar, y el código del proyecto acabaría en el servicio que lo sirve.

Para fijar otro modelo u otro ejecutable, en `~/.config/managents/config.json`:

```json
{"herramientas": {"opencode": {"modelo": "proveedor/modelo", "ejecutable": "/ruta/a/opencode"}}}
```

Con `"herramienta": "opencode"` pasa a ser la herramienta por defecto. Un solo proyecto puede elegirla con
`herramienta: opencode` en la cabecera de su ficha.

## Abrir una sesión

```
env OPENCODE_CONFIG_CONTENT='{"instructions": ["<resumen>"], …}' opencode -m <modelo> [-s <id> | --continue]
```

`OPENCODE_CONFIG_CONTENT` lleva configuración que solo vale para esa sesión. Así llegan el resumen de
arranque y el plugin de «En vivo» sin escribir nada en el proyecto ni en la configuración de la persona.
`-s` reanuda una sesión concreta y `--continue`, la última de la carpeta.

OpenCode no tiene un equivalente a `--add-dir`. La sesión recibe el resumen, pero leer otras notas de la
bóveda puede pedir permiso.

## «En vivo»

OpenCode no ejecuta órdenes como ganchos: carga plugins de JavaScript dentro de su proceso. ManAgents pone
el suyo en las sesiones del panel, y escribe avisos con el mismo formato que los ganchos de Claude Code.
Las sesiones de la terminal externa no lo llevan.

| Dato | De dónde sale |
|---|---|
| Archivos | `tool.execute.before` y `after` de `read`, `edit` y `write` |
| Contexto y modelo | `message.updated`, con el último mensaje acabado del asistente |
| Fin de turno | `session.idle` |
| Identificador de una sesión nueva | `session.created` |

El contexto, el modelo y el fin de turno de los subagentes no se apuntan, porque no son los de la
conversación; los archivos que tocan, sí. Lo que se cambia con `bash` o `apply_patch` no sale.

El plugin usa el formato `export default { id, async server(input) }` y la clave `plugin`, en singular. Son
los que acepta la 1.19.6, aunque su documentación describa otros.

### El primer arranque

La primera vez que OpenCode carga un plugin instala `@opencode-ai/plugin` en su carpeta de configuración, y
puede tardar unos tres minutos con la pantalla en blanco. ManAgents lo adelanta al arrancar, en segundo
plano. Si se pide una sesión antes de que acabe, el panel enseña una barra de carga y la abre al terminar.

### El freno del modelo

Si OpenCode no acepta el modelo pedido, su interfaz lo cambia por otro, que puede ser gratuito. Para que el
código no llegue a un servicio que nadie eligió, el plugin corta el primer mensaje que iría a un modelo
distinto y dice a cuál. Si se envía otra vez, pasa.

- Avisa una vez por cada modelo distinto en cada sesión abierta.
- `chat.message` decide y `chat.params` corta. Si se cortara en el primero, la interfaz borraría el mensaje
  sin enseñar el motivo. También se frena la petición que genera el título, que lleva el texto escrito.
- Los subagentes pasan, porque pueden tener su propio modelo.
- No actúa en la terminal externa, donde no hay plugin. El agente autónomo no lo necesita: `opencode run`
  falla si el modelo no vale.

## Sesiones, contexto y coste

Los datos salen de la base SQLite de OpenCode (`~/.local/share/opencode/opencode.db`), abierta en solo
lectura.

| Opción | Por qué sí o por qué no |
|---|---|
| **Leer la base** | Una consulta de milisegundos para todas las carpetas. A cambio, su esquema no es una interfaz pública |
| `session list` y `export` | Son públicas, pero solo dan las sesiones del proyecto desde el que se lanzan y arrancan un proceso de alrededor de un segundo cada vez |
| `opencode db "<SQL>"` | Depende del mismo esquema y además arranca un proceso |

Si el esquema cambia, el panel avisa de que no puede leer esas sesiones y sigue con las demás. La base
guarda también cuentas y credenciales; ManAgents solo consulta las tablas `session`, `message` y `part`.

- **Qué se lista:** las sesiones de la carpeta exacta del proyecto, sin las archivadas ni las de subagentes.
- **Contexto:** el total de tokens de la última respuesta acabada, el mismo que enseña OpenCode.
- **Uso de 5 horas:** los tokens de todas las carpetas, en diez tramos de media hora, y los dólares.

### El coste de los subagentes

El coste que OpenCode guarda en una sesión no incluye el de sus subagentes. ManAgents suma toda la familia,
así que su cifra puede ser mayor que la de OpenCode. Comprobado con un proveedor local de precios fijos: el
coste coincide con multiplicar los tokens por su precio.

## El agente autónomo

OpenCode no tiene sesiones en segundo plano, así que cada agente es una unidad de systemd de usuario,
`managents-opencode-<id>`, que ejecuta `opencode run --auto` y termina con su turno. ManAgents crea el worktree
y la rama en el mismo sitio que los de Claude Code. Las reglas, el informe y el borrado son los mismos.

### Tope, parada y final

- El tope va en la unidad (`RuntimeMaxSec`). OpenCode no se detiene con SIGTERM, así que a los 5 segundos
  systemd mata todo su grupo de procesos.
- «Parar» envía SIGKILL directamente. Con `systemctl stop`, el final no se distinguiría del tope.
- `ExecStopPost` apunta en un fichero cómo acabó, porque la unidad desaparece al terminar.
- Si al arrancar otro proceso tiene bloqueada la base de OpenCode, este muere con «database is locked»: la 1.19.6
  pone `journal_mode` antes que `busy_timeout` y no espera. La unidad lo vuelve a intentar, hasta cinco veces y
  solo si la sesión no había empezado (`CON_REINTENTO`). Se vio una vez al lanzar dos agentes seguidos.
- No existe el estado «esperando respuesta»: con `--auto` no pregunta nada.
- «Adjuntar» abre su sesión solo cuando ha terminado.

### Qué puede tocar

Hay dos barreras. La primera son los **permisos de OpenCode**, que niegan `git push`, `git merge` y `gh pr`
y las ediciones fuera de sus carpetas. No ven las redirecciones (`echo x > /otra/ruta`) ni lo que hace un
guion.

Por eso la segunda es la **unidad de systemd**, que deja todo el disco en solo lectura
(`ProtectSystem=strict`, `ProtectHome=read-only`) menos lo que el agente necesita:

- su worktree y el `.git` del repo, sin el que no habría commits;
- la bóveda y su carpeta en los datos de ManAgents;
- `/tmp`, los datos de OpenCode y las cachés (`~/.cache`, npm y Maven).

systemd puede omitir ese aislamiento sin avisar si no consigue aplicarlo. La unidad comprueba antes de
empezar que la carpeta personal no se puede escribir y, si se puede, no arranca.

**Protege de descuidos, no de un agente malicioso.** Una orden que pida el trabajo a otro proceso (`docker`,
`systemd-run --user`) sale del aislamiento, y el `.git` del repo se puede escribir entero.

## Comportamientos a tener en cuenta

- `opencode run` sin `--auto` se queda esperando si el modelo pide un permiso.
- Lee `AGENTS.md` y, si no existe, `CLAUDE.md`: los proyectos preparados para Claude Code le sirven.
- No pregunta si se confía en una carpeta nueva.
- Las sesiones creadas con `opencode run` sin `--title` se llaman `New session - <fecha>`.
- npm 12 no ejecuta el `postinstall` del paquete y OpenCode no arranca sin él. Se lanza a mano con
  `node postinstall.mjs` en la carpeta del paquete.
- La barra lateral se oculta con Ctrl+X y B. El panel no la cambia porque es una preferencia global.
- Su documentación no siempre coincide con la versión instalada; conviene mirar `opencode --help`.

## Sin comprobar

- El coste frente a una factura real, con un modelo de pago.
- Un proveedor con clave propia.
- Qué instrucciones mandan si hay `AGENTS.md` y `CLAUDE.md` a la vez.
- Que ocultar la barra lateral una vez valga para las sesiones siguientes.
- Versiones distintas de la 1.19.6.
