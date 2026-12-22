# Gestor de proyectos: bóveda Obsidian + panel web local

## Contexto

El usuario quiere un sistema para gestionar sus proyectos: ver de qué trata cada uno, arrancar
cuando quiera sesiones de Claude Code, los servicios del proyecto y un agente autónomo sobre una
tarea, y gestionar las sesiones. Le preocupa el consumo de tokens y de ventana de contexto.

Lo que se midió en su máquina (2026-11-11) y condiciona el diseño:

- Las sesiones de un proyecto grande arrancan en 68k–88k tokens y llegan a picos de 585k–967k, con hasta 50
  compactaciones. **El gasto está en sesiones maratón, no en dónde viven las notas.** Reanudar una
  sesión pesada vuelve a enviar todo ese contexto.
- Obsidian 1.15.0 está instalado, sin bóveda y sin MCP. Leer una nota por MCP cuesta lo mismo que
  leer el archivo, así que el MCP no ahorra tokens.
- Un proyecto grande ya tiene su conocimiento en el repo (`especificaciones/`, `.claude/rules/` con carga por
  ruta, `docs/operaciones/decisiones-pendientes.md` con tabla índice en las líneas 1–45).
- Claude Code 2.1.322 trae de serie lo necesario: `--append-system-prompt-file`, `--add-dir`,
  `-n/--name`, `--resume`, `-w/--worktree`, `--bg`, `claude agents --json`, `claude logs`,
  `claude attach`, `claude stop`, `claude rm`. Los `.jsonl` de sesión guardan título (`ai-title`),
  coste (`cost-state`) y uso de tokens por turno.
- Entorno: Arch, KDE Wayland, Konsole, Python 3.14, systemd de usuario activo, docker. No hay
  `jq`, `fzf` ni `tmux`.

## Decisiones tomadas con el usuario

1. Acceso a la bóveda por archivos; MCP de Obsidian opcional, no se instala ahora.
2. La bóveda es una capa fina sobre los repos; no se migra nada.
3. Se enciende: sesiones de Claude Code, servicios del proyecto y agente autónomo sobre una tarea.
4. Interfaz principal: panel web local.

## Diseño

### Bóveda (`~/Boveda`, ruta cambiable; `git init` local para tener historial)

```
Inicio.md                    índice: enlace a cada ficha
Proyectos/<Nombre>/
  Ficha.md                   ≤1,5k tokens. Cabecera `clave: valor` (proyecto, resumen, ruta, estado)
                             + qué es, estado, cómo arrancarlo, punteros a documentos del repo
  Tareas.md                  casillas `- [ ]` por ámbito (Desarrollo / Producción / Otros);
                             `#auto` marca las que puede tomar el agente autónomo
  Tareas-hechas.md           archivo de completadas
  Bitacora.md                una entrada por sesión, la más reciente arriba, ≤8 líneas
Agente/Lecciones/Proceso.md  lecciones de proceso (van en el resumen); las de herramienta, skills en Agente/Skills/
Plantillas/Ficha.md
```

- **Carga:** al iniciar sesión solo un resumen ≤2k tokens (~7.000 caracteres) = Ficha + hasta 5
  tareas abiertas + última entrada de bitácora + reglas de uso de la bóveda. Lo demás, bajo demanda.
- **Escritura:** el agente marca la tarea cuando cambia; la skill `/bitacora` añade la entrada de
  cierre, archiva las hechas y propone lecciones. Las lecciones de un proyecto siguen en la memoria
  nativa de Claude Code.
- **Nunca** secretos ni datos personales del producto (invariantes del proyecto).

### Gestor (`~/Projects/Gestor`, repo nuevo; solo biblioteca estándar de Python)

Orden `gestor` (enlace en `~/.local/bin`): arranca el servidor en `127.0.0.1` en un puerto libre,
abre el navegador y se para con Ctrl+C. El panel no guarda estado: lo lee cada vez de la bóveda,
de `~/.claude/projects`, de docker, de systemd y de `claude agents`. No llama a ningún modelo,
así que navegar por él no gasta tokens.

```
bin/gestor
gestor/config.py      ~/.config/gestor/config.json; descubre carpetas de ~/Projects y fichas
gestor/boveda.py      lee Ficha/Tareas/Bitácora, marca tareas, construye el resumen con su tope
gestor/sesiones.py    índice de sesiones leyendo la cola de cada .jsonl (título, fecha, contexto
                      del último turno, coste); caché por tamaño y fecha
gestor/lanzador.py    compone la orden de `claude` y abre Konsole
gestor/servicios.py   docker compose y unidades transitorias de systemd de usuario
gestor/agentes.py     envuelve `claude --bg`, `agents --json`, `logs`, `stop`, `rm`
gestor/servidor.py    API JSON + archivos estáticos
gestor/web/           index.html, app.js, estilo.css (sin dependencias ni compilación)
skills/bitacora/SKILL.md   enlazada en ~/.claude/skills/bitacora
tests/                unittest por módulo
```

**Panel:** tarjetas de proyecto (resumen, servicios, tareas abiertas, última actividad); al entrar
en uno: ficha, tareas con casillas, últimas entradas de bitácora, sesiones, servicios y agentes.
Enlace «Abrir en Obsidian». Un proyecto sin ficha ofrece «Crear ficha» (abre una sesión que la
redacta con la plantilla).

**Sesiones:**
- Nueva: `konsole --separate --workdir <ruta> -e claude -n "<Proyecto> · <fecha>" --add-dir
  ~/Boveda --append-system-prompt-file ~/.cache/gestor/resumen/<Proyecto>.md`
- Reanudar: igual con `--resume <id>`. La lista muestra el contexto que arrastra cada sesión y
  avisa por encima de 150k tokens, proponiendo sesión nueva con resumen.
- Cerrar: el usuario escribe `/bitacora` en la sesión.

**Servicios** (definidos en `config.json`, nunca desde el navegador):
- `compose`: `docker compose up -d` / `stop` / `ps --format json`.
- `proceso`: `systemd-run --user --unit=gestor-<proyecto>-<id>` con directorio y entorno; estado
  con `systemctl --user is-active` y comprobación de puerto; registro con `journalctl --user`.
  Siguen vivos aunque se cierre el panel.
- Proyecto de ejemplo: infra (compose), backend `:8080`, frontend `:4200`. Las órdenes exactas se toman de
  `CLAUDE.md §Comandos` y la skill de ejecución del propio proyecto.

**Agente autónomo** (solo tareas marcadas `#auto`):
- Lanza `claude --bg -w auto-<tarea> -n "auto · <Proyecto> · <tarea>" --permission-mode auto
  --add-dir ~/Boveda --append-system-prompt-file <resumen + reglas>` con la tarea como mensaje.
- Reglas: trabaja solo en su worktree; sin push, merge ni PR; si la tarea toca un área de revisión
  manual del proyecto o falta una decisión, se detiene y deja la pregunta en la bitácora; al
  acabar hace commit en su rama, escribe la bitácora y deja la tarea «pendiente de revisión».
- Tope de tiempo (30 min por defecto) con un temporizador de systemd que ejecuta `claude stop`,
  activo aunque el panel esté cerrado. `--max-budget-usd` solo existe en modo `--print`.
- El panel lista los agentes en marcha y ofrece ver registro, adjuntar en Konsole y parar.

**Seguridad del panel:** escucha solo en `127.0.0.1`; token aleatorio por arranque exigido en
cabecera en toda la API; se validan `Host` y `Origin`; la API solo acepta proyecto, identificador
y acción, nunca órdenes; el Markdown de la bóveda se muestra escapado.

## Fases (parada para que el usuario pruebe tras cada una)

1. **Bóveda.** Crear la estructura y `git init`; redactar la ficha del proyecto de ejemplo a partir de
   `CLAUDE.md`, `README.md` y `git log`, con punteros a `especificaciones/`, `.claude/rules/` y
   `decisiones-pendientes.md`; `Tareas.md` con lo que dicte el usuario; skill `/bitacora`. El
   usuario abre la carpeta en Obsidian («Abrir carpeta como bóveda»).
2. **Panel base.** Repo `Gestor` con el diseño guardado en `docs/diseno.md`; `config`, `boveda`,
   `sesiones`, `lanzador`, `servidor` y la web: proyectos, ficha, tareas, bitácora, sesiones.
   Pruebas primero en lectores y constructores.
3. **Servicios.** `servicios.py`, configuración del proyecto de ejemplo y su bloque en el panel.
4. **Agente autónomo.** Empieza con una prueba corta en un repo desechable para confirmar el
   comportamiento real de `--bg` con mensaje inicial, `-w` y modo de permisos; después
   `agentes.py` y su bloque en el panel.

Fuera de alcance: MCP de Obsidian, migrar o trocear documentos del proyecto, y un perfil ligero de
arranque (queda pendiente de medir con `/context` qué parte de los ~70k iniciales es recortable).
No se modifica nada dentro del repo del proyecto.

## Verificación

- **Fase 1:** el resumen generado no pasa de 7.000 caracteres; una sesión nueva lanzada con las
  opciones de arriba sube el contexto del primer turno en ~2k (campo `usage` del `.jsonl`);
  `/bitacora` añade la entrada y se ve en Obsidian.
- **Fase 2:** `python -m unittest` en verde; `gestor` abre el panel y muestra el proyecto de ejemplo con sus 13
  sesiones y títulos iguales a los de `/resume`; «Nueva sesión» abre Konsole con el nombre y el
  acceso a la bóveda; marcar una tarea cambia `Tareas.md` (`git -C ~/Boveda diff`); una llamada a
  la API sin token o con otro `Host` devuelve 403.
- **Fase 3:** el estado coincide con `docker ps` y `systemctl --user`; arrancar y parar backend y
  frontend desde el panel; el registro se ve; los servicios siguen tras cerrar el panel.
- **Fase 4:** en el repo desechable, una tarea `#auto` crea su worktree y su rama, no hace push,
  escribe la bitácora y el tope de tiempo la detiene; solo entonces se habilita en el proyecto de ejemplo.

## Cambios desde la aprobación

- **2026-11-12 · Orden de búsqueda y mapa.** A petición del usuario, `Agente/Reglas.md` fija el
  orden: resumen → bóveda → punto exacto del repo → explorar el repo como último recurso. Cada
  proyecto tiene `Mapa.md` (punteros al repo; no entra en el resumen). La bóveda dice dónde está
  algo y cómo va el trabajo; qué dice el código solo lo dice el repo.
- **2026-11-12 · Fase 2, decisiones de detalle.**
  - *Llave.* Va en el fragmento del enlace que imprime `gestor` (`#t=…`). La página la guarda en
    `sessionStorage` y la borra de la dirección; el HTML no la contiene. Toda la API la exige en
    la cabecera `X-Gestor-Token`, y se rechaza cualquier `Host` u `Origin` que no sea el propio.
  - *Sesiones.* Solo se lee la cola de cada `.jsonl` (256 KB, ampliable hasta 4 MB): ahí están
    siempre el título, el coste y el último turno. Título: el puesto a mano, si no el de la IA,
    si no el último mensaje. Contexto: tokens de entrada más caché del último turno del hilo
    principal; no cuentan los subagentes ni los mensajes `<synthetic>` con el uso a cero. La
    caché es en memoria, por tamaño y fecha del fichero.
  - *Tareas.* Marcar una casilla cambia `[ ]` por `[x]` en `Tareas.md`; «Archivar las hechas»
    las pasa a `Tareas-hechas.md` con la fecha. El panel no hace commits en la bóveda: los hace
    `/bitacora`.
  - *Configuración.* `~/.config/gestor/config.json` es opcional. Claves: `boveda`, `proyectos`,
    `sesiones`, `cache`, `terminal`, `aviso_contexto` y `tope_resumen`.
  - *Proyectos.* Los que tienen ficha en la bóveda, más las carpetas de `proyectos` sin ficha,
    que ofrecen «Crear ficha».
- **2026-11-12 · Rediseño de la interfaz, a petición del usuario.** La primera interfaz (una
  página larga, sin dependencias) le pareció poco atractiva y poco usable. Ahora es una cabina
  de una sola pantalla: a la izquierda, qué es el proyecto, «Nueva sesión» y por dónde seguir;
  en el centro, una escena 3D y la lista de sesiones; a la derecha, tareas, bitácora y ficha en
  pestañas; arriba, los proyectos y un buscador de tareas y sesiones.
  - *three.js.* Deja de cumplirse «sin dependencias en la web»: `gestor/web/vendor/` lleva
    three.js 0.187.0 (MIT), copiado del paquete de npm. Sigue sin haber CDN, paso de
    compilación ni dependencias de Python.
  - *Escena* (`gestor/web/escena.js`). El proyecto es un astro y sus sesiones lo orbitan:
    distancia al centro = contexto (escala de raíz cuadrada), anillo dorado = umbral, tamaño =
    coste, color = ligera o pesada. Es otra vista de la lista, no la sustituye: sin WebGL el
    visor se oculta y el panel funciona igual; con «reducir movimiento» la escena no se anima.
  - *HyperFrames* se descartó: sus bloques son primitivas para vídeo renderizado, atadas a una
    línea de tiempo y cargadas desde una CDN.
  - *Ficheros estáticos.* El servidor sirve los `.html`, `.js` y `.css` que hay en
    `gestor/web/` al arrancar; sigue siendo una lista cerrada. Tras cambiar la web hay que
    reiniciar `gestor`.
  - *Por dónde seguir.* El detalle del proyecto trae la línea «Seguir por» de la última entrada
    de la bitácora; si no la hay, la interfaz enseña la primera tarea abierta.
- **2026-11-12 · Tailwind y escena 3D detallada, a petición del usuario.** Le gustó más la
  cabina y pidió Tailwind CSS para hacer las secciones más visuales y unos gráficos 3D más
  trabajados.
  - *Tailwind 4.* La interfaz usa utilidades de Tailwind escritas en `gestor/web/app.js` e
    `index.html`. El tema (colores, tipografías, la variante `cabina:`) y lo que no cabe en
    clases están en `estilos/entrada.css`. `npm run css` lo compila a `gestor/web/estilo.css`,
    que **se guarda en el repo**: el panel sigue sin compilar nada al arrancar y sin CDN.
    Tailwind es solo una herramienta de desarrollo (`package.json`, `node_modules/` sin
    confirmar). Tras tocar clases hay que volver a ejecutar `npm run css`.
  - *Secciones.* Indicadores con gráficos (rosco de sesiones pesadas, reparto de tareas por
    ámbito, barras de coste por sesión), medidor del resumen de arranque frente a su tope,
    tarjeta de «por dónde seguir» y de la última sesión, orden de la lista de sesiones
    (recientes, contexto, coste), tareas numeradas según entran en el resumen, bitácora como
    línea de tiempo con un icono por campo y botón de copiar en los bloques de la ficha.
  - *Escena.* Todo el relieve sale de sombreadores, sin imágenes: astro con granulación y
    corona, planetas de tres clases (gaseosos con bandas, rocosos con mares y nubes, helados)
    con atmósfera y, si la sesión costó más de 100 $, anillos; nebulosa pintada una vez sobre
    una textura; cinturón de polvo dorado en el umbral; estelas, estrellas fugaces y brillo de
    posproceso (módulos `postprocessing` de three.js copiados en `vendor/addons/`, con la
    importación de `three` cambiada a la ruta local).
  - *Rendimiento.* Si el equipo no llega a unos 30 cuadros por segundo, la escena baja sola de
    resolución (hasta la mitad). Pensado para la gráfica integrada del portátil.
- **2026-11-12 · Fase 3, servicios.**
  - *Configuración.* Clave nueva `servicios` en `~/.config/gestor/config.json`: nombre del
    proyecto → lista de servicios. Si algo está mal escrito, `gestor` no arranca y dice qué.

    ```json
    {"servicios": {"MiProyecto": [
      {"id": "infra", "tipo": "compose", "nombre": "Infraestructura"},
      {"id": "backend", "tipo": "proceso", "nombre": "Backend", "directorio": "backend",
       "puerto": 8080, "orden": ["sh", "-c", "./mvnw … clean install … && exec ./mvnw … spring-boot:run …"]},
      {"id": "frontend", "tipo": "proceso", "nombre": "Frontend", "directorio": "frontend",
       "puerto": 4200, "orden": ["npm", "start"]}
    ]}}
    ```

    `id` (minúsculas, cifras y guiones) y `tipo` son obligatorios; `directorio` es relativo a
    la raíz del proyecto. Un `proceso` lleva además `orden` (lista: ejecutable y argumentos,
    sin intérprete de órdenes salvo que se pida `sh -c`), y admite `entorno` y `puerto`.
  - *compose.* `docker compose up -d`, `stop` y `ps --all --format json` en la carpeta del
    servicio. Está «en marcha» si hay contenedores arriba y ninguno caído; los que terminaron
    bien su trabajo (crear los buckets) no cuentan como caídos. «Arrancando» mientras alguno
    no está sano; «incompleto» si uno ha caído con los demás arriba.
  - *proceso.* `systemd-run --user --unit=gestor-<proyecto>-<id>.service` con el directorio,
    el `PATH` con el que se arrancó `gestor` y el `entorno` del servicio. El estado une
    `systemctl --user is-active` con el puerto (por IPv4 y por IPv6: `ng serve` solo escucha
    en `::1`): activa sin responder es «arrancando»; inactiva con el puerto ocupado es
    «puerto ocupado» por algo que no lanzó el panel, y no se arranca encima. Parar es
    `systemctl --user stop --no-block`, que acaba con todo el grupo de procesos: no queda la
    JVM viva al matar `mvnw`. Una unidad que falló se limpia (`reset-failed`) al volver a
    arrancar o al parar. La unidad lleva `SuccessExitStatus=143` para que una JVM a la que se
    pide parar no cuente como fallo.
  - *Registro.* `journalctl --user --unit=…` (200 líneas) o `docker compose logs` (60 por
    contenedor), sin códigos de color y con un tope de 60.000 caracteres.
  - *API.* `GET /api/servicios?nombre=`, `POST /api/servicio` con `proyecto`, `servicio` y
    `accion` (`arrancar` o `parar`) y `GET /api/registro?nombre=&servicio=`. El servicio se
    busca en la configuración; lo demás que mande el navegador se ignora. Una orden que tarda
    más de 20 s (bajar imágenes) sigue sola en segundo plano y el panel lo dice.
  - *Panel.* Bloque «Servicios» en la columna izquierda, solo en los proyectos que tienen
    servicios definidos: luz de estado, contenedores, enlace a `localhost:<puerto>` cuando
    responde, «Arrancar», «Parar» y «Registro» (se abre en una ventana y se actualiza solo).
    El estado se vuelve a preguntar cada 6 s, cada 2,5 s si algo está cambiando, y solo con
    la pestaña a la vista.
  - *Proyecto de ejemplo.* Las órdenes son las de la skill de ejecución del propio proyecto. El backend
    compila siempre antes de arrancar (`clean install`), como pide esa skill; tarda alrededor
    de un minuto.
- **2026-11-13 · Fase 4, agente autónomo.**
  - *Dónde se probó.* No en un repo desechable: `claude --bg` se niega a arrancar en una
    carpeta cuyo aviso de confianza no se ha aceptado («Workspace not trusted»), la confianza
    no se hereda de `~/Projects` y ese aviso no se salta. Se probó en este mismo repo (de
    confianza, sin remoto, todo confirmado) con una bóveda desechable, y al acabar se borraron
    las sesiones, los worktrees y las ramas de prueba. Consecuencia para el uso: el agente
    solo se puede lanzar en proyectos que ya se han abierto alguna vez con `claude`.
  - *Lo que hace `claude` (2.1.323), visto de verdad.* `claude --bg …` vuelve en uno o dos
    segundos y dice `backgrounded · <id> · <nombre>`. `-w <nombre>` crea el worktree en
    `<repo>/.claude/worktrees/<nombre>` y la rama `worktree-<nombre>`. `claude agents --json
    --all --cwd <ruta>` lista las sesiones de esa carpeta, también las paradas (desde la 2.1.353
    ya no las de sus agentes: ver «Informe del agente autónomo»); su `state` es
    `working`, `blocked` (acabó el turno con una pregunta), `done` o `stopped` (parada antes
    de acabar; desde el 2026-12-20 se sabe que no siempre), y lleva `pid` mientras hay proceso. Una sesión que acaba sigue viva y sin
    gastar hasta que se la para. `claude stop <id>` la para y con ella lo que estuviera
    ejecutando; `claude attach <id>` la abre, y si estaba parada la despierta. `claude logs`
    devuelve la pantalla con sus códigos de terminal, así que no sirve de registro.
  - *Configuración.* Dos claves nuevas en `~/.config/gestor/config.json`: `tope_agente`
    (minutos; 30 si no se dice) y `modelo_agente` (por ejemplo `"sonnet"`; sin ella, no
    sale ninguno marcado). `modelo_agente` es solo el que sale marcado al lanzar.
  - *Modelo.* Al lanzar se elige entre «Fable», «Opus», «Sonnet» y «Haiku», que son los
    nombres cortos de `claude --model` (cada uno abre el último de su familia: hoy Fable 5.2,
    Opus 5.5, Sonnet 5.5 y Haiku 5.5). Sin `modelo_agente` no sale ninguno marcado y hay que elegir
    (hasta el 2026-12-22 había «El de siempre», que no decía qué modelo era). La lista
    es cerrada y vive en `gestor/agentes.py` (`MODELOS`): del navegador llega solo una de esas
    claves, y cualquier otra cosa da 400. Hace falta porque `claude` no rechaza un modelo que
    no conoce: arranca igual y falla después.
  - *Lanzar.* Solo tareas abiertas con `#auto`; la tarea se lee de `Tareas.md`, no de lo que
    mande el navegador. La orden es la del diseño, con `--model` si hay `modelo_agente`; las
    instrucciones (resumen de arranque más reglas) se escriben en
    `~/.cache/gestor/agente/<Proyecto>-<worktree>.md`. El worktree se llama `auto-<tarea en
    minúsculas y guiones, 40 caracteres>`; si ya existe uno con ese nombre no se lanza otro.
  - *Reglas que recibe el agente.* Trabajar solo en su worktree y su rama; sin `git push`,
    merge ni PR; no preguntar: si falta una decisión o la tarea toca un área de revisión
    manual, deja la pregunta en la bitácora y termina; al acabar, commit en su rama, entrada
    `## AAAA-MM-DD · Agente · <tarea>` en la bitácora y `#auto` cambiado por `#revisar` en la
    línea de la tarea, sin marcar la casilla; nada de secretos en la bóveda. Se le dice
    cuántos minutos tiene. Desde el 2026-12-20 deja además sus afirmaciones con su prueba y la
    entrada apunta al informe (ver «Informe del agente autónomo»).
  - *Tope de tiempo.* Al lanzar se crea un temporizador de systemd de usuario
    (`systemd-run --user --collect --unit=gestor-tope-<id> --on-active=<segundos>`) que
    ejecuta `claude stop <id>`; salta aunque el panel esté cerrado y se limpia solo. Si no se
    puede crear, el agente se para en el acto. «Parar» desde el panel cancela el temporizador.
  - *Registro.* Se lee de la transcripción de la sesión (`~/.claude/projects/*/<sesión>.jsonl`):
    el encargo, lo que el agente va diciendo, cada herramienta con su orden o su fichero y
    los errores. Sin subagentes ni razonamiento interno, con el tope de 60.000 caracteres.
  - *API.* `GET /api/agentes?nombre=`, `GET /api/agente?nombre=&id=` (registro) y
    `POST /api/agente` con `proyecto` y `accion`: `lanzar` (con `linea` y `texto` de la
    tarea y, si se quiere, `modelo`), `parar` o `adjuntar` (con `id`). `GET /api/agentes`
    trae también el tope y los modelos entre los que elegir. Solo se actúa sobre sesiones en
    segundo plano de la carpeta de ese proyecto.
  - *Panel.* Botón «Lanzar agente» en cada tarea `#auto` abierta. No lanza: abre «Trabajará
    solo hasta N min. ¿Con qué modelo?» con un botón por modelo y «Cancelar»; elegir el
    modelo es lo que lanza. Si se deja abierto, se cierra solo. Bloque «Agentes» en la columna
    izquierda cuando el proyecto tiene sesiones en segundo plano: «Trabajando…», «Espera una
    respuesta», «Ha terminado» o «Parado sin acabar», su rama, y «Parar» (si está viva),
    «Adjuntar» (abre `claude attach` en Konsole), «Registro» y, desde el 2026-12-20, «Informe». A la vista quedan las vivas y
    las tres últimas; el resto, tras «Ver anteriores». Las tareas `#revisar` llevan la marca
    «por revisar». Cuando un agente deja de trabajar se vuelve a leer la bóveda.
  - *Lo que el panel no hace.* Ni mezcla la rama ni borra el worktree: la rama se revisa a
    mano y la sesión se borra con `claude rm <id>`, que se niega si la rama tiene commits que
    no están en ningún remoto y dice con qué opción descartarlos. (Desde el 2026-12-21 el panel
    borra el agente, sin descartar commits que no estén ya en otra rama: ver «Conservar informes
    y borrar conversaciones».)
  - *Comprobado el 2026-11-13, con `sonnet`.* Tarea normal lanzada desde el panel: worktree y
    rama creados, un commit en su rama, `main` y la copia principal sin tocar, entrada nueva
    en la bitácora y `#auto` → `#revisar`. Tarea imposible (un `sleep` largo, que Claude Code
    bloquea): no la rodeó, dejó la pregunta en la bitácora y terminó. Tope: con el agente
    pasando pruebas en bucle, el temporizador saltó, la sesión quedó `stopped` y sus procesos
    murieron con ella (para verlo sin esperar, el temporizador de la prueba se acortó a 75 s).
    Elegir «Haiku» en el panel: todas las respuestas de esa sesión salieron de
    `claude-haiku-5-5`; los otros tres nombres se comprobaron abriendo `claude --model` sin
    enviarle nada.
    «Parar» desde el panel sobre una sesión real, y `claude attach` sobre una viva y sobre una
    parada. Sin comprobar: el botón «Adjuntar» en sí (abre esa orden en Konsole igual que
    «Nueva sesión»), que el agente se abstenga de `git push` habiendo remoto (el repo de la
    prueba no lo tiene) y una tarea real de un proyecto.
- **2026-11-13 · Tipografía, a petición del usuario.** Pidió una letra más agradable. El panel
  usaba las del sistema (Noto Serif Display en los títulos y Noto Sans en el texto); ahora todo
  va en Outfit (OFL 1.1), una sola familia variable copiada en
  `gestor/web/vendor/fuentes/outfit.woff2` desde `@fontsource-variable/outfit` 5.3.0 (solo el
  juego latino). Sigue sin haber CDN. El código sigue en la monoespaciada del sistema.
  - *Servidor.* Sirve también los `.woff2` y la política de contenido añade `font-src 'self'`.
  - *Tamaño.* Su `@font-face` lleva `size-adjust: 108%`: la x de Outfit es más baja que la de
    Noto Sans y sin eso el texto se veía más pequeño. `text-wrap: pretty` evita que la última
    línea de un párrafo se quede en una palabra suelta.
  - *Descartadas tras verlas en el panel:* Jost (x muy baja: los rótulos pequeños no se leían),
    Plus Jakarta Sans (las palabras quedaban muy juntas), Manrope (correcta, sin más) y Figtree
    con títulos en Fraunces (la más legible, pero la serif desentona con la escena 3D).
- **2026-11-13 · Medido el arranque de una sesión.** Quedaba pendiente saber qué parte de los
  ~70k tokens iniciales es recortable. Medido con sesiones sin interfaz que solo responden «ok»
  (`claude -p … --model haiku --no-session-persistence --output-format json`, sumando la
  entrada del primer turno); `/context` se queda corto porque no cuenta las herramientas.
  - *En un proyecto grande: 61,1k.* 17,3k son de Claude Code (lo que queda con `--safe-mode`; no se
    recorta), 26,6k son instrucciones del propio repo (`CLAUDE.md` 4,7k y sus tres reglas:
    seguridad 8,3k, vocabulario 7,8k, invariantes 5,4k) y unos 17k son plugins, conectores y
    ganchos del usuario.
  - *En el Gestor: 34,5k.* Los mismos 17,3k de base; sin conectores (`--strict-mcp-config`)
    baja 4,9k; sin skills (`--disable-slash-commands`) baja 6,3k; sin las dos cosas, 9,8k.
  - *Una sesión con interfaz* pesa unos 20k más (54,8k en una carpeta sin instrucciones,
    70k–80k en un proyecto grande): son herramientas propias de Claude Code y tampoco se recortan.
  - *Conclusión.* Un «perfil ligero» puesto por el panel con esas opciones ahorraría como mucho
    10k de 61k y se llevaría por delante `/bitacora`: no compensa. Lo que más pesa y sí se
    puede recortar está fuera del panel: las reglas del proyecto (cargarlas solo en las rutas a
    las que aplican) y los plugins que no se usan al programar (Adobe, brand-voice,
    HyperFrames…), que se pueden desactivar por proyecto. Las dos cosas las decide el usuario.

## Cuota restante y libro de coste (2026-12-19)

Diseño y plan: `docs/superpowers/specs/2026-12-19-cuota-y-libro-de-coste-design.md` y
`docs/superpowers/plans/2026-12-19-cuota-y-libro-de-coste.md`.

- **Libro de coste** (`gestor/libro.py`): `~/.local/share/gestor/libro.jsonl`, solo se añade; de cada
  sesión vale el máximo anotado. Se alimenta al listar sesiones (de Claude Code y, desde la Fase 3 de
  OpenCode, también de OpenCode, con su herramienta en `h`), al arrancar
  (`Panel.volcar_todo`) y, para Codex, al pedir `/api/coste` (solo tokens: sin precio). Lo ya borrado
  antes de existir el libro no se recupera. Claude Code borra sus `.jsonl` a los 30 días
  (`cleanupPeriodDays`): el libro guarda el coste aunque eso pase.
- **El coste de los agentes autónomos cuenta** (decidido el 2026-12-20): sus sesiones están en las
  carpetas `<carpeta del proyecto>--claude-worktrees-*` de `~/.claude/projects` (su worktree es
  `<repo>/.claude/worktrees/<nombre>`) y van al libro del proyecto, también las de un `claude -w` a
  mano. No salen en la lista de sesiones: los agentes tienen la suya. → `sesiones.carpetas_de_worktrees`,
  `ClaudeCode.sesiones_de_agentes`, `Panel._todas_las_sesiones`.
- **Cuota** (`gestor/cuota.py`, `/api/cuota`): ventana de 5 h y semanal. Claude Code: línea de estado propia
  en los ajustes de cada sesión del panel (`gestor/linea_de_estado.py`, `vivo.ajustes`), que guarda
  `rate_limits` en `~/.cache/gestor/cuota/claude-code.json` (solo Pro/Max y tras la primera respuesta;
  ventana con `resets_at` pasado = «sin datos»). Codex: de sus `rollout-*.jsonl`
  (`gestor/herramientas/codex_cuota.py`). OpenCode: lo usado en 5 h (tokens en tramos de media hora y
  dólares), de su base SQLite (`gestor/herramientas/opencode_base.py` · `uso_desde`).
  La franja sale solo en el modo sesión y con la herramienta de la sesión que se ve; en la cabina no sale
  (decidido el 2026-12-20; `herramientaEnUso` en `gestor/web/app.js`). Por eso cada terminal dice su
  `herramienta`. Se pide otra vez al cambiar de sesión y al acabar cada turno (`alAcabarTurno`), además de
  cada minuto. Con OpenCode ya no sale «Claude Code sin datos».
- La línea de estado se midió en sesiones interactivas reales (`docs/herramientas/claude-code.md` · «Cuota
  restante»). Sin comprobar con la herramienta real: el formato de los registros de Codex.

## Informe del agente autónomo (2026-12-20)

Pedido por el usuario: para saber qué había hecho un agente había que preguntárselo a otro. Ahora cada
agente lanzado desde el panel tiene un informe que solo dice lo que consta, y se abre desde el proyecto.

- **Dos partes** (`gestor/informe.py`). *Lo que mide el gestor*, de la transcripción
  (`~/.claude/projects/*/<sesión>.jsonl`), de git y de la bóveda: cómo acabó, minutos y coste (con el fin
  del turno, lo que trabajó; sin él, hasta lo último que apuntó y cuánto estuvo abierta, de
  `cost-state.totalDuration`), órdenes y las que no acabaron con código 0 o quedaron sin resultado (pedidas
  cuando se paró la sesión), skills cargadas, la rama (commits desde `originalHeadCommit` y ficheros), lo que
  quedó sin commit, si la rama está en un remoto, lo que escribió fuera de su worktree y de la bóveda,
  órdenes que parecen ir contra las reglas (`git push`, merge, cambiar de rama, `gh pr`), si la bitácora
  tiene una entrada que apunta al informe y si la tarea pasó a `#revisar`. *Dice el agente*: sus
  afirmaciones, cada una con la marca de lo que encontró el gestor al buscar su prueba: ✓ su orden acabó
  con código 0 o su commit está en su rama, ✗ su orden no acabó con código 0, — sin prueba. Al final, lo
  que el informe no ve. Dice «acabó con código 0», no «salió bien»: una tubería que acaba en `tee` da 0
  aunque lo de antes falle, y Claude Code mezcla los errores con la salida (`stderr` llega vacío).
- **Las afirmaciones.** La regla 5 (la 4 hasta el 2026-12-21) pide al agente, tras el commit, un JSON en
  `~/.local/share/gestor/agentes/<Proyecto>-<AAAA-MM-DD-HHMM>-<worktree>.afirmaciones.json` (hasta el
  2026-12-21, en `<notas>/Informes/`; ver «Conservar informes y borrar conversaciones»)
  (`{"afirmaciones": [{"afirmacion", "orden" | "commit"}], "pendiente": [...]}`; como mucho 40). Una
  `orden` se busca en la sesión tal cual (espacios aparte) y cuenta su última ejecución; si solo se
  ejecutó dentro de otra más larga (entre `;`, `&&`, `|` o líneas; entre comillas no cuenta), sale «sin
  prueba propia» con la orden entera a la vista. Una orden con tubería que acabó con código 0 lleva el
  aviso de que ese código es el de su última parte. Un `commit` tiene que estar en su rama.
- **El informe se guarda** como borrador en `~/.local/share/gestor/agentes/<id>.informe.md` cuando el agente
  deja de trabajar (hasta el 2026-12-21 iba directo a `<notas>/Informes/`), y se rehace solo si cambia su
  estado o el fin de su sesión (cabecera `estado` y `fin`). No se guarda mientras trabaja: entonces se calcula
  al vuelo. Si la transcripción desaparece, se queda el guardado. Los commits posteriores al fin de la sesión
  (más 2 min) no se le atribuyen. A `<notas>/Informes/<AAAA-MM-DD-HHMM>-<worktree>.md` llega al conservarlo.
- **Lo que se apunta al lanzar** (`datos/agentes/<id>.json`, `informe.apuntar`): proyecto, herramienta,
  tarea, hora, tope, modelo y las dos rutas; «Parar» desde el panel lo anota (`anotar_parada`). Un
  agente que el gestor no lanzó no tiene informe (409).
- **Cómo acabó.** El `state` de `claude agents` no basta: un agente de un proyecto real (2026-12-18) acabó su
  turno a los 3,6 min y, cuando el tope lo paró a los 30, salió como `stopped`, que el panel pintaba
  «Parado sin acabar». Ahora una sesión `stopped` cuya transcripción tiene el fin de turno
  (`system`/`turn_duration`) se pinta «Ha terminado» (`sesion_parada`). Parar desde el panel una sesión
  `done` la dejó en `done` (visto el 2026-12-20), así que no siempre pasa.
- **Panel.** Botón «Informe» en cada agente lanzado por el gestor (en la misma ventana que «Registro»;
  dice si es un borrador, si está conservado y dónde) y «Ver el informe» en las tareas `#revisar` que tienen
  uno. `GET /api/informe?nombre=&id=` (el de un agente, también el borrador de uno que ya no está en la lista)
  o `&fichero=` (uno de `Informes/`; el nombre se comprueba), y la respuesta trae `estado` (`trabajando`,
  `borrador`, `conservado` o `guardado`).
- **Claude Code 2.1.353 cambió la carpeta del agente.** La sesión de un agente lanzado con `-w` tiene por
  `cwd` su worktree, y `claude agents --cwd <repo>` ya no la devuelve: el panel no veía ningún agente.
  Ahora se piden todas y se filtran las del repo y las de `<repo>/.claude/worktrees/*`
  (`agentes.es_del_proyecto`).
- **Comprobado el 2026-12-20, con `sonnet` y un repo de juguete** (`herramientas/navegador/informe-agente.mjs`;
  vídeos en `~/Videos/pruebas/Gestor/informe-agente/`). Tarea normal (`doble(n)`): commit en su rama,
  bitácora con la línea del informe, `#revisar`; de sus dos afirmaciones, la del commit ✓ y la de la
  prueba que falla primero «sin prueba propia», porque la ejecutó junto a otras. Tarea que pide una
  decisión (la licencia): no la tomó, dejó la pregunta y su única afirmación salió igual. Ninguno de los
  dos cargó la skill `escribir-y-verificar-codigo`. Por eso la regla 4 (hoy la 5) pide ahora ejecutar sola cada
  orden que se vaya a dar como prueba. Tarea que no cabe en el tope (diez veces 20 s con 2 min): leyó
  `lento.py`, vio que no cabía, lo dijo en `pendiente` sin afirmar nada y acabó con una pregunta; su
  cronómetro falló (`bc` no está) con código 0, que es por lo que el informe ya no dice «salió bien».
  El tope saltó después sobre las dos sesiones que esperaban respuesta: `claude agents` las dio por
  `stopped` y el panel, «Ha terminado» (el caso del agente de 2026-12-18). «Parar» desde el panel a
  mitad de `python3 lento.py`: «No terminó su turno: la pararon desde el panel», la orden «sin
  resultado» y la sesión «abierta 15 s en total». Sin ver con un agente real: el tope cortando a uno
  que aún trabaja (cubierto por las pruebas y por lo comprobado el 2026-11-13).

## Conservar informes y borrar conversaciones (2026-12-21)

Pedido por el usuario antes de la Fase 4 de OpenCode. Plan:
`~/.claude/plans/4d607e53-dd25-4fd9-9dc7-9d11d46a1ce7-drafts/plan-for-review.md` (fuera del repo).

- **Decidido por el usuario.** Las reglas del agente le piden cargar `escribir-y-verificar-codigo` (regla 4:
  antes de escribir código y antes del commit). «Conservar» solo guarda el informe y el registro: no marca
  la tarea ni toca la rama. El informe llega a la bóveda solo cuando se conserva.
- **Dónde va cada cosa.** Las afirmaciones las escribe el agente en
  `~/.local/share/gestor/agentes/<Proyecto>-<sello>-<worktree>.afirmaciones.json` (la carpeta la crea el
  gestor al lanzar; escribir ahí no cuenta como «fuera de sitio» en el informe); el borrador del informe,
  en `agentes/<id>.informe.md`. Al conservar, `<notas>/Informes/<sello>-<worktree>.md` (con `conservado:` en
  la cabecera; ya no se rehace) y a su lado `<sello>-<worktree>.registro.md`, el registro de ese momento en
  Markdown, dentro de una valla de `~` más larga que cualquiera del texto (`informe.conservar`,
  `leer_registro`). La entrada de la bitácora nombra el informe por su sitio definitivo aunque aún no esté.
- **Comprobado antes de escribirlo, con Claude Code 2.1.353.** Un agente `--bg --permission-mode auto`
  escribió con `Write` en `~/.local/share/gestor/agentes/` sin pedir permiso. Una conversación es su
  `<id>.jsonl`, la carpeta `<id>/` a su lado (subagentes, resultados largos, título), `file-history/<id>` y
  `session-env/<id>`; quitado eso, `claude --resume <id>` dice «No conversation found». `history.jsonl` (lo
  tecleado) es de Claude Code y no se toca. `claude rm` sin remoto se niega siempre que la rama del agente
  tenga commits, aunque estén mezclados en `main` («unpushed commits … exist on no remote») y dice con qué
  `--discard-unpushed <commit>@<worktree>` descartarlos; con él borra el worktree y la rama (los commits
  mezclados siguen en `main`) y deja la conversación.
- **Conservar** (`POST /api/agente` con `accion: conservar`; `Panel._conservar`): solo los que lanza el
  gestor y ya no trabajan. Botón «Conservar» en el agente; después, «Conservado». La tarea `#revisar` abre
  el conservado si es del último lanzamiento y, si no, el borrador (`borrador`: el agente).
- **Informes guardados.** El detalle del proyecto trae `informes` (`informe.lista`: los de `Informes/`, sin
  los registros); en la columna izquierda, debajo de «Agentes», «Informes guardados · N», que sale aunque no
  quede ningún agente y abre la lista en la ventana del registro; cada informe, con «Registro» si lo tiene
  (`GET /api/informe?nombre=&fichero=&registro=1`) y vuelta a la lista. Los guardados antes de esto (el de
  otro proyecto) salen como «Guardado sin conservar», sin registro.
- **Borrar una conversación** (`POST /api/borrar` con `proyecto` y `sesion`; `Panel.borrar_sesion`,
  `sesiones.borrar`): solo de la lista del proyecto, no la que el panel tiene abierta y solo de una
  herramienta con la capacidad `borrar` (Claude Code y, desde el 2026-12-21, OpenCode, con `opencode session
  delete`: ver `docs/herramientas/opencode.md` · «Fase 4»).
  Su coste ya está en el libro. Papelera en cada fila de «Sesiones» que confirma en la misma fila y se
  cancela sola a los 30 s.
- **Borrar un agente** (`accion: borrar`; `Panel._borrar_agente`, `Agentes.borrar`): no uno que trabaja; si
  sigue vivo, se para antes. `claude rm`; si pide descartar, solo se descarta si la rama está entera en otra
  (`git for-each-ref --contains`) y el worktree no tiene cambios sin commit (lo ignorado por git se pierde).
  Después se borran su conversación (en la carpeta de su worktree, que se quita si queda vacía), su
  borrador y sus afirmaciones; lo conservado y el apunte del lanzamiento se quedan. La papelera del agente,
  en la esquina de su tarjeta, confirma en ella y avisa si su informe no está conservado; los demás botones
  van de dos en dos y del mismo ancho, primero la sesión (Adjuntar, Registro, Parar) y después el informe.
- **Cuando Claude Code no la quita sin su servicio de fondo** (2026-12-21). Una sesión del usuario en
  otro proyecto (de 2.1.304, pasada a segundo plano desde una conversación interactiva, `blocked` y sin proceso
  desde octubre) no se borraba: `claude rm` y `claude stop` contestaban «the background service may be
  restarting» sin arrancar ese servicio, que solo arranca con `claude --bg` o `attach`. Con el servicio en
  marcha, `claude stop` sí la paró. Ahora, ante esa respuesta, el gestor lo arranca como lo arranca
  `claude --bg` (`claude daemon run --origin transient`, opción que no sale en `--help`, en la unidad
  `gestor-servicio-de-claude` de `systemd-run` para que no dependa del gestor), espera hasta 10 s a que
  `claude daemon status` diga `pid:`, la para y vuelve a quitarla (`Agentes._arrancar_servicio`). Visto
  con los de verdad: arranca en 0,4 s y se va solo a los 50 s sin trabajo. No se reprodujo con una sesión
  nueva: una `blocked` sin proceso, con el servicio muerto, se quitó sin él.
- **Arreglado de paso.** Con tres agentes o menos, el bloque «Agentes» pintaba la palabra «false» debajo de
  la lista (`replaceChildren` no se salta un `false` como `h`). Un agente que acabó con el panel cerrado
  no daba «Ver el informe» en su tarea hasta recargar: su borrador se escribe en la primera consulta de
  agentes, después de leer el proyecto, y ahora esa primera consulta vuelve a leerlo (`ponerAgentes`).
- **Comprobado en el navegador** con el `claude` de mentira y un agente de mentira ya acabado
  (`herramientas/navegador/falso-5-conservar.mjs`, `AGENTE_DE_MENTIRA=1`; vídeo en
  `~/Videos/pruebas/Gestor/conservar-y-borrar/`): borrador sin conservar, conservar (informe y registro en
  `Informes/`), la lista con su informe y su registro, cancelar y borrar una conversación (su fichero ya no
  está), y borrar el agente conservado (su conversación ya no está y lo conservado sigue). Pasada de control
  con «Informes guardados» estropeado: falla donde debe. Sin probar con un agente de verdad: «Conservar» y
  «Borrar» desde el panel (lo de `claude rm` sí se vio a mano, arriba).

## El agente autónomo con OpenCode (2026-12-21)

Fase 4 del plan de varias herramientas. Lo comprobado con el `opencode` 1.19.6 de verdad y cómo se usa está en
`docs/herramientas/opencode.md` · «Fase 4»; aquí, lo que cambia en el panel.

- **Cada agente lleva su herramienta** (`herramienta` en `/api/agentes`): el panel pregunta a todas las que
  tienen la capacidad `agente` (`Panel._con_agentes`), mezcla sus agentes por fecha y manda cada acción
  (parar, adjuntar, registro, informe, borrar) a la del agente (`Panel._de_agentes`). El apunte de cada
  lanzamiento ya guardaba la herramienta.
- **Con qué se lanza:** `modelos` trae las opciones de todas, cada una con su `herramienta`; la marcada por
  defecto sigue siendo la de Claude Code. La de OpenCode es una sola, su modelo detectado (no se elige otro:
  un modelo que no vale hace que OpenCode use otro sin avisar). `POST /api/agente` con `herramienta`.
- **«Adjuntar»** (`adjuntable`): uno de OpenCode no se adjunta mientras trabaja (dos procesos sobre la misma
  sesión no se probaron); al acabar abre `opencode -m <modelo> -s <sesión> <worktree>`.
- **El libro de coste** anota también las sesiones de los agentes de OpenCode (las de las carpetas de
  `.claude/worktrees/`), sin listarlas.
- **Dónde va lo suyo:** cada agente de OpenCode tiene su carpeta en `<datos>/opencode-agentes/<id>/` (lo que se
  sabe de él, sus instrucciones, cómo acabó, sus sucesos y sus errores); se borra con el agente.

- **Probado con el `opencode` 1.19.6 de verdad** (`herramientas/navegador/opencode-agente.mjs`, 2026-12-21, con
  `opencode/big-pickle`): tres agentes lanzados desde el panel; el de `doble(n)` hizo su commit, cargó la skill,
  escribió su bitácora y acabó solo; el tope de 3 min cortó a otro y «Parar» al tercero, y cada informe lo dice
  así; «Conservar», «Registro» y «Adjuntar» (la orden con `-s`); «Borrar» quitó el parado sin commits y se negó con
  el que tenía commits solo en su rama. **Sin ver:** un modelo de pago (el coste da 0 $), la sesión adjuntada en
  una terminal de verdad (el guion mira la orden).
- **Escribir fuera con una redirección** (2026-12-22): las reglas de OpenCode no lo paran; lo para la unidad de
  systemd, con todo el disco de solo lectura menos lo suyo (`docs/herramientas/opencode.md` · «Fase 4»).

### Demostración (2026-12-22)

`gestor --demo` monta en una carpeta temporal la bóveda de `gestor/ejemplo/` y sesiones, costes y
cuota inventados (`gestor/demo.py`).

- Las notas de ejemplo van dentro del paquete para que la demostración funcione también instalada.
- Parte del `config.json` de ejemplo, cargado como uno de verdad, y cambia todas las rutas por otras
  de la carpeta temporal: si el ejemplo deja de ser válido, la demostración y sus pruebas fallan.
- En lugar de Claude Code abre `gestor/ejemplo/claude.py`: no gasta tokens, no toca `~/.claude` y
  funciona sin tenerlo instalado. Tampoco detecta otras herramientas. Al escribirle algo simula un
  turno (ganchos y transcripción, como Claude Code) para que «En vivo» se mueva; no toca los ficheros.
- Al salir (Ctrl+C, SIGTERM o cerrar la terminal) para sus servicios y borra la carpeta. En el uso
  normal los servicios siguen en marcha al cerrar el panel, como antes.

### Instalación con pipx (2026-12-22)

- `pyproject.toml` con setuptools y sin dependencias. La web, la demostración y el plugin de OpenCode
  van como datos del paquete; `tests/test_paquete.py` falla si algún fichero de `gestor/` se queda fuera.
- Python 3.11 como mínimo: en 3.10 faltan `termios.tcsetwinsize`, que usa la terminal del panel, y
  `contextlib.chdir`. Las pruebas pasan en 3.11, 3.12, 3.13 y 3.14.

### CI (2026-12-22)

`.github/workflows/ci.yml` pasa las pruebas con Python 3.11 a 3.14 (y con node, para que no se salten
las del plugin de OpenCode) e instala el paquete con pipx en la primera y la última. Después,
`herramientas/ci/comprobar_instalado.py` arranca la demostración instalada y compara con el repo cada
fichero de la web que sirve. Las acciones van fijadas por su commit y el flujo solo tiene permiso de
lectura. Sus órdenes están ensayadas en contenedores y el fichero, revisado con `actionlint`; en GitHub
no se ha ejecutado, porque el repo aún no tiene remoto.

### Animaciones del README (2026-12-22)

`docs/imagenes/*.webp`, grabadas con `gestor --demo` (`herramientas/navegador/grabar-readme.mjs`; la
receta, en su `LEEME.md`). Son imágenes animadas porque GitHub no reproduce en el README un vídeo
guardado en el repo; en WebP pesan un tercio que en GIF.
