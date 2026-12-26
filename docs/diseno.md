# Diseño de ManAgents

Cómo está hecho ManAgents y por qué. La sesión que se abre dentro del panel (terminal, «En vivo» y
órbita) tiene su propio documento, [`diseno-sesion-en-navegador.md`](diseno-sesion-en-navegador.md).
Lo que ManAgents sabe de cada herramienta de agentes está en [`herramientas/`](herramientas/).

## Qué problema resuelve

ManAgents reúne en un sitio los proyectos de una persona que trabaja con agentes de terminal: de qué
trata cada uno, qué tareas tiene, sus sesiones, sus servicios y los agentes autónomos que trabajan en
él. Su objetivo principal es gastar menos contexto.

Las mediciones hechas sobre proyectos reales explican el enfoque:

- Una sesión de un proyecto grande arranca con 70.000–90.000 tokens y, si se alarga, supera los
  500.000. Lo que gasta son las sesiones maratón, no dónde se guardan las notas.
- Reanudar una sesión pesada vuelve a enviar todo su contexto.

De ahí sale la forma de trabajar que propone el panel: sesiones cortas que arrancan con un resumen
pequeño del estado del proyecto y que, al cerrarse, dejan apuntado por dónde seguir. El panel enseña
cuánto contexto arrastra cada sesión y avisa cuando conviene empezar otra.

## Vista general

```
   Bóveda de Obsidian                 ManAgents                      Navegador
 ┌────────────────────┐     ┌──────────────────────────┐     ┌──────────────────────┐
 │ ficha, tareas,     │◄───►│ servidor en 127.0.0.1    │◄───►│ cabina y modo sesión │
 │ bitácora, mapa     │     │ (biblioteca estándar de  │     └──────────────────────┘
 └────────────────────┘     │  Python)                 │
                            └─────┬──────────┬─────────┘
                                  │          │
             sesiones y agentes ◄─┘          └─► servicios
             (Claude Code, OpenCode)             (docker compose, systemd)
```

Principios:

- **El panel no es la fuente de nada.** Lee cada vez la bóveda, los registros de las herramientas,
  docker y systemd. Solo guarda lo que nadie más conserva: el libro de coste y los datos de los
  agentes que lanza.
- **No llama a ningún modelo.** Navegar por él no gasta tokens.
- **La bóveda es una capa fina.** Dice dónde está cada cosa y cómo va el trabajo; lo que dice el
  código solo lo dice el repo. No se copia contenido de los repos ni se modifica nada en ellos.
- **Sin dependencias de Python ni CDN.** Las bibliotecas de la web van copiadas en el repo.
- **El navegador no decide qué se ejecuta.** Pide acciones sobre cosas que el servidor ya conoce.

### Módulos

| Módulo | Qué hace |
|---|---|
| `managents/config.py` | Lee la configuración y descubre los proyectos |
| `managents/boveda.py` | Lee las notas, marca y archiva tareas y construye el resumen de arranque |
| `managents/alta.py` | Crea un proyecto: carpeta con git y notas |
| `managents/baja.py` | Borra un proyecto: carpeta y notas, a la papelera |
| `managents/sesiones.py` | Índice de las sesiones de Claude Code: título, fecha, contexto y coste |
| `managents/lanzador.py` | Compone la orden de `claude` y abre la terminal externa |
| `managents/terminales.py`, `vivo.py`, `gancho.py` | La sesión dentro del panel (ver su documento) |
| `managents/servicios.py` | docker compose y unidades de systemd de usuario |
| `managents/agentes.py`, `informe.py` | Agente autónomo de Claude Code e informe de cualquier agente |
| `managents/guardian.py`, `reglas.py` | Hacen cumplir las reglas de las skills ([diseño](diseno-reglas.md)) |
| `managents/libro.py`, `cuota.py`, `linea_de_estado.py` | Libro de coste y cuota restante |
| `managents/herramientas/` | La interfaz común de las herramientas y lo propio de cada una |
| `managents/servidor.py` | API JSON, ficheros estáticos y arranque |
| `managents/encuentro.py` | Apunta el puerto y la llave para la aplicación de escritorio |
| `managents/web/` | La interfaz |
| `escritorio/` | La aplicación de escritorio, en Rust ([qué falta](../escritorio/PARIDAD.md)) |

## La bóveda

Es una carpeta de notas en Markdown, `~/Boveda` por defecto, pensada para abrirse con Obsidian. ManAgents
accede a ella por ficheros: leer una nota a través de un servidor MCP cuesta los mismos tokens.

```
Inicio.md                     índice con un enlace a cada ficha
Proyectos/<Nombre>/
  Ficha.md                    qué es, estado, cómo arrancarlo; cabecera `clave: valor`
  Tareas.md                   una casilla por tarea abierta
  Tareas-hechas.md            las completadas
  Bitacora.md                 una entrada por sesión, la más reciente arriba
  Mapa.md                     punteros al repo: tema → ruta · parte que leer
  Informes/                   informes de agentes que se han conservado
Agente/Reglas.md              cómo debe usar la bóveda el agente
Agente/Lecciones/Proceso.md   lecciones generales, válidas en cualquier proyecto
Plantillas/                   modelos de ficha y de mapa
```

Un proyecto es una ficha con `ruta` en su cabecera. Las carpetas de `~/Projects` que no tienen ficha
también salen en el panel y ofrecen «Crear ficha», que abre una sesión con el encargo de redactarla.

### Crear un proyecto

«+» pide un nombre, una frase sobre qué es y, si se quiere, la primera tarea. Con eso ManAgents crea en
`~/Projects` la carpeta con un `README.md` y un primer commit (sin él no se podrían lanzar agentes) y, en
la bóveda, sus notas y su línea en `Inicio.md`.

- El nombre se limita a letras, números, espacios, puntos y guiones: es a la vez una carpeta y un enlace.
- Si ya hay una carpeta o unas notas con ese nombre, aunque cambien las mayúsculas, no se toca nada.
- Si algo falla a medias, se borra solo lo que se acaba de crear.

La ficha nace corta y sin gastar tokens. Con «Definirlo con Claude» se abre además una sesión que pregunta
y la completa. Es una segunda petición: si la sesión no se abre, el proyecto ya está creado.

### Las reglas de un proyecto

«Reglas…», al final de la columna izquierda, enseña qué controles están puestos de verdad, mirándolo en ese momento, y
los activa. Lista también cada regla, con lo que hace, y enciende las apagadas. Quitar los controles, apagar una regla,
dar una excepción o decir qué pruebas valen va solo por la terminal
([por qué](diseno-reglas.md#el-panel)).

### Borrar un proyecto

«Borrar proyecto…», al final de la columna izquierda, pide dos confirmaciones: la primera enseña qué se
borra, qué conviene saber antes (cambios sin commit, commits sin subir, repo sin remoto, otros worktrees) y,
si lo hay, qué lo impide; la segunda pide escribir el nombre. El servidor vuelve a comprobarlo todo.

- La carpeta y las notas van a la papelera del sistema (`papelera`, `~/.local/share/Trash` por defecto), con
  su `.trashinfo` para restaurarlas desde el gestor de ficheros. De `Inicio.md` se quita su línea, que al
  restaurar se repone a mano. Si algo falla a medias, todo vuelve a su sitio.
- Se quedan el coste en el libro, las conversaciones, los servicios de `config.json`, lo de Docker y el
  remoto. Un proyecto nuevo con el mismo nombre volverá a enseñar las conversaciones que queden.
- Se niega con una sesión abierta en el panel, un agente vivo o un servicio en marcha. Si no puede saber si
  hay agentes, también; si no puede saber el estado de un servicio, avisa y deja seguir.
- La ruta sale de una ficha escrita a mano: solo vale una carpeta de dentro de la de proyectos, que no sea
  un enlace ni lleve dentro otro proyecto, la bóveda, los datos de ManAgents o ManAgents en marcha.
- No copia entre discos: si la papelera está en otro, no borra.

### El resumen de arranque

Cada sesión de un proyecto con ficha arranca con un resumen ya cargado: la ficha, las cinco primeras
tareas abiertas, la última entrada de la bitácora y las reglas de uso. No pasa de 7.000 caracteres
(`tope_resumen`); si no cabe, se recorta la ficha. Detrás van las lecciones de proceso, con un tope
propio de 4.500 caracteres. El resto de la bóveda se lee solo cuando hace falta.

Las reglas fijan un orden de búsqueda: el resumen, la bóveda, el punto exacto del repo que indique la
bóveda y, como último recurso, explorar el repo. `Mapa.md` existe para no repetir esa exploración.

### Quién escribe

- El panel marca casillas en `Tareas.md` y, con «Archivar», pasa las hechas a `Tareas-hechas.md`. Una
  tarea se identifica por su línea y su texto: si el fichero ha cambiado y no se encuentra una sola
  vez, no se escribe nada. Las archivadas se vuelven a ver, por fechas, en «Archivadas», al pie de las
  tareas.
- La skill `/bitacora` cierra la sesión: añade la entrada, pone al día las tareas y el mapa y hace el
  commit de la bóveda. El panel no hace commits.
- El agente autónomo cambia la marca de su tarea. Su entrada en la bitácora la escribe ManAgents.

En la bóveda no se escriben secretos, credenciales ni datos personales.

## Sesiones

La lista de un proyecto reúne las sesiones de todas las herramientas que las ofrecen. Las de Claude
Code salen de sus `.jsonl`, que pueden pesar cientos de megas. Por eso solo se lee la cola del fichero
(256 KB, ampliable a 4 MB), donde están siempre el título, el coste y el último turno:

- **Título:** el puesto a mano; si no hay, el que generó la IA; si tampoco, el último mensaje.
- **Contexto:** los tokens de entrada más los de caché del último turno del hilo principal. No cuentan
  los subagentes.
- **Aviso:** por encima de 150.000 tokens (`aviso_contexto`), la sesión se marca como pesada.

Una sesión nueva se abre con el resumen de arranque, acceso a la bóveda y el nombre
`<Proyecto> · <fecha>`. Se abre dentro del panel o, con «Abrir en Konsole», en la terminal que diga la
configuración.

**Borrar una conversación** quita su registro y lo que la herramienta guarda junto a él. Solo se puede
con las de la lista del proyecto y nunca con una que el panel tenga abierta. Su coste ya está en el libro.

### Por qué no hay un arranque «ligero»

Quitar conectores y skills al abrir una sesión ahorraría como mucho 10.000 tokens de unos 60.000, y
dejaría fuera `/bitacora`. El resto es de la propia herramienta, que no se puede recortar, o de las
instrucciones de cada repo, que se ajustan mejor allí: por ejemplo, cargando cada regla solo en las
rutas a las que se aplica.

## Varias herramientas

El panel trata a cada herramienta a través de una interfaz común (`managents/herramientas/base.py`), en
la que cada una declara sus capacidades: reanudar, listar sesiones, medir su uso, «En vivo», agente
autónomo, cuota y borrar. El panel solo enseña lo que la herramienta ofrece.

- **Claude Code** está siempre y es la herramienta por defecto.
- **OpenCode** se detecta al arrancar. Solo se puede elegir si tiene un modelo fijado: sin él usaría
  uno gratuito sin avisar. Si no se puede usar, sale tachado con el motivo.
- **Codex** solo aporta cuota y tokens, leídos de sus registros. No abre sesiones.

La herramienta por defecto se cambia en la configuración o, para un proyecto, en la cabecera de su ficha
(`herramienta: opencode`). Reanudar una sesión usa siempre la herramienta con la que se creó.

## Servicios

Lo que un proyecto necesita para funcionar se define en la configuración, nunca desde el navegador:

```json
{"servicios": {"MiProyecto": [
  {"id": "infra", "tipo": "compose", "nombre": "Infraestructura"},
  {"id": "backend", "tipo": "proceso", "nombre": "Backend", "directorio": "backend",
   "puerto": 8080, "orden": ["./mvnw", "spring-boot:run"]},
  {"id": "frontend", "tipo": "proceso", "nombre": "Frontend", "directorio": "frontend",
   "puerto": 4200, "orden": ["npm", "start"]}
]}}
```

`id` (minúsculas, cifras y guiones) y `tipo` son obligatorios. `directorio` es relativo a la raíz del
proyecto. `orden` es una lista con el ejecutable y sus argumentos, sin intérprete de órdenes salvo que
se pida `sh -c`. Un `proceso` admite también `entorno` y `puerto`.

**`compose`** usa `docker compose up -d`, `stop` y `ps`. Está en marcha si hay contenedores arriba y
ninguno caído; uno que terminó bien su trabajo no cuenta como caído. Mientras alguno no esté sano sale
«arrancando», y si uno ha caído con los demás arriba, «incompleto».

**`proceso`** se lanza como unidad transitoria de systemd de usuario
(`managents-<proyecto>-<id>.service`), con dos ventajas: sigue vivo al cerrar el panel y, al pararlo,
termina todo su grupo de procesos. El estado combina el de la unidad con el del puerto:

| Unidad | Puerto | Estado |
|---|---|---|
| Activa | Responde | En marcha |
| Activa | No responde | Arrancando |
| Inactiva | Ocupado | Puerto ocupado por otro programa; no se arranca encima |

El puerto se prueba por IPv4 y por IPv6, porque algunos servidores de desarrollo solo escuchan en
`::1`. Una orden que tarda más de 20 segundos sigue en segundo plano y el panel lo dice. El registro
sale de `journalctl` o de `docker compose logs`, con un tope de 60.000 caracteres.

## Agente autónomo

Un agente toma una tarea y trabaja en ella sin nadie delante. Solo se lanza sobre tareas abiertas con
la marca `#auto`, que se leen de la bóveda. Al lanzarlo se elige el modelo, de una lista cerrada.

### Límites

- **Aislamiento.** Trabaja en un worktree propio (`.claude/worktrees/auto-<tarea>`) y en su rama. Si
  esa tarea ya tiene un worktree, no se lanza otro.
- **Reglas.** No hace `git push`, ni merge, ni PR. Si falta una decisión o la tarea toca un área de
  revisión manual, deja la pregunta y termina. Al acabar hace commit en su rama, sin firmarlo como
  suyo (ni `Co-Authored-By` ni nada parecido), y cambia `#auto` por `#revisar`, sin marcar la casilla.
- **Bitácora.** La entrada la escribe ManAgents, con lo que el agente deja en `hecho` y `pregunta` junto a sus
  afirmaciones: varios agentes a la vez se la pisaban al reescribir el fichero. Se apunta una vez, cuando el
  panel ve que ha acabado; con el panel cerrado, al volver a abrir el proyecto.
- **Tope de tiempo.** 30 minutos por defecto (`tope_agente`). Lo vigila systemd, así que se cumple
  aunque el panel esté cerrado. Si no se puede poner el tope, el agente se para.
- **Controles.** Si el proyecto tiene activadas las [reglas](diseno-reglas.md), el agente de Claude Code las lleva
  con `--settings`; el de OpenCode solo encuentra los ganchos de git.
- **Revisión humana.** El panel no mezcla ramas: el trabajo del agente se revisa a mano.

Cada herramienta lo hace a su manera. Con Claude Code es una sesión en segundo plano (`claude --bg -w`)
y un temporizador que ejecuta `claude stop`. Con OpenCode es una unidad de systemd con el tope incluido
y todo el disco en solo lectura, salvo lo que el agente necesita
([detalles](herramientas/opencode.md)).

### El informe

El informe permite saber qué hizo un agente sin fiarse de lo que cuenta. Lo escribe ManAgents y tiene
dos partes:

- **Lo que mide ManAgents**, de la transcripción, de git y de la bóveda: cómo acabó, cuánto duró y
  costó, qué órdenes ejecutó y cuáles fallaron, commits y ficheros de su rama, lo que dejó sin commit,
  lo que escribió fuera de su sitio, las órdenes que parecen ir contra las reglas y los commits que
  firmó como herramienta, que las reglas le piden no firmar. Es un aviso: no impide nada.
- **Lo que afirma el agente**, cotejado. Cada afirmación llega con su prueba, una orden que ejecutó o un
  commit de su rama. ManAgents la busca y marca ✓ si la orden acabó con código 0 o el commit está en la
  rama, ✗ si la orden acabó con otro código y — si no hay prueba.

El informe dice «acabó con código 0» y no «salió bien», porque no es lo mismo: en una tubería, por
ejemplo, solo cuenta el código de la última parte. Un `grep` sin coincidencias o un `diff` con diferencias
acaban con código 1 y Claude Code no los da por error: salen con ✗ y con lo que Claude Code apuntó, porque
puede ser justo lo que el agente afirma (que algo no está) o lo contrario, y eso lo decide quien lee. Al final enumera lo que no puede ver, como el
trabajo de los subagentes.

Una sesión parada por el tope puede haber terminado antes su turno. El panel lo comprueba en la
transcripción para distinguir «Ha terminado» de «Parado sin acabar».

### Conservar y borrar

Al terminar el agente, su informe queda como borrador en los datos de ManAgents. **«Conservar»** lo lleva
a `Informes/`, en la bóveda, junto con el registro de lo que hizo; desde entonces no cambia. No marca la
tarea ni toca la rama.

**«Borrar»** quita la sesión, su worktree, su conversación y su borrador; lo conservado se queda. Se niega si
la rama tiene commits que no están en ninguna otra o si el worktree tiene cambios sin commit, para no
perder trabajo.

### Comportamiento de Claude Code que condiciona el diseño

- `claude --bg` se niega a arrancar en una carpeta cuyo aviso de confianza no se ha aceptado, y la
  confianza no se hereda de la carpeta superior. Hay que haber abierto `claude` allí alguna vez.
- `claude` no rechaza al arrancar un modelo que no conoce: falla después. De ahí la lista cerrada.
- La sesión de un agente tiene como carpeta su worktree. Por eso el panel pide todas las sesiones en
  segundo plano y filtra las del proyecto.
- `claude logs` devuelve la pantalla con sus códigos de terminal. El registro del panel sale de la
  transcripción.
- `claude rm` puede necesitar el servicio de fondo de Claude Code y no lo arranca. Si contesta que no
  está disponible, lo arranca ManAgents y vuelve a intentarlo.

## Coste y cuota

**Libro de coste** (`~/.local/share/managents/libro.jsonl`). Las herramientas borran sus registros (Claude
Code, a los 30 días) y las conversaciones se pueden borrar a mano, así que ManAgents anota lo que costó
cada sesión que llega a ver. Es un fichero al que solo se añade y, de cada sesión, vale el máximo
anotado. Incluye el gasto de los agentes autónomos. De Codex solo hay tokens, sin precio.

**Cuota.** En el modo sesión, una franja enseña el consumo de la herramienta que se está viendo:

| Herramienta | Qué enseña | De dónde sale |
|---|---|---|
| Claude Code | Porcentaje usado de la ventana de 5 horas y de la semanal | La línea de estado que ManAgents pone en sus sesiones; solo con suscripción Pro o Max |
| Codex | Lo mismo | Sus registros locales |
| OpenCode | Tokens y dólares de las últimas 5 horas; no tiene cuota propia | Su base de datos local |

Una ventana cuyo reinicio ya pasó se muestra sin datos: su porcentaje ya no es el actual.

## Interfaz

La **cabina** ocupa una sola pantalla. A la izquierda, qué es el proyecto, «Nueva sesión», por dónde
seguir, los servicios y los agentes; en el centro, una escena 3D y la lista de sesiones; a la derecha,
tareas, bitácora y ficha; arriba, los proyectos y el buscador. «Por dónde seguir» es la línea «Seguir
por» de la última entrada de la bitácora o, si no la hay, la primera tarea abierta.

**La escena** (`managents/web/escena.js`, con three.js) es otra vista de la lista de sesiones. El proyecto
es un astro y sus sesiones lo orbitan:

| En la escena | En la sesión |
|---|---|
| Distancia al centro | Contexto que arrastra |
| Anillo dorado | Umbral de aviso |
| Tamaño del planeta | Coste |
| Color | Ligera o pesada |

Con `/clear` la sesión de Claude Code es otra, pero el planeta sigue siendo el mismo: hay uno por hilo, con el
contexto de su sesión más reciente y el coste de todas. El hilo sale de lo que Claude Code apunta al empezar cada
registro (`derived-from`). La lista de sesiones va igual, una fila por hilo, y el número que acompaña a cada
proyecto en la cabecera es el de sus hilos.

El relieve se genera con sombreadores, sin imágenes. La escena no es imprescindible: sin WebGL se oculta
y el panel funciona igual, con «reducir movimiento» no se anima y, si el equipo va justo, baja sola de
resolución. `?escena=no` la apaga y `?escena=plana` la pinta sin posproceso.

**Estilos.** Son de Tailwind. Se compilan con `npm run css` y el resultado, `managents/web/estilo.css`, se
guarda en el repo: el panel no compila nada al arrancar. La tipografía es Outfit, elegida por
legibilidad a tamaños pequeños y por encajar con la escena; se agranda un 8 % porque sus minúsculas son
bajas.

**Tamaño de letra.** 16 px lo que se lee (`text-sm` o sin clase) y 14 px, como poco, lo secundario: rótulos,
fechas, cuentas y botones (`text-xs`). Los únicos por debajo son los rótulos de la órbita, 12 px en un hueco
estrecho. `tests/test_letra.py` falla si algo baja de ahí. Ninguna norma fija un mínimo (las WCAG piden que
el texto se pueda ampliar al 200 %), así que sale de lo que recomiendan otras fuentes:

| Fuente | Qué dice |
|---|---|
| [USWDS](https://designsystem.digital.gov/components/typography/) (gobierno de EE. UU.) | 16 px efectivos para casi todo; menos, solo con moderación (tablas, pies, controles) |
| [GOV.UK](https://design-system.service.gov.uk/styles/type-scale/) | 19 px el texto y 16 px el pequeño, el menor de su escala |
| [Section 508](https://www.section508.gov/develop/fonts-typography/) | 15 o 16 px en la web; un texto seguido de menos de 9 pt (12 px) es una barrera |
| [Material Design 3](https://github.com/material-components/material-web/blob/main/tokens/versions/v0_192/_md-sys-typescale.scss) | Texto de 16, 14 y 12; etiquetas de 14, 12 y 11 |
| [Apple](https://developer.apple.com/design/human-interface-guidelines/typography) | iOS, 17 pt y 11 de mínimo; macOS, 13 y 10 |
| [Lighthouse](https://developer.chrome.com/docs/lighthouse/seo/font-size) | Menos de 12 px es demasiado pequeño en un móvil (auditoría retirada en la versión 13) |
| [Legge y Bigelow, 2011](https://doi.org/10.1167/11.5.8) | Se lee a la velocidad máxima desde 0,2° de altura de la «x» |

La raíz es `100%`, no píxeles: así cuenta el tamaño que la persona tenga puesto en su navegador. La separación
(`--spacing`) va aparte de la letra.

## Idiomas

ManAgents está en español y en inglés. Hay un solo idioma para todo: la página, los errores, la terminal,
las notas nuevas, los encargos a los agentes y sus informes. Al arrancar es el del sistema (como gettext:
`LC_ALL`, `LC_MESSAGES`, `LANG` y `LANGUAGE`) o el inglés si no hay textos en ese; si se elige otro en la
cabecera, queda en `~/.local/share/managents/idioma` y manda en los siguientes arranques.

- **El texto en español es la clave.** En el código se escribe `t('Nueva sesión')`, igual en Python y en la
  página, y `managents/textos/en.json` da su traducción. Los textos largos (plantillas de notas, encargos)
  están enteros en `managents/textos/<idioma>/`. Una prueba saca los textos del código y falla si a un idioma le
  falta uno, le sobra o no tiene los mismos huecos.
- **La página recibe el catálogo antes de pintar**, en `/textos.js`. Cambiar de idioma la recarga: las
  terminales viven en el servidor y siguen abiertas.
- **Lo que ManAgents busca no se traduce**: los nombres de los ficheros de la bóveda, las claves de sus
  cabeceras, `#auto`, `#revisar` y las claves de `config.json`. Los campos de la bitácora sí («Seguir por»,
  «Next step»), y al leerlos valen los de cualquier idioma: cambiarlo no deja atrás las notas de antes.
- **Las notas tampoco se traducen**: cada uno las escribe en su idioma. La única excepción es la frase que
  sale bajo el nombre del proyecto: si la ficha trae `resumen_en` (o el código de otro idioma), se ve esa
  al elegirlo; si no, `resumen`.
- **Un informe en borrador se rehace** si se abre en otro idioma; uno conservado ya no cambia.

Añadir otro es su línea en `managents/idioma.py`, su catálogo, sus textos largos y su demostración.

## Seguridad

- El servidor escucha solo en `127.0.0.1`.
- Cada arranque crea una llave aleatoria, que toda la API exige en la cabecera `X-ManAgents-Token`. Viaja
  en el fragmento del enlace (`#t=…`), que el navegador no envía al servidor; la página la guarda en
  `sessionStorage` y la borra de la dirección.
- Se rechaza cualquier petición con un `Host` o un `Origin` que no sea el del propio panel.
- La API recibe proyectos, identificadores y acciones, y los busca entre lo que el servidor conoce. La
  única entrada libre son las pulsaciones hacia una terminal que abrió el panel
  ([por qué](diseno-sesion-en-navegador.md#seguridad)).
- Para que la aplicación de escritorio lo encuentre, el servidor apunta su puerto y su llave en
  `$XDG_RUNTIME_DIR/managents/panel.json`, que solo lee esta cuenta, y lo vacía al parar. Otro proceso de la misma
  cuenta puede leerlo, como ya podía leer la llave del navegador: por eso el panel no deja aflojar las reglas. El
  agente de OpenCode, que trabaja aislado, no ve esa carpeta. La demostración no se apunta.
- Los ficheros estáticos son una lista cerrada que se lee al arrancar; tras cambiar la web hay que
  reiniciar `managents`. La política de contenido solo admite recursos propios.
- El Markdown de la bóveda se muestra escapado.

## API

Todas las rutas de `/api/` exigen la llave. Las de la terminal están en el documento de la sesión.

| Ruta | Para qué |
|---|---|
| `GET /api/proyectos`, `GET /api/proyecto?nombre=` | La lista y el detalle de un proyecto |
| `POST /api/tarea`, `POST /api/archivar` | Marcar una tarea; archivar las hechas |
| `GET /api/archivadas?nombre=` | Las tareas ya archivadas, con su fecha |
| `POST /api/sesion`, `POST /api/ficha` | Abrir o reanudar una sesión; crear la ficha |
| `POST /api/borrar` | Borrar una conversación |
| `GET /api/baja?nombre=`, `POST /api/baja` | Qué se borraría de un proyecto y qué lo impide; borrarlo, con `confirmacion` |
| `GET /api/reglas?nombre=`, `POST /api/reglas` | Qué controles y qué reglas están puestos; activar los controles |
| `POST /api/regla` | Encender una regla apagada en ese proyecto |
| `GET /api/servicios?nombre=`, `POST /api/servicio` | Estado de los servicios; arrancar o parar |
| `GET /api/registro?nombre=&servicio=` | Registro de un servicio |
| `GET /api/agentes?nombre=`, `GET /api/agente?nombre=&id=` | Agentes de un proyecto; registro de uno |
| `POST /api/agente` | `lanzar`, `parar`, `adjuntar`, `conservar` o `borrar` |
| `GET /api/informe?nombre=&id=` (o `&fichero=`) | Informe de un agente, o uno guardado |
| `GET /api/textos` | El catálogo del idioma de ahora, para la aplicación de escritorio |
| `GET /api/cuota`, `GET /api/coste` | Cuota restante; coste por proyecto |
| `POST /api/idioma` | Cambiar el idioma y recordarlo |

## Configuración y ficheros

`~/.config/managents/config.json` es opcional. Una clave desconocida o mal escrita impide arrancar y el
mensaje dice cuál es. Hay un ejemplo en
[`managents/ejemplo/es/config.json`](../managents/ejemplo/es/config.json).

| Clave | Qué es | Por defecto |
|---|---|---|
| `boveda`, `proyectos` | Carpetas de las notas y de los repos | `~/Boveda`, `~/Projects` |
| `sesiones`, `codex`, `opencode` | Dónde guarda sus datos cada herramienta | Las suyas habituales |
| `cache`, `datos` | Lo que se puede regenerar y lo que se conserva | `~/.cache/managents`, `~/.local/share/managents` |
| `papelera` | La del sistema, a donde van los proyectos borrados | `~/.local/share/Trash` |
| `terminal` | Orden que abre la terminal externa; `{dir}` es el proyecto | Konsole |
| `aviso_contexto` | Tokens a partir de los que una sesión es pesada | 150000 |
| `tope_resumen` | Caracteres del resumen de arranque | 7000 |
| `servicios` | Servicios de cada proyecto | Ninguno |
| `tope_agente` | Minutos que puede trabajar un agente | 30 |
| `modelo_agente` | Modelo que sale marcado al lanzar un agente | Ninguno |
| `herramienta`, `herramientas` | Herramienta por defecto; modelo y ejecutable de OpenCode | `claude-code`; lo detectado |

## Distribución

**Instalación.** El paquete se instala con pipx y no tiene dependencias. Necesita Python 3.11, la
primera versión con `termios.tcsetwinsize`, que usa la terminal del panel. La web, la demostración, los
textos de cada idioma y el plugin de OpenCode van dentro como datos; una prueba comprueba que no se quede fuera ningún fichero.

**Aplicación de escritorio.** Va aparte del paquete de pipx, que sigue sin dependencias. Es otra cara del mismo servidor:
se conecta al que esté en marcha o arranca uno con `managents --escritorio`, así que la web y la aplicación ven las
mismas sesiones. Se compila en `escritorio/` con Rust, GTK 4.14, libadwaita 1.5 y VTE 0.76 (las versiones de Ubuntu 24.04)
o posteriores.

- Copia el reparto, las medidas y los textos de la web. La ventana está en `ventana.rs` y cada parte en su fichero:
  `cabecera.rs`, `identidad.rs` (la columna del proyecto), `sesiones.rs` (el centro), `notas.rs` y `vivo.rs`. Las ventanas de
  encima parten de `dialogo.rs`: `alta.rs`, `baja.rs`, `reglas.rs` y `registro.rs` (registros e informes). Los colores y
  tamaños, en `estilo.css`: la letra va un 8 % mayor que el número de la web porque allí la agranda `size-adjust`.
- Con la ventana estrecha ceden las columnas y la cabecera (`ventana.rs` · `estrecha`). Si la cabecera pide más ancho del que
  hay, GTK agranda todo el contenido y se sale por la derecha: por eso la cuota se queda en sus porcentajes, luego sobra
  el nombre y al final la cuota entera. Lo que pide en cada corte lo mide una prueba de `cabecera.rs`.
- La escena (`escena.rs` y `escena.glsl`) llena la ventana por detrás de todo y centra el sistema en el hueco del visor, con
  la cámara, las semillas y los colores de la web. Bajo los paneles no pinta estrellas, porque GTK no desenfoca lo de detrás.
  Con poco alto se queda solo el cielo, y en el modo sesión no se pinta.
- La escena se apaga con el botón de su esquina, y se recuerda; con `--sin-escena`, solo esa vez. Sin ella la ventana la pinta
  el procesador, que gasta bastante menos memoria, y «En vivo» enseña un medidor plano en vez de la órbita. Quién pinta se
  decide al arrancar: si se arrancó apagada, vuelve al abrir otra vez. Si el equipo no da OpenGL, se sigue sin ella.
- Si la gráfica no llega, la escena se pinta con menos píxeles y se agranda (`escena.rs` · `Calidad`, `agrandar`). Baja con
  dos medidas malas seguidas, porque una puede ser de otro programa, y al volver a verse prueba un paso más arriba.
- La órbita en vivo (`orbita.rs`) lleva las medidas, la cámara y los ritmos de la web, pero la dibuja GTK, sin sombreadores
  propios. Lo caro no es dibujarla sino repintar la ventana: unas 30 veces por segundo si pasa algo y 12 si solo se mece.
- El reloj de las dos (`piezas.rs` · `dar_cuerda`) se para si no se ven y con «reducir movimiento», que GTK dice en dos
  ajustes: el de las animaciones y, desde la 4.22, uno propio.
- Apuntar a un planeta enseña su ficha y pulsarlo lo elige, también en la lista, y al revés. Al elegir otro proyecto, su
  sistema se va sin esperar a los datos, y los planetas del nuevo salen todos en 0,6 s, sean 5 o 50 (`escena.rs` ·
  `dar_paso`, `espera_de`).
- Buscar se hace en la aplicación, sin preguntar al servidor: filtra tareas, sesiones y planetas. «/» lleva al buscador, salvo
  en un campo o en la terminal, donde la tecla es suya; Escape lo quita y devuelve el teclado a la terminal si se venía de ella.
- Las notas se repintan enteras al cambiar una tarea, sin moverse de sitio ni soltar el teclado (`ventana.rs` ·
  `sin_moverse`). Una ventana suelta el teclado antes de cambiar lo que lleva dentro (`dialogo.rs` · `vaciar`): si no, GTK lo
  sigue dando por suyo del botón que ya no está y el campo nuevo no lo coge.
- Lo que está en marcha (servicios y agentes) lo lleva `ventana/marcha.rs`: pregunta cada 6 s, o cada 2,5 s con algo
  cambiando o un registro abierto, y solo repinta si la respuesta es otra. Con la ventana minimizada o sin verse
  (`is_suspended`) no pregunta. Mandar algo empieza otra vuelta y deja sin efecto la que hubiera, para que una respuesta
  vieja no tape la nueva.
- Si al repintar desaparece el botón que tenía el teclado (el de arrancar, al arrancar), pasa al «Registro» de lo mismo.
- Al cambiar de idioma se vuelve a montar la ventana entera (`cambiar_de_idioma`), que se queda donde estaba. Las sesiones
  son del servidor y vuelven con la foto, como al abrirla.
- VTE contesta a las consultas que lleva la salida guardada de una sesión. `terminal.rs` tira esas respuestas hasta que ha
  leído la foto entera: si no, le llegarían a la herramienta como tecleadas.
- Las teclas y el tamaño de cada sesión salen por una cola con su hilo (`terminal.rs` · `Cola`): junta lo seguido y manda de
  uno en uno, así que llegan en orden sin parar la ventana. Una sesión nueva nace con el tamaño de su hueco, que se mide
  antes de abrirla con una terminal vacía (`medir_el_hueco`).
- Si se corta la conexión, antes de cada intento vuelve a leer dónde está ManAgents, y si es otro se pasa a él. Cerrar la
  ventana no para nada; «Salir» para el ManAgents que arrancó la aplicación, nunca el que arrancó la persona.
- GTK 4 deja las teclas muertas de Wayland al método de entrada del escritorio, y KDE sin IBus ni Fcitx no tiene: «´a»
  llegaba como «a». Al arrancar, si no hay ninguno, se le pide a GTK que las componga él (`main.rs`).
- La aplicación y el servidor llevan un número de contrato (`CONTRATO`, en `encuentro.py` y `encuentro.rs`), que va en el fichero
  de encuentro. Si no es el mismo, no se conecta y dice cuál hay que actualizar, también si cambia con la ventana abierta. Se
  sube en los dos al cambiar algo que el otro, sin actualizar, no entendería. No es la versión: la mayoría no lo cambian.
- Lo que se dice antes de dar con el servidor, o con uno viejo que no trae un texto, sale del `en.json` que va compilado
  dentro (`idioma.rs` · `DE_SERIE`).
- `escritorio/instalar.sh` pone el programa, el icono y la entrada del menú en la cuenta, sin `sudo`, y vale para la descarga y
  para el repositorio. La entrada se llama como la aplicación, que es como Wayland le pone el icono, y lleva la ruta entera.
  Al acabar avisa a KDE, que si no, no enseña el icono en lo que ya estaba abierto hasta volver a entrar.
- La descarga la hace la CI en Ubuntu 24.04 (`herramientas/ci/empaquetar.py`), con las licencias de lo que lleva dentro, y la
  prueba allí y en Arch abriéndola desde su entrada del menú (`comprobar_paquete.sh`). Para publicar una versión: subir la de
  `escritorio/Cargo.toml` y la de `pyproject.toml`, poner la etiqueta `v…` y publicar el borrador que deja `publicar.yml`.
- El último proyecto, la sesión que se veía y el ancho se guardan en `~/.local/share/managents/escritorio.json`.
- `managents-escritorio --demo` abre la demostración y la para al cerrar la ventana. Las pruebas que necesitan pantalla
  van aparte: `cargo test -- --ignored`.

**Demostración.** `managents --demo` monta en una carpeta temporal una bóveda, sesiones, costes y cuota
inventados. En lugar de Claude Code abre un programa que simula un turno, así que no gasta tokens ni
toca los datos reales. Usa el `config.json` de ejemplo cargado como uno de verdad: si deja de ser válido,
las pruebas fallan. Al salir para sus servicios y borra la carpeta.

**Integración continua.** GitHub Actions pasa las pruebas con Python 3.11 a 3.14 e instala el paquete
con pipx en la primera y la última. Después arranca la demostración instalada y compara con el repo cada
fichero de la web que sirve, y mira la página en los dos idiomas. Las acciones van fijadas por commit y el flujo solo tiene permiso de
lectura.

**Animaciones del README.** Enseñan la aplicación de escritorio, que es la cara principal, salvo la del panel web. Se graban
con la demostración ([receta](../herramientas/navegador/LEEME.md)). Son WebP animados: GitHub no reproduce en el README un
vídeo guardado en el repo, y en GIF pesarían el triple.

**Cabecera e idiomas del README.** Está en más idiomas que el panel: los que no son español ni inglés citan los
botones en inglés. El rótulo y las píldoras de idioma son SVG que dibuja `herramientas/readme/cabecera.py`, que
explica cómo añadir otro.

## Limitaciones

- Solo se ha probado en Linux. Los servicios y el tope de los agentes necesitan systemd de usuario.
- No está pensado para usarse desde otra máquina.
- «Adjuntar» a un agente abre la terminal externa, no una pestaña del panel.
- El formato de los registros de Codex sale de fuentes de la comunidad y no se ha contrastado con una
  cuenta real.
- Las integraciones dependen de opciones y formatos que cambian entre versiones de cada herramienta.
