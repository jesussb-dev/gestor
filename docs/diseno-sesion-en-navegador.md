# Diseño de la sesión en el navegador

Cómo funciona una sesión de agente abierta dentro del panel: la terminal, la columna «En vivo» y la
órbita. El diseño general está en [`diseno.md`](diseno.md).

## Qué ofrece

Una sesión se abre en el **modo sesión**: la herramienta real en una terminal y, al lado, qué contexto,
skills y archivos está usando en ese momento.

```
┌ ✦ ManAgents  [← Cabina] │ ● Faro · 13 nov   ● Marea · 14 nov   +          [Buscar…] ┐
│ ┌───────────────────────────────────────────────┐ ┌───────────────────────────┐  │
│ │ ● Faro · 13 nov     Opus · rama main       ⤢ ✕ │ │ [En vivo]  [Tareas]       │  │
│ │                                               │ │      órbita en vivo       │  │
│ │   la herramienta de verdad                    │ │  aro = contexto           │  │
│ │                                               │ │  lunas = archivos         │  │
│ │                                               │ │  rombos = skills          │  │
│ │                                               │ ├───────────────────────────┤  │
│ │                                               │ │ SKILLS                    │  │
│ │ > ▌                                           │ │ ARCHIVOS                  │  │
│ └───────────────────────────────────────────────┘ └───────────────────────────┘  │
└──────────────────────────────────────────────────────────────────────────────────┘
```

- Hay una pestaña por sesión abierta, de cualquier proyecto. «← Cabina» vuelve sin cerrar nada.
- Recargar o cerrar la página no afecta a las sesiones: al volver se repintan.
- Reanudar una sesión que ya está abierta lleva a su pestaña.
- Si la herramienta termina, la pestaña conserva su última pantalla hasta que se cierre. Cerrar una
  sesión viva pide confirmación.
- «⤢» pone la terminal a todo lo ancho y «Abrir en Konsole» usa la terminal externa.
- En la cabina, el planeta de una sesión abierta lleva un halo verde y su fila ofrece «Volver».

## Decisiones principales

### Una terminal real, no una conversación redibujada

El panel incrusta la herramienta tal cual. Dibujar la conversación a partir de su salida estructurada
sería más vistoso, pero obligaría a rehacer los permisos, las órdenes con `/` y las interrupciones, y se
rompería con cada versión.

### Un flujo HTTP y envíos `POST`, no un WebSocket

| Opción | A favor | En contra |
|---|---|---|
| **Flujo HTTP para la salida y `POST` para las teclas** | Usa la misma comprobación de llave que el resto de la API, sin protocolo propio | Un envío por ráfaga de teclas, que la página debe ordenar |
| WebSocket sobre `http.server` | Un solo canal en los dos sentidos | El navegador no puede ponerle cabeceras, así que la llave iría en la dirección; hay que escribir el protocolo |
| `ttyd` o `tmux` | Ya hechos y probados | Otra dependencia, y otra página fuera de la seguridad del panel |

### Ganchos para las herramientas y transcripción para el contexto

«En vivo» tiene que ser inmediato, y una herramienta en marcha tarda entre 3 y 4 segundos en aparecer en
la transcripción de Claude Code. Los ganchos avisan al instante, antes y después de cada uso, a cambio de
lanzar un proceso pequeño. El contexto no llega por los ganchos, así que sale de la transcripción. Leer lo
que pinta la terminal se descartó porque depende del dibujo de cada versión.

## Seguridad

El navegador sigue sin elegir qué se ejecuta: la orden la compone el servidor. La única entrada libre son
las **pulsaciones hacia una terminal que abrió el propio panel**. Exigen la misma llave, `Host` y `Origin`
que toda la API y un identificador de terminal que solo emite el servidor.

La consecuencia es que quien tenga la llave de ese arranque puede escribir a un agente capaz de ejecutar
órdenes en la máquina.

La política de contenido admite estilos en línea porque xterm.js inserta sus propias hojas de estilo y sin
ellas pierde colores y negritas cuando no pinta con WebGL. Los scripts siguen limitados a los del panel.

## La terminal

### En el servidor (`managents/terminales.py`)

Cada orden corre en su propia pseudoterminal y en su propia sesión de procesos. Un hilo lee su salida, la
reparte a las páginas conectadas y guarda los últimos 512 KB para repintar.

Un programa a pantalla completa, como Claude Code, activa sus modos una sola vez, al empezar: pantalla alternativa,
ratón, pegado seguro. Al tirar ese principio, `terminales.py` apunta los modos que se van con él y los manda delante
al repintar; sin ellos, la página recargada pintaba en la pantalla normal y se llenaba de restos. Además le cambia el
tamaño un instante a la sesión, para que vuelva a pintarlo todo. El recorte nunca parte una secuencia de escape.

- **Arranque.** Un trampolín de Python prepara la pseudoterminal y ejecuta la orden. Evita
  `preexec_fn` y `pty.fork()`, que no son seguros en un servidor con hilos, y corre aislado
  (`python -I`) para que la carpeta del proyecto no entre en su ruta de módulos.
- **Tamaño.** La página dice cuánto mide su hueco en cada petición, así que la sesión nace con el tamaño
  correcto.
- **Entorno.** Se quitan las variables con las que Claude Code marca lo que lanza. Si `managents` se arrancó
  desde una sesión de Claude Code, heredarlas impediría guardar la transcripción.
- **Cierre.** Se envía SIGHUP al grupo de procesos y, si a los 3 segundos sigue vivo, SIGKILL. Al parar
  `managents` se cierran todas las sesiones, que después se pueden reanudar.
- **Identidad.** Una sesión nueva de Claude Code nace con un identificador elegido por el panel, que así
  sabe cuál es antes del primer turno.

### El flujo

`GET /api/terminales/flujo` es una respuesta que no se cierra, con una línea JSON por suceso. Hay un único
flujo para todas las terminales porque el navegador limita las conexiones simultáneas a un mismo sitio.

| Suceso | Significado |
|---|---|
| `alta`, `baja` | Una terminal se abre o se cierra |
| `salida` | Bytes de la terminal, en base64 |
| `fin` | La orden terminó, con su código |
| `vivo` | Nuevo resumen de «En vivo» |
| `al_dia` | Acaba la foto inicial |
| `latido` | Cada 15 segundos sin novedades |

Al conectar, la página recibe una foto de lo que hay: cada terminal con su salida guardada y su último
resumen. Por eso recargar no pierde nada.

A una página que no lee se le corta el flujo si acumula 256 sucesos o si un envío tarda más de 30
segundos. Sin ese límite, una página parada haría crecer la memoria del servidor sin fin. La página
vuelve a conectar sola y recibe otra foto.

### Teclas, tamaño y cierre

`POST /api/terminal` admite tres acciones: `teclas`, `tamano` y `cerrar`. La página envía las teclas en
cola, con un solo envío en vuelo y hasta 8.192 caracteres en cada uno, para que lleguen en orden aunque se
pegue un texto largo. Escribir en una sesión terminada devuelve 409.

Con dos páginas abiertas, las dos ven lo mismo y el tamaño lo fija la última que lo cambie.

### En la página

`terminal.js` envuelve xterm.js: colores, ajuste al hueco, pintado y copia. `sesion.js` lleva el flujo, la
cola de teclas, las pestañas y la vista. Solo la terminal visible usa un contexto WebGL.

En Firefox el pintado con WebGL está apagado, porque en algunos equipos intercambia el rojo y el azul.
Sin WebGL el interlineado es 1, para que los dibujos hechos con bloques no salgan a franjas, y
`dibujarBloques` los pinta como rectángulos: con la letra, los bordes quedaban a medio píxel y la mascota de Claude Code salía cuadriculada.
`?sinwebgl=0` lo enciende y `?sinwebgl=1` lo apaga en cualquier navegador.

Los anchos de los caracteres salen del complemento `unicode-graphemes`: los que trae xterm son de Unicode 6 y dan
una columna a los emojis, a los que Claude Code da dos; al repintar por partes, quedaban letras de más en esas líneas.

Las tildes en Firefox no pasan por la composición de xterm, que espera otros códigos de tecla y escribía « aá» por
«á»: `terminal.js` deja fuera esas teclas y manda el resultado del suceso `input`.

## «En vivo»

| Dato | Qué se enseña | De dónde sale |
|---|---|---|
| Contexto | Tokens del último turno, cuánto ha subido y el umbral de aviso | Transcripción |
| Modelo | El que está respondiendo | Transcripción |
| Archivos | Ruta, si se leyó, editó o creó, y cuáles se tocan ahora | Ganchos |
| Skills | Las usadas y cuántas hay cargadas | Ganchos y transcripción |
| Rama | La del proyecto | git |

### Los ganchos

Viajan solo con la sesión que abre el panel (`--settings`): ni los ajustes de la persona ni el repo
cambian. `managents/gancho.py` se ejecuta en cada suceso, añade una línea a un fichero de avisos y termina.
Siempre sale con código 0 y sin escribir nada, para no estorbar a la sesión.

Apunta el suceso, la hora, la herramienta y la ruta o la skill. No guarda el contenido de los ficheros ni
lo que escribe la persona; de una orden con `/` solo queda el nombre. Los avisos se borran al cerrar la
terminal.

### El seguimiento

Un hilo (`vivo.Vigia`) mira cada 0,4 segundos los avisos y la transcripción de las sesiones abiertas, y
publica el resumen por el flujo si algo ha cambiado.

Un archivo se está tocando «ahora» si hay aviso de inicio sin aviso de fin. Como una lectura dura
milisegundos, la marca se mantiene al menos 1,5 segundos. Una herramienta denegada nunca envía el aviso de
fin, así que esas marcas se limpian al acabar el turno. Editar un archivo prevalece sobre haberlo leído.

### Con OpenCode

La misma información llega por un plugin que ManAgents carga solo en sus sesiones y que escribe avisos en
el mismo formato. OpenCode no avisa de sus skills, y la columna lo dice. El plugin también frena el primer
mensaje que fuera a ir a un modelo distinto del elegido
([detalles](herramientas/opencode.md)).

## La órbita

Resume «En vivo» en un dibujo. La sesión es un planeta:

| En la órbita | En la sesión |
|---|---|
| Aro dorado | Contexto. La marca es el umbral de aviso; lo que lo pasa se pinta en coral |
| Lunas | Archivos: doradas si se han editado, azules si solo se han leído |
| Luna que crece y suelta ondas | El archivo que se toca ahora |
| Rombos violetas | Skills usadas |

Se ven como mucho las 12 lunas más recientes y 6 rombos; las listas de debajo enseñan más. Los archivos
editados van delante y los leídos detrás: una luna que pasa de leída a editada cambia de color y viaja
hasta su nuevo sitio.

La dibuja la misma escena de three.js que la cabina, encogida al hueco de la columna y con el resto
apagado. Tiene un estilo plano, sin relieve ni efectos, para que se lea bien en poco espacio. Se gira
arrastrando y vuelve a su sitio con doble clic. Con «reducir movimiento» queda quieta y, sin WebGL, la
sustituye un medidor plano de contexto.

## Tareas y buscador

La columna tiene dos pestañas: «En vivo» y «Tareas». La segunda enseña las tareas del proyecto de la
sesión visible, con las mismas acciones que en la cabina. Al cambiar a una sesión de otro proyecto, ese
proyecto pasa a ser el elegido. Las tareas se vuelven a leer al acabar cada turno, porque la sesión puede
haberlas cambiado.

El buscador mira en las tareas y las sesiones del proyecto, sin distinguir acentos ni mayúsculas. En el
modo sesión enseña los resultados en la columna; Escape los quita y devuelve el teclado a la terminal. La
tecla `/` enfoca el buscador solo fuera de la terminal, donde pertenece a la herramienta.

## Limitaciones

- Parar `managents` cierra las sesiones abiertas.
- Los archivos que una sesión cambia con órdenes de terminal (`sed`, `mv`…) no salen en «En vivo»: solo
  cuentan las herramientas de lectura y edición.
- En una sesión reanudada, los archivos y las skills cuentan desde que se abre en el panel.
- Las sesiones abiertas en la terminal externa no tienen «En vivo».
- El navegador se reserva algunos atajos, como Ctrl+W, Ctrl+T y Ctrl+N, que no llegan a la terminal.
- Pegar imágenes en la terminal del panel no está comprobado.
