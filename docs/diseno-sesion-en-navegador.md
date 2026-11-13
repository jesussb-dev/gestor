# Sesión en el navegador

Diseño de las fases 5 a 7 del Gestor. Estado: **aprobado el 2026-11-13**.
Continúa `docs/diseno.md`; lo que aquí no se menciona sigue como allí.
El plan de la fase 5 está en `docs/plan-fase-5-terminal.md`.

## Qué se quiere y por qué

Hoy «Nueva sesión», «Reanudar» y «Crear ficha» abren Konsole (`gestor/lanzador.py` · `lanzar`).
Eso saca al usuario de la cabina y rompe su estética. El usuario quiere que la sesión de Claude
Code se vea dentro del Gestor y, además, personalizada: que muestre en tiempo real el contexto
usado, las skills y los archivos que la sesión está tocando o ha tocado.

Lo que decidió el usuario:

- Terminal de verdad dentro del panel (el mismo Claude Code), no una conversación redibujada.
  Lo eligió después de avisarle de que relaja la regla «el navegador nunca envía órdenes».
- Panel propio con contexto, skills y archivos «en tiempo real».
- Disposición C de las maquetas: modo sesión con órbita en vivo
  (`.superpowers/brainstorm/4362-1794577543/content/sesion-disposicion.html`, fuera de git).

Todo lo demás de este documento son decisiones mías; las que más pesan están en
«Decisiones por confirmar», al final.

## Objetivos

1. Abrir y reanudar sesiones dentro del panel con el Claude Code real y la misma orden que hoy
   (resumen de arranque, `--add-dir` de la bóveda, nombre de la sesión).
2. **Modo sesión**: terminal grande, columna «En vivo» siempre a la vista, una pestaña por
   sesión abierta y un botón para volver a la cabina sin cerrar nada.
3. **En vivo**: contexto, skills y archivos de la sesión, al instante.
4. **Órbita en vivo**: la sesión es su planeta; el aro es el contexto, las lunas son los
   archivos y los rombos son las skills.

## Lo que no se hace (por ahora)

- Redibujar la conversación con tarjetas propias.
- «Adjuntar» a un agente dentro del navegador: sigue abriendo Konsole.
- Que una sesión abierta sobreviva a parar `gestor`: se cierra, como al cerrar Konsole, y se
  recupera con «Reanudar».
- Archivos que la sesión toca con órdenes de Bash (`sed`, `mv`…): no se pueden saber con
  fiabilidad. Solo cuentan Read, Edit, Write y NotebookEdit.
- Lo que una sesión reanudada tocó antes de abrirla en el panel: «En vivo» cuenta desde que se
  abre aquí.
- Usar el panel desde otra máquina: sigue en `127.0.0.1`.

## Lo que sería un fracaso aunque funcione

- Que escribir vaya con retraso, o que las teclas se pierdan o lleguen desordenadas.
- Que se pueda escribir en una sesión sin la llave de este arranque.
- Que cerrar la pestaña del navegador, recargarla o volver a la cabina mate la sesión.
- Que al parar `gestor` quede un `claude` huérfano.
- Que la cabina de hoy pierda fluidez por tener sesiones abiertas.

## Restricciones

- Servidor: solo biblioteca estándar de Python.
- Web sin paso de compilación. Lo de fuera se copia en `gestor/web/vendor/`, sin CDN. Entra
  xterm.js (`@xterm/xterm` 6.0.0, `@xterm/addon-fit` 0.11.0 y `@xterm/addon-webgl` 0.19.0, MIT):
  unos 475 KB en total.
- Estilos con Tailwind (`npm run css`). Tras añadir ficheros a `gestor/web/`, reiniciar `gestor`.
- No se tocan los ajustes de Claude Code del usuario ni el repo de ningún proyecto: los ganchos
  viajan solo con la sesión que abre el panel (`--settings`).
- Parada tras cada fase para que el usuario la pruebe.

## La regla que cambia

«El navegador nunca envía órdenes: solo proyecto, identificador y acción» gana una excepción:
**las pulsaciones de teclado hacia una terminal que el propio panel abrió**.

Lo que se mantiene: el navegador no elige qué se ejecuta. La orden de `claude` la sigue
componiendo el servidor (`orden_de_sesion`, `orden_de_ficha`). Las pulsaciones exigen la misma
llave en la cabecera, el mismo `Host` y el mismo `Origin` que el resto de la API, y un
identificador de terminal que solo emite el servidor.

Lo que cambia de verdad: quien tenga la llave de este arranque puede escribirle a un `claude`
que ejecuta órdenes en la máquina.

## Caminos considerados

**Qué se incrusta.** Terminal real (elegida por el usuario) frente a una conversación dibujada
por el Gestor sobre `claude -p --output-format stream-json`. La segunda es más vistosa, pero
obliga a rehacer permisos, órdenes con `/` e interrupciones, y se rompe con cada versión.

**Cómo viajan los datos entre página y servidor.**

| Camino | A favor | En contra |
|---|---|---|
| Flujo HTTP del servidor a la página y `POST` para las teclas (**elegido**) | Usa la comprobación de `X-Gestor-Token` tal cual; sin protocolo propio; se prueba con `http.client` | Un `POST` por ráfaga de teclas; la página debe enviarlas en cola para que no se desordenen |
| WebSocket escrito a mano sobre `http.server` | Un solo canal en los dos sentidos | El navegador no puede mandar cabeceras en un WebSocket: la llave iría en la dirección. Hay que escribir y probar el protocolo |
| `ttyd` o `tmux` | Hecho y probado | Dependencia nueva; otra página u otro puerto fuera de la seguridad del panel |

**De dónde sale «En vivo».**

| Camino | A favor | En contra |
|---|---|---|
| Ganchos de Claude Code solo para esa sesión, con `--settings` (**elegido para herramientas**) | Instantáneo: avisa antes y después de cada herramienta, con su ruta | Lanza un proceso pequeño por herramienta; depende de otra pieza de Claude Code |
| Transcripción `.jsonl`, como ya hace el panel (**elegido para el contexto y como respaldo**) | Nada nuevo; trae el uso de tokens y las skills cargadas | Medido: una herramienta tarda entre 3 y 4 s en aparecer |
| Leer lo que pinta la terminal | Nada que configurar | Frágil: depende del dibujo de Claude Code |

**Disposición.** A (dentro de la cabina), B (modo sesión) y C (modo sesión con órbita). El
usuario eligió C. Se construye B primero y la órbita encima: si la órbita se complica, B ya
sirve sola.

## Diseño

### Lo que se ve

```
┌ ✦ Gestor  [← Cabina] │ ● Gestor · 13 nov   ● Proyecto · R4   +          [Buscar…] ┐
│ ┌───────────────────────────────────────────────┐ ┌───────────────────────────┐ │
│ │ ● Gestor · 13 nov   Opus · rama main       ⤢ ✕ │ │      órbita en vivo       │ │
│ │                                               │ │  aro = contexto (84,2k)   │ │
│ │   Claude Code de verdad                       │ │  lunas = archivos         │ │
│ │                                               │ │  rombos = skills          │ │
│ │                                               │ ├───────────────────────────┤ │
│ │                                               │ │ SKILLS   2 usadas · 41    │ │
│ │                                               │ │ ARCHIVOS 3 edit. · 3 leí. │ │
│ │ > ▌                                           │ │  ● gestor/terminal.py     │ │
│ └───────────────────────────────────────────────┘ └───────────────────────────┘ │
└──────────────────────────────────────────────────────────────────────────────────┘
```

- **Entrar.** «Nueva sesión», «Reanudar» y «Crear ficha» abren el modo sesión. Reanudar una
  sesión que ya está abierta en el panel lleva a su pestaña; no abre otra.
- **Barra.** «← Cabina» y una pestaña por sesión abierta, de cualquier proyecto, con el color
  de su proyecto. Cada pestaña se cierra con su aspa; si la sesión sigue viva, pide confirmar.
- **Terminal.** Colores y letra de la cabina (fondo `abismo`, cursor `oro`, la familia
  monoespaciada del tema). Se ajusta sola al tamaño del hueco.
- **En vivo.** Órbita arriba, listas de skills y archivos debajo. Hasta que exista la órbita
  (fase 7), el contexto se ve como el medidor plano de la maqueta B.
- **En la cabina.** Una sesión abierta se distingue: su planeta lleva halo y el rótulo «sesión
  abierta», y su fila ofrece «Volver» en vez de «Reanudar».
- **Al terminar.** Si `claude` sale (`/exit`, Ctrl+D), la pestaña queda marcada como terminada
  con su última pantalla hasta que se cierre a mano.
- **Konsole.** Se conserva como acción secundaria («Abrir en Konsole»), con el código de hoy.

### Piezas

Servidor:

- `gestor/terminales.py` (nuevo). Abre cada `claude` en una pseudoterminal (`pty`), en sesión
  propia y en la carpeta del proyecto. Un hilo lee su salida y la reparte; guarda la salida
  reciente de cada terminal para repintarla si la página se recarga. Acepta teclas, cambios de
  tamaño y cierre. Al parar `gestor`, cierra todas (SIGHUP y, si no basta, SIGKILL).
- `gestor/vivo.py` (nuevo). Escribe los ajustes de ganchos de una sesión, lee sus avisos y
  compone el resumen «En vivo». El contexto y las skills cargadas salen de la transcripción
  (`gestor/sesiones.py` ya sabe leer su cola).
- `gestor/gancho.py` (nuevo). Lo que ejecuta el gancho: lee el JSON de la entrada estándar y
  apunta **una línea corta** (suceso, herramienta, ruta o skill, identificador, hora) en la
  caché del gestor. No copia el contenido de los ficheros.
- `gestor/lanzador.py`. `orden_de_sesion` añade `--session-id <uuid>` en las sesiones nuevas
  (así el panel sabe cuál es antes del primer turno) y `--settings <fichero>` con los ganchos.
- `gestor/servidor.py`. Rutas nuevas y política de estilos (ver «Comprobado»).

Web:

- `gestor/web/terminal.js` (nuevo): xterm.js, lectura del flujo, cola de teclas, ajuste de tamaño.
- `gestor/web/app.js`: modo sesión, pestañas, columna «En vivo», marcas en la cabina.
- `gestor/web/escena.js`: modo sesión de la escena (fase 7).
- `gestor/web/vendor/xterm/`: la librería copiada.

### API

Propuesta; quien lo construya puede ajustar nombres y formato.

- `POST /api/sesion` `{proyecto, reanudar?, fuera?}` → `{terminal, sesion}`. Con `fuera: true`
  abre Konsole como hoy. `POST /api/ficha` devuelve lo mismo.
- `GET /api/terminales` → las abiertas (para recomponer las pestañas al recargar).
- `GET /api/terminales/flujo` → **un único flujo** que no se cierra: salida de todas las
  terminales, cambios de «En vivo» y altas y bajas. Uno solo, porque el navegador limita las
  conexiones simultáneas a un mismo sitio.
- `POST /api/terminal` `{id, accion}` con `accion` = `teclas`, `tamano` o `cerrar`.

### Datos de «En vivo»

Por sesión abierta:

- **Contexto**: tokens del último turno (misma cuenta que `sesiones._extraer`), el aviso
  (`aviso_contexto`) y el aumento del último turno.
- **Skills**: cuántas hay cargadas y cuáles se han usado, con la hora. Cuenta la herramienta
  `Skill` y las órdenes con `/` que escribe el usuario.
- **Archivos**: ruta relativa al proyecto, estado (leído, editado o creado; editado gana a
  leído), veces, último toque y si se está tocando **ahora**.

«Ahora» es un aviso de inicio sin su aviso de fin. Como una lectura dura milisegundos, la marca
se mantiene a la vista un mínimo (alrededor de 1,5 s). Orden de la lista: primero lo que se
toca ahora, luego por último toque.

### Órbita (fase 7)

- Al entrar en el modo sesión, la cámara vuela hasta el planeta de la sesión y lo encuadra en
  la cabecera de «En vivo». La escena ya encuadra sobre el rectángulo de `visor`
  (`escena.js` · `encuadrar`): el modo sesión le da otro rectángulo y otro objetivo.
- **Aro**: contexto, con la marca del aviso. **Lunas**: archivos; oro si editado, azul si
  leído; late la que se toca ahora. **Rombos**: skills usadas.
- Tope de lunas a la vista (las 12 más recientes); el resto, solo en la lista. Rótulo en las
  más recientes.
- Con movimiento reducido no hay vuelo: corte directo. Sin WebGL, se queda el medidor plano.

## Fases

Cada una termina con sus pruebas en verde y una parada para que el usuario la pruebe.

- **Fase 5 · Terminal en el navegador.** Modo sesión con terminal, pestañas, «← Cabina»,
  cierre, recarga de la página sin perder la sesión y «Abrir en Konsole». Sin «En vivo».
- **Fase 6 · En vivo.** Ganchos, resumen y columna con el medidor de contexto, skills y
  archivos. Marcas de «sesión abierta» en la cabina.
- **Fase 7 · Órbita.** El modo sesión de la escena 3D.

## Verificación

- **Automática.** `tests/test_terminales.py` con pseudoterminales de verdad y una orden
  inofensiva (por ejemplo `cat`): eco, tamaño, cierre, salida guardada y limpieza al parar.
  `tests/test_vivo.py` con avisos de gancho y transcripciones de ejemplo. `tests/test_servidor.py`:
  las rutas nuevas dan 403 sin llave, con otro `Host` o con otro `Origin`.
- **A mano, fase 5.** Abrir una sesión, escribir deprisa, pegar texto largo, cambiar el tamaño
  de la ventana, recargar la página, volver a la cabina y regresar, dos sesiones a la vez,
  `/exit`, y parar `gestor` con una sesión abierta (no debe quedar ningún `claude`).
- **A mano, fase 6.** Pedir a la sesión que lea y edite ficheros y que use una skill: cada cosa
  aparece al momento. Reanudar una sesión larga: el contexto sale desde el principio.
- **A mano, fase 7.** Fluidez en la gráfica integrada con la escena y la terminal a la vez.
- La interfaz se comprueba como hasta ahora: Chrome sin ventana por el protocolo de depuración.

## Comprobado antes de escribir esto

- **xterm.js y la política de seguridad.** Con la política actual (`style-src 'self'`),
  xterm.js 6.0.0 se salta la norma: inserta hojas de estilo propias. Con el pintado por WebGL
  se ve bien igualmente; sin WebGL pierde negritas, colores e inversos. Decisión: `style-src`
  admite estilos en línea (`'unsafe-inline'`); `script-src` no cambia. El riesgo es bajo: la
  página no inserta HTML ajeno y las imágenes y fuentes siguen limitadas al propio sitio.
- **Ganchos por sesión.** `claude --settings <fichero>` con `PreToolUse` y `PostToolUse` avisa
  al instante (probado con `claude -p`). El aviso trae `hook_event_name`, `tool_name`,
  `tool_input` (con `file_path`), `tool_use_id`, `session_id`, `transcript_path` y, al acabar,
  `duration_ms`.
- **Retraso de la transcripción.** Una herramienta en marcha tarda entre 3 y 4 s en aparecer
  en el `.jsonl`. Por eso los ganchos.
- **`--session-id <uuid>`** existe en `claude` 2.1.323.

## Riesgos abiertos

- Los ganchos se probaron sin interfaz. Falta ver si en una sesión interactiva piden alguna
  confirmación. Si no sirven, «En vivo» sale de la transcripción con sus 3 o 4 s de retraso.
- El navegador se queda con algunos atajos (Ctrl+W, Ctrl+T, Ctrl+N): no llegan a la terminal.
  Pegar imágenes en la sesión no está comprobado. Para eso queda «Abrir en Konsole».
- Dos contextos WebGL a la vez (escena y terminal) en una gráfica integrada. La escena ya
  baja su calidad si el equipo no llega; hay que medirlo.
- Si `gestor` se arrancó desde dentro de una sesión de Claude Code, el `claude` hijo hereda
  sus variables de entorno: comprobar que no le afectan. (Le afectaban; resuelto en la fase 5:
  «Fase 5, decisiones de detalle» · «Entorno».)

## Lo que queda a quien lo construya

Formato del flujo y de las teclas, tamaño de la salida guardada, cómo se repinta al recargar,
nombres de rutas y funciones, cómo se dibujan lunas y rombos, y el reparto en tareas de cada fase.
También: de dónde salen las órdenes con `/` que escribe el usuario (gancho `UserPromptSubmit`
o transcripción), cuándo se borran los avisos de una terminal cerrada y qué pasa con dos
páginas del panel abiertas a la vez (propuesta: las dos ven lo mismo y el tamaño lo fija la
última que lo cambie).

## Decisiones por confirmar

Las tomé yo y el usuario las aprobó con el diseño el 2026-11-13.

1. Parar `gestor` cierra las sesiones abiertas (se recuperan con «Reanudar»). Cerrar o
   recargar la pestaña del navegador no las cierra.
2. «En vivo» usa ganchos por sesión para ser instantáneo, en vez de conformarse con la
   transcripción (3 o 4 s de retraso).
3. En una sesión reanudada, skills y archivos cuentan desde que se abre en el panel.
4. La política de estilos del panel se relaja para xterm.js.
5. Konsole se conserva como «Abrir en Konsole»; «Adjuntar» a un agente sigue en Konsole.
6. Tres fases con parada: terminal, «En vivo» y órbita.

## Fase 5, decisiones de detalle

Hecha el 2026-11-13 en la rama `fase-5-terminal`. Lo que quedó distinto de lo propuesto arriba
o que el diseño dejaba a quien lo construyera.

- **Flujo.** `GET /api/terminales/flujo` devuelve líneas JSON (`application/x-ndjson`), una por
  suceso: `alta` (con la descripción de la terminal), `salida` (bytes en base64), `fin` (con el
  código), `baja`, `al_dia` y `latido` (cada 15 s sin nada). Empieza con la foto de lo que hay:
  por terminal, su `alta` y una `salida` con lo guardado; la foto acaba en `al_dia`.
  `GET /api/terminales` no existe: la foto llega por el flujo.
- **A quien no lee se le retira.** El flujo se suelta si la página cierra la conexión, si una
  escritura tarda más de 30 s (`servidor.ESPERA_DE_ENVIO`) o si acumula 256 sucesos sin recoger
  (`terminales.ATRASO`: recibe `corte` y la conexión se cierra). Sin ese tope, una página
  parada hacía crecer la memoria del gestor sin límite. La página vuelve a pedir el flujo (al
  segundo, a los 2 s y luego cada 5 s) y recibe una foto nueva.
- **Trampolín.** Cada orden se lanza con `subprocess.Popen` y un trampolín de Python (`setsid`,
  `TIOCSCTTY`, `execvp`), sin `preexec_fn` ni `pty.fork()` porque el servidor tiene hilos. Va
  con `python -I`, para que la carpeta del proyecto no entre en su ruta de módulos.
- **Memoria.** 512 kB de salida por terminal (`terminales.MEMORIA`); al pasarse se tira lo más
  antiguo y se empieza en una línea. La descripción de la terminal lleva su tamaño de ahora
  (`filas`, `columnas`): la página repinta lo guardado con esa misma geometría y solo pide otro
  tamaño si su hueco es distinto.
- **Teclas, tamaño y cierre.** `POST /api/terminal` con `accion` = `teclas` (texto), `tamano`
  (de 2 a 500 filas y de 2 a 1000 columnas) o `cerrar`. La página envía las teclas en cola:
  un envío en vuelo y hasta 8192 caracteres cada uno. Escribir en una sesión que ya terminó da
  409. `cerrar` da de baja al momento, manda SIGHUP al grupo de la orden y, si a los 3 s sigue
  viva, SIGKILL. Al parar `gestor` se cierran todas antes de cerrar el servidor.
- **Entorno.** Las sesiones del panel nacen sin las marcas que Claude Code deja en el entorno
  de lo que lanza (`lanzador.MARCAS_DE_SESION`). Era un riesgo abierto y se confirmó: con
  `gestor` arrancado desde una sesión de Claude Code, heredaban `CLAUDE_CODE_CHILD_SESSION` y
  no guardaban la transcripción. Konsole no se ha tocado: ahí se hereda como antes.
- **Reanudar.** Reanudar una sesión que ya tiene una terminal viva devuelve esa terminal, con
  un cerrojo para dos peticiones a la vez. La sesión nueva nace con `--session-id`.
- **Web.** `terminal.js` solo envuelve xterm.js (tema, ajuste, WebGL, copiar); el flujo, la
  cola de teclas, las pestañas y la vista están en `sesion.js`. Solo la terminal a la vista
  tiene contexto WebGL. La barra de desplazamiento es la de xterm 6 y se colorea con el tema.
- **Dos páginas.** Las dos ven lo mismo; el tamaño lo fija la última que lo cambie y la otra no
  se entera hasta que recarga.

Comprobado con Chrome sin ventana (WebGL por software). Con un `claude` de mentira: abrir,
teclas, un pegado de 200 000 caracteres (llega entero), cambio de tamaño, recarga con la misma
pantalla, ida y vuelta a la cabina, reanudar dos veces la misma sesión (una sola terminal),
cambio de pestaña, sesión que acaba sola, cierre en dos pulsaciones y «Abrir en Konsole». Con el
`claude` de verdad: bienvenida con colores, `/help`, dos sesiones, `/exit`, consola del
navegador sin errores y `gestor` parado con Ctrl+C sin que quede ningún `claude`.

Sin comprobar: Ctrl+Mayús+C (necesita el portapapeles de un navegador con ventana), pegar
imágenes, los atajos que se queda el navegador y la fluidez con la gráfica de verdad.
