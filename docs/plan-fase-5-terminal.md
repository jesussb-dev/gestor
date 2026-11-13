# Fase 5 · Terminal en el navegador — plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task (sin subagentes). Steps use checkbox (`- [ ]`) syntax for tracking.

**Objetivo:** que «Nueva sesión», «Reanudar» y «Crear ficha» abran el Claude Code real dentro del panel, en un modo sesión con pestañas, sin perder la sesión al recargar la página.

**Arquitectura:** el servidor abre cada `claude` en una pseudoterminal y reparte su salida por un único flujo HTTP (líneas JSON); las teclas vuelven por `POST`. La página pinta con xterm.js copiada en `vendor/`. Nada de «En vivo» ni de 3D todavía (fases 6 y 7).

**Tecnología:** Python 3.14, solo biblioteca estándar (`pty`, `termios`, `subprocess`, `queue`, `threading`); xterm.js 6.0.0 + addon-fit 0.11.0 + addon-webgl 0.19.0; Tailwind 4.

**Diseño:** `docs/diseno-sesion-en-navegador.md` (aprobado el 2026-11-13). Quien ejecute lee los dos.

## Contexto

Hoy las sesiones se abren en Konsole (`gestor/lanzador.py` · `lanzar`), fuera de la cabina. El usuario aprobó traerlas al navegador en tres fases; esta es la primera: la terminal. Queda preparada para la fase 6 (la sesión nueva ya nace con `--session-id`, así el panel sabe cuál es) y termina con una parada para que el usuario la pruebe.

Comprobado antes de planificar, en esta máquina:

- Un hijo lanzado con `subprocess.Popen` y un trampolín de Python (`setsid` + `TIOCSCTTY` + `execvp`) obtiene terminal de control, recibe `SIGWINCH` al cambiar el tamaño con `termios.tcsetwinsize`, y muere con `SIGHUP` si se cierra el extremo maestro (también si `gestor` muere de golpe). La lectura del maestro da `OSError` 5 cuando el hijo acaba.
- xterm.js 6.0.0 incumple `style-src 'self'` (inserta hojas de estilo). Con WebGL se ve bien; sin él pierde colores. Los tres `.mjs` son autónomos y exportan `Terminal`, `FitAddon` y `WebglAddon`.
- `claude --session-id <uuid>` existe (2.1.323). Tailwind ya oculta `[hidden]` con `!important`.

## Restricciones globales

- Servidor: solo biblioteca estándar. Web sin compilación ni CDN; lo de fuera, copiado en `gestor/web/vendor/` con su licencia en `.txt` (que no se sirve).
- Tras tocar clases en `.js`/`.html` o `estilos/entrada.css`: `npm run css` (se guarda `gestor/web/estilo.css`). Tras añadir ficheros a `gestor/web/`: reiniciar `gestor`.
- Toda ruta nueva de la API exige `X-Gestor-Token`, `Host` y `Origin` como las demás. El navegador no elige la orden: la compone el servidor.
- No se tocan los ajustes de Claude Code del usuario ni el repo de ningún proyecto.
- Código, nombres, pruebas y commits en español, con el estilo del repo. Pruebas: `python3 -m unittest discover -s tests -t .` (hoy, 222 en verde).
- Rama `fase-5-terminal` en el propio repo, sin worktree: la orden `gestor` enlaza a este árbol y el usuario prueba desde ahí. Un commit por tarea.
- Para buscar o parar procesos de prueba: pid guardado o patrón con corchete (`'[c]laude'`); nunca `pkill -f`/`pgrep -f` a secas.

## Qué vigilar al revisar

Entradas que el diseño no nombra y que más pueden morder; cada una lleva su prueba en la tarea indicada.

1. **Pegado largo** (200 kB): llega entero y en orden → tarea 3, `test_un_pegado_largo_llega_entero`; la página lo trocea (tarea 8).
2. **La sesión acaba sola con teclas en vuelo** (`/exit`): escribir en una terminada da 409, no 500 → tareas 3 y 6.
3. **Navegador que se va sin cerrar el flujo** (portátil suspendido): el servidor retira al que no escucha → tarea 6, `test_un_flujo_abandonado_se_retira`.
4. **Dos páginas o una recarga**: quien llega tarde recibe lo ya pintado y los dos ven lo mismo → tarea 2.
5. **Tamaños absurdos** (0, negativos, enormes, `true`): 400 y no se toca la terminal → tarea 6.

## Ficheros

| Fichero | Qué hace |
|---|---|
| `gestor/terminales.py` (nuevo) | Abre órdenes en pseudoterminales, guarda su salida reciente y la reparte a quien escucha |
| `gestor/lanzador.py` | `orden_de_sesion` admite el identificador de la sesión nueva |
| `gestor/servidor.py` | `Panel` abre dentro o fuera; rutas del flujo y de la terminal; política de estilos; cierre al parar |
| `gestor/web/vendor/xterm/` (nuevo) | `xterm.js`, `addon-fit.js`, `addon-webgl.js`, `xterm.css`, `LICENSE-xterm.txt` |
| `gestor/web/terminal.js` (nuevo) | Envoltorio de xterm.js: tema de la cabina, ajuste, WebGL, copiar |
| `gestor/web/sesion.js` (nuevo) | Modo sesión: lee el flujo, cola de teclas, pestañas y vista |
| `gestor/web/app.js`, `index.html`, `estilos/entrada.css` | Cambio de modo, botones, cabecera, estilos |
| `tests/test_terminales.py` (nuevo), `tests/test_lanzador.py`, `tests/test_servidor.py` | Pruebas |

---

### Tarea 1 · Rama y documentos

- [x] `git switch -c fase-5-terminal`
- [x] Copiar este plan a `docs/plan-fase-5-terminal.md`. En `docs/diseno-sesion-en-navegador.md`, cambiar el estado a «aprobado el 2026-11-13».
- [x] Commit de `.gitignore`, el diseño y el plan: «Diseño y plan de la sesión en el navegador».

### Tarea 2 · `terminales`: abrir y repartir la salida

**Ficheros:** crear `gestor/terminales.py` y `tests/test_terminales.py`.

**Produce** (lo usan las tareas 3, 5 y 6):

```python
MEMORIA = 512 * 1024        # bytes de salida reciente que se guardan por terminal
ESPERA_AL_CERRAR = 3.0      # segundos entre SIGHUP y SIGKILL

class NoExiste(Exception): ...
class Terminada(Exception): ...

class Terminales:
    def abrir(self, proyecto: str, titulo: str, directorio, orden: list[str],
              sesion: str | None = None, filas: int = 30, columnas: int = 120) -> dict
    def lista(self) -> list[dict]
    def suscribir(self) -> queue.Queue      # cola de sucesos; empieza con lo que ya hay
    def desuscribir(self, cola) -> None
    def cerrar_todas(self) -> None           # síncrona: al volver no queda ninguna orden viva
    escuchan: int                            # propiedad: cuántas colas hay suscritas
```

`cerrar_todas`: `os.killpg(pid, SIGHUP)` a cada una (si el grupo aún no existe, señal al proceso), espera hasta `ESPERA_AL_CERRAR` segundos y manda `SIGKILL` a las que sigan; vacía el registro. La usan las pruebas para limpiar y `main` al parar.

Descripción de una terminal (lo que devuelven `abrir` y `lista`, y lo que viaja al navegador):
`{"id": str, "proyecto": str, "sesion": str | None, "titulo": str, "viva": bool, "codigo": int | None}`. `id` = `secrets.token_urlsafe(12)`.

Sucesos (diccionarios; cada uno será una línea del flujo):

```
{"t": "alta", "terminal": {…descripción…}}
{"t": "salida", "id": "…", "d": "<bytes en base64>"}
{"t": "fin", "id": "…", "codigo": 3}
{"t": "baja", "id": "…"}            # tarea 3
{"t": "al_dia"}                     # cierra la foto inicial de suscribir()
```

`suscribir()` pone en la cola, por cada terminal, su `alta` y (si hay) una `salida` con toda su memoria, luego `al_dia`, y solo entonces la añade a las suscritas. Todo bajo el mismo cerrojo con el que el hilo lector guarda y reparte, para que no se pierda ni se repita nada.

El hijo se lanza así (algoritmo fijado; comprobado):

```python
TRAMPOLIN = """\
import fcntl, os, sys, termios
os.setsid()
fcntl.ioctl(0, termios.TIOCSCTTY, 0)
try:
    os.execvp(sys.argv[1], sys.argv[1:])
except OSError as error:
    sys.exit(f"gestor: no se pudo ejecutar {sys.argv[1]}: {error}")
"""
# maestro, esclavo = pty.openpty(); termios.tcsetwinsize(esclavo, (filas, columnas))
# subprocess.Popen([sys.executable, "-c", TRAMPOLIN, *orden], cwd=directorio,
#                  stdin=esclavo, stdout=esclavo, stderr=esclavo, close_fds=True,
#                  env={**os.environ, "TERM": "xterm-256color", "COLORTERM": "truecolor"})
# os.close(esclavo)
```

Sin `preexec_fn` ni `pty.fork()` (el servidor tiene hilos). Un hilo demonio por terminal lee `os.read(maestro, 65536)`; con `OSError` o lectura vacía: `codigo = proceso.wait()`, `viva = False`, suceso `fin`, cerrar el maestro.

- [x] **Pruebas** en `tests/test_terminales.py`. Base común:

```python
PY = sys.executable
ID = "11111111-1111-4111-8111-111111111111"

class Base(unittest.TestCase):
    def setUp(self):
        self.t = terminales.Terminales()
        self.addCleanup(self.t.cerrar_todas)
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.carpeta = Path(tmp.name)

    def muere(self, pid, plazo=5):
        """Espera a que desaparezca /proc/<pid>; falla si sigue ahí al acabar el plazo."""

    def abrir(self, orden, **mas):
        return self.t.abrir("Demo", "prueba", self.carpeta, orden, **mas)

    def hasta(self, cola, condicion, plazo=5):
        """Lee sucesos hasta que condicion(sucesos, salida) sea cierta. Devuelve (sucesos, salida)."""
        sucesos, salida, fin = [], b"", time.monotonic() + plazo
        while time.monotonic() < fin:
            try: suceso = cola.get(timeout=0.1)
            except queue.Empty: continue
            sucesos.append(suceso)
            if suceso["t"] == "salida": salida += base64.b64decode(suceso["d"])
            if condicion(sucesos, salida): return sucesos, salida
        self.fail(f"No llegó a tiempo: {salida!r} {[s['t'] for s in sucesos]}")
```

| Prueba | Orden | Debe cumplirse |
|---|---|---|
| `test_abrir_devuelve_la_descripcion` | `["cat"]`, `sesion=ID` | claves exactas de la descripción; `viva is True`, `codigo is None`, `sesion == ID`; `self.t.lista() == [d]` |
| `test_la_salida_llega_a_quien_escucha` | `sh -c 'echo hola; read x'` | `b"hola" in salida` |
| `test_corre_en_la_carpeta_pedida_con_terminal_de_colores` | `sh -c 'pwd; echo $TERM $COLORTERM; read x'` | la ruta resuelta de `self.carpeta` y `xterm-256color truecolor` en la salida |
| `test_tiene_terminal_de_control_y_el_tamano_pedido` | `[PY, "-c", "import os; os.close(os.open('/dev/tty', os.O_RDWR)); print(os.get_terminal_size()); input()"]`, `filas=30, columnas=120` | `b"columns=120, lines=30"` |
| `test_quien_llega_tarde_recibe_lo_ya_pintado` | `sh -c 'echo antes; read x'` | una segunda `suscribir()` trae, en este orden, `alta`, `salida` con `antes`, `al_dia` |
| `test_sin_terminales_solo_llega_al_dia` | — | primer suceso `{"t": "al_dia"}` |
| `test_dos_que_escuchan_reciben_lo_mismo` | `sh -c 'sleep 0.3; echo tarde'`, con dos `suscribir()` antes de que escriba | las dos colas ven `tarde` |
| `test_cerrar_todas_no_deja_ninguna_orden_viva` | dos × `sh -c 'echo $$; exec cat'` | tras `cerrar_todas()`, `muere` de las dos y `lista() == []` |
| `test_al_terminar_avisa_con_su_codigo` | `sh -c 'exit 3'` | suceso `{"t": "fin", "id": id, "codigo": 3}`; en `lista()`, `viva is False` y `codigo == 3` |
| `test_una_orden_que_no_existe_lo_dice_y_termina` | `["no-existe-esta-orden"]` | `b"no se pudo ejecutar no-existe-esta-orden"`; `fin` con `codigo == 1` |
| `test_la_salida_no_parte_los_caracteres` | `[PY, "-c", "print('ñ' * 5000)"]` | tras `fin`, `"ñ" * 5000 in salida.decode()` |
| `test_quien_deja_de_escuchar_no_estorba` | `sh -c 'sleep 0.2; echo x'` | tras `desuscribir`, `self.t.escuchan == 0` y la orden termina sin error |

- [x] Ejecutar `python3 -m unittest tests.test_terminales -v`: fallan por `ModuleNotFoundError`.
- [x] Implementar lo de «Produce». Ejecutar: pasan.
- [x] Commit: «Terminales: órdenes en pseudoterminal y reparto de su salida».

### Tarea 3 · `terminales`: teclas, tamaño, cierre y memoria

**Ficheros:** `gestor/terminales.py`, `tests/test_terminales.py`.

**Produce:**

```python
    def escribir(self, id: str, datos: bytes) -> None        # NoExiste; Terminada si ya acabó
    def redimensionar(self, id: str, filas: int, columnas: int) -> None   # termios.tcsetwinsize(maestro, …)
    def cerrar(self, id: str) -> None                         # la quita, avisa «baja» y mata lo que quede
    def de_sesion(self, sesion: str) -> dict | None           # la terminal viva de esa sesión de Claude Code
```

- `escribir` repite `os.write` hasta enviarlo todo, bajo un cerrojo por terminal.
- `cerrar`: si vive, la misma señal que `cerrar_todas`; la quita del registro y emite `baja` sin esperar; un hilo demonio manda `SIGKILL` si a los `ESPERA_AL_CERRAR` segundos sigue viva.
- Memoria: al pasar de `MEMORIA` se descarta lo más antiguo y se conserva desde el primer salto de línea posterior al corte.

- [x] **Pruebas** (añadir a `tests/test_terminales.py`):

| Prueba | Orden | Debe cumplirse |
|---|---|---|
| `test_lo_que_se_escribe_llega_a_la_orden` | `["cat"]` | tras `escribir(id, b"hola\n")`, `b"hola" in salida` |
| `test_un_pegado_largo_llega_entero` | `[PY, "-c", "import sys, tty\ntty.setraw(0)\nprint('listo', flush=True)\nn = 0\nwhile n < 200000: n += len(sys.stdin.buffer.read1(65536))\nprint('total', n, flush=True)"]` | tras `listo`, `escribir(id, b"x" * 200000)` → `b"total 200000"` |
| `test_cambiar_el_tamano_avisa_a_la_orden` | `[PY, "-c", "import os, signal, time\nsignal.signal(signal.SIGWINCH, lambda *a: print(os.get_terminal_size(), flush=True))\nprint('listo', flush=True)\nwhile True: time.sleep(0.05)"]` | tras `listo`, `redimensionar(id, 40, 100)` → `b"columns=100, lines=40"` |
| `test_lo_que_no_existe_se_dice` | — | `assertRaises(terminales.NoExiste)` en `escribir("nada", b"x")`, `redimensionar("nada", 30, 100)` y `cerrar("nada")` |
| `test_no_se_escribe_en_una_terminada` | `sh -c 'exit 0'` | tras `fin`, `assertRaises(terminales.Terminada)` |
| `test_cerrar_mata_la_orden_y_la_da_de_baja` | `sh -c 'echo $$; exec cat'` | suceso `{"t": "baja", "id": id}`; `lista() == []`; `muere(pid)` |
| `test_una_orden_que_ignora_la_senal_muere_igual` | `sh -c 'trap "" HUP; echo $$; while :; do sleep 0.1; done'`, con `mock.patch.object(terminales, "ESPERA_AL_CERRAR", 0.2)` | `muere(pid)` |
| `test_cerrar_una_terminada_solo_la_quita` | `sh -c 'exit 0'` | tras `fin`, `cerrar(id)` no falla y `lista() == []` |
| `test_la_memoria_guarda_lo_reciente_y_empieza_en_linea` | `[PY, "-c", "for i in range(300): print(f'linea {i:03}')\ninput()"]`, con `MEMORIA` a 2000 | quien llega tarde recibe ≤ 2000 bytes, que empiezan por `b"linea "`, contienen `linea 299` y no `linea 000` |
| `test_de_sesion_da_la_terminal_viva` | `["cat"]`, `sesion=ID` | `de_sesion(ID)["id"] == id`; otra sesión → `None`; tras `cerrar`, `None` |

- [x] Ejecutar: fallan por `AttributeError`. Implementar. Ejecutar: pasan.
- [x] Commit: «Terminales: teclas, tamaño, cierre y memoria de la salida».

### Tarea 4 · La sesión nueva nace con identificador

**Ficheros:** `gestor/lanzador.py`, `tests/test_lanzador.py`.

**Produce:** `orden_de_sesion(proyecto, configuracion, resumen, hoy, reanudar=None, claude="claude", nueva=None)`. Con `nueva`, `--session-id <nueva>` va justo antes de `-n`; `ValueError` si `nueva` no pasa `sesiones.es_id` o si llega junto con `reanudar`. Sin `nueva`, la orden es la de hoy.

- [x] **Pruebas** en `OrdenDeSesion`:

```python
def test_una_sesion_nueva_puede_nacer_con_su_identificador(self):
    orden = lanzador.orden_de_sesion(self.proyecto, self.configuracion, Path("/c/Demo.md"), hoy="2026-11-12", nueva=ID)
    self.assertEqual(orden[-4:], ["--session-id", ID, "-n", "Demo · 2026-11-12"])

def test_el_identificador_nuevo_tiene_que_serlo(self):
    for mal in ("--bare", "", "123"):
        with self.assertRaises(ValueError):
            lanzador.orden_de_sesion(self.proyecto, self.configuracion, Path("/c/Demo.md"), hoy="2026-11-12", nueva=mal)

def test_no_se_reanuda_y_se_estrena_a_la_vez(self):
    with self.assertRaises(ValueError):
        lanzador.orden_de_sesion(self.proyecto, self.configuracion, Path("/c/Demo.md"), hoy="2026-11-12", reanudar=ID, nueva=ID)
```

- [x] Fallan → implementar → pasan → commit: «La sesión nueva puede nacer con su identificador».

### Tarea 5 · `Panel`: abrir dentro o fuera

**Ficheros:** `gestor/servidor.py` (clase `Panel`), `tests/test_servidor.py`.

**Consume:** `terminales.Terminales` (tareas 2 y 3), `orden_de_sesion(nueva=)` (tarea 4).

**Produce:**

```python
Panel.__init__(…, encargado=None, abiertas=None)      # self.abiertas = abiertas or terminales.Terminales()
Panel.abrir_sesion(nombre, reanudar=None, fuera=False) -> dict
Panel.crear_ficha(nombre, fuera=False) -> dict
Panel.teclear(identificador, texto) -> dict            # {"hecho": True}
Panel.redimensionar(identificador, filas, columnas) -> dict
Panel.cerrar_terminal(identificador) -> dict
```

- Con `fuera=True`: lo de hoy (Konsole, `{"abierta": True}`). Sin él: `{"terminal": <descripción>}`.
- Sesión nueva dentro: `nueva = str(uuid.uuid4())`, título `f"{proyecto.nombre} · {hoy}"`. Reanudar dentro: si `abiertas.de_sesion(reanudar)` da una, se devuelve esa y no se abre otra; título, el de la sesión o «Sin título». Ficha: `sesion=None`, título `f"Ficha · {nombre}"`.
- Se reutiliza lo que hay: `_con_ficha`, `_sesiones`, `lanzador.guardar_resumen`, `lanzador.orden_de_sesion`, `lanzador.orden_de_ficha` y `_abrir` (que queda como el camino de Konsole).
- Mismas comprobaciones de hoy (ficha, sesión del proyecto, carpeta existente → 409). `OSError` al abrir → `Fallo(500, "No se pudo abrir la terminal: …")`.
- `teclear` codifica con `texto.encode("utf-8", "replace")`. `NoExiste` → `Fallo(404, "Esa terminal ya no está abierta.")`; `Terminada` → `Fallo(409, "Esa sesión ya terminó.")`.
- «Adjuntar» a un agente no cambia: sigue en Konsole.
- Actualizar el comentario de la clase: el panel ya guarda una cosa, las terminales abiertas.

- [x] **Pruebas.** En `tests/test_servidor.py`, un doble que apunta lo pedido y ejecuta `cat` en su lugar, y el `Panel` de `ConServidor` con `abiertas=self.abiertas`:

```python
class Espia(terminales.Terminales):
    def __init__(self):
        super().__init__()
        self.pedidas = []

    def abrir(self, proyecto, titulo, directorio, orden, sesion=None, **mas):
        self.pedidas.append({"proyecto": proyecto, "titulo": titulo, "directorio": directorio, "orden": orden, "sesion": sesion})
        return super().abrir(proyecto, titulo, directorio, ["cat"], sesion=sesion, **mas)
# en setUp: self.abiertas = Espia(); self.addCleanup(self.abiertas.cerrar_todas)
```

Las pruebas de `Sesiones` que hoy miran `self.lanzamientos` pasan a enviar `"fuera": True` (prueban Konsole). Clase nueva `SesionesDentro(ConServidor)`:

| Prueba | Petición | Debe cumplirse |
|---|---|---|
| `test_la_sesion_nueva_se_abre_dentro_con_su_identificador` | `POST /api/sesion {"proyecto": "Demo"}` | 200; `sesiones.es_id(datos["terminal"]["sesion"])`; en la orden pedida, `--session-id` va seguido de ese mismo id y acaba en `["-n", "Demo · 2026-11-12"]`; lleva `--append-system-prompt-file`; `directorio == self.repo`; `titulo == "Demo · 2026-11-12"`; `self.lanzamientos == []` |
| `test_reanudar_dentro_lleva_el_identificador` | `{"proyecto": "Demo", "reanudar": ID}` | orden acaba en `["--resume", ID]`; `datos["terminal"]["sesion"] == ID`; título `"Una sesión"` |
| `test_reanudar_una_sesion_ya_abierta_lleva_a_la_misma_terminal` | la anterior, dos veces | mismo `terminal.id`; `len(self.abiertas.pedidas) == 1` |
| `test_con_fuera_se_abre_en_konsole` | `{"proyecto": "Demo", "fuera": true}` | `datos == {"abierta": True}`; un lanzamiento; `self.abiertas.pedidas == []` |
| `test_la_ficha_se_redacta_dentro` | `POST /api/ficha {"proyecto": "SinFicha"}` | `terminal.sesion is None`; `terminal.titulo == "Ficha · SinFicha"`; `"Ficha · SinFicha"` en la orden |
| `test_lo_que_mande_el_navegador_de_mas_no_llega_a_la_orden` | `{"proyecto": "Demo", "orden": ["rm"], "modelo": "--bare", "nueva": "x"}` | ni `rm` ni `--bare` ni `x` en la orden pedida |
| `test_sin_ficha_o_con_sesion_ajena_no_se_abre_nada` | `SinFicha` → 409; `reanudar: OTRO_ID` → 404 | `self.abiertas.pedidas == []` |

(Estas pruebas ya pasan por HTTP: la ruta `/api/sesion` solo necesita pasar `fuera`; el resto de rutas llega en la tarea 6.)

- [x] Fallan → implementar (`Panel` y, en `_api`, `fuera = datos.get("fuera") is True` para `/api/sesion` y `/api/ficha`) → pasa todo `tests.test_servidor` → commit: «El panel abre las sesiones dentro; Konsole queda como alternativa».

### Tarea 6 · HTTP: flujo, terminal, política y parada

**Ficheros:** `gestor/servidor.py` (`Manejador`, `POLITICA`, `main`), `tests/test_servidor.py`.

**Produce:**

- `GET /api/terminales/flujo` → 200, `Content-Type: application/x-ndjson; charset=utf-8`, sin `Content-Length`, `Connection: close`, con las cabeceras de seguridad de siempre. Una línea JSON por suceso de `abiertas.suscribir()`; si pasan `LATIDO = 15` segundos sin nada, `{"t": "latido"}`. Al fallar una escritura (o al acabar), `desuscribir`. Se atiende en `_atender`, tras comprobar la llave, sin pasar por `_json`.
- `POST /api/terminal` (se resuelve antes de exigir `proyecto`): `{"id", "accion": "teclas", "datos": str}` · `{"id", "accion": "tamano", "filas": int, "columnas": int}` · `{"id", "accion": "cerrar"}` → `{"hecho": true}`. `filas` entre 2 y 500 y `columnas` entre 2 y 1000, o 400. Otra acción → 400 «La acción debe ser «teclas», «tamano» o «cerrar».»
- `POLITICA`: `style-src 'self' 'unsafe-inline'`; lo demás, igual.
- `main`: en el `finally`, `panel.abiertas.cerrar_todas()` antes de `servidor.server_close()`.
- Cabecera de `servidor.py`: la regla gana su excepción («las teclas hacia una terminal que el propio panel abrió»).

- [x] **Pruebas.** Ayudas en `ConServidor`:

```python
def flujo(self, token=TOKEN):
    conexion = http.client.HTTPConnection("127.0.0.1", self.puerto, timeout=5)
    self.addCleanup(conexion.close)
    conexion.putrequest("GET", "/api/terminales/flujo", skip_host=True)
    conexion.putheader("Host", f"127.0.0.1:{self.puerto}")
    if token is not None:
        conexion.putheader("X-Gestor-Token", token)
    conexion.endheaders()
    self.conexion_del_flujo = conexion
    return conexion.getresponse()

def hasta(self, respuesta, condicion):
    """Líneas del flujo hasta la primera que cumpla la condición, incluida."""
    sucesos = []
    while True:
        linea = respuesta.readline()
        self.assertTrue(linea, f"El flujo se cerró antes de tiempo: {sucesos}")
        sucesos.append(json.loads(linea))
        if condicion(sucesos[-1]):
            return sucesos
```

Clase `TerminalesPorHttp(ConServidor)`; `self.id` sale de `self.abiertas.abrir("Demo", "prueba", self.repo, ["x"])["id"]` (el espía ejecuta `cat`):

| Prueba | Debe cumplirse |
|---|---|
| `test_el_flujo_exige_la_llave` | con `self.pedir("GET", "/api/terminales/flujo", …)`: `token=None` → 403; `host="evil.example"` → 403; `origen="http://evil.example"` → 403 |
| `test_el_flujo_trae_lo_abierto_y_luego_lo_que_pase` | hasta `al_dia` hay un `alta` con `titulo == "prueba"`; tras `POST teclas "hola\n"` (200, `{"hecho": True}`), llega una `salida` cuyo base64 contiene `hola` |
| `test_el_flujo_late_cuando_no_pasa_nada` | con `mock.patch.object(servidor, "LATIDO", 0.05)`, llega `{"t": "latido"}` |
| `test_un_flujo_abandonado_se_retira` | con `LATIDO` a 0.05: abrir el flujo, leer hasta `al_dia`, cerrar `self.conexion_del_flujo`; en menos de 3 s `self.abiertas.escuchan == 0` |
| `test_las_teclas_exigen_la_llave` | `POST /api/terminal` sin llave → 403 |
| `test_teclas_a_una_terminal_que_no_existe` | `id: "nada"` → 404 |
| `test_teclas_a_una_sesion_que_ya_termino` | abrir con el `Terminales` de verdad (`terminales.Terminales.abrir(self.abiertas, "Demo", "fin", self.repo, ["true"])`), esperar a `viva is False`; `teclas` → 409 |
| `test_cambiar_el_tamano` | `filas: 40, columnas: 100` → 200 |
| `test_un_tamano_absurdo_da_400` | para `(0, 100)`, `(40, -1)`, `(501, 100)`, `(40, 1001)`, `(True, 100)`, `("40", 100)` → 400 |
| `test_cerrar_la_quita_del_flujo` | `cerrar` → 200 y llega `{"t": "baja", "id": self.id}` |
| `test_una_accion_desconocida_da_400` | `accion: "borrar"` → 400 |
| `test_la_politica_admite_los_estilos_de_la_terminal` | `"style-src 'self' 'unsafe-inline';"` y `"script-src 'self';"` en `self.politica` |

- [x] Fallan → implementar → pasan todas las pruebas del repo → commit: «API de las terminales: flujo, teclas, tamaño y cierre».

### Tarea 7 · xterm.js en `vendor/` y `terminal.js`

**Ficheros:** crear `gestor/web/vendor/xterm/` y `gestor/web/terminal.js`; `gestor/web/index.html`; `tests/test_servidor.py`.

- [x] Traer la librería (en una carpeta temporal fuera del repo) y copiar cuatro ficheros, renombrando `.mjs` a `.js` y quitando la línea `//# sourceMappingURL=…`:

```bash
npm pack @xterm/xterm@6.0.0 @xterm/addon-fit@0.11.0 @xterm/addon-webgl@0.19.0
# lib/xterm.mjs → vendor/xterm/xterm.js · lib/addon-fit.mjs → addon-fit.js
# lib/addon-webgl.mjs → addon-webgl.js · css/xterm.css → xterm.css · LICENSE → LICENSE-xterm.txt
```

- [x] `index.html`: `<link rel="stylesheet" href="/vendor/xterm/xterm.css">` antes de `/estilo.css`.
- [x] Prueba en `Seguridad`, `test_la_terminal_web_se_sirve_desde_el_propio_gestor`: `/vendor/xterm/xterm.js` → 200 y `text/javascript`, con `export{` dentro; `/vendor/xterm/xterm.css` → 200 y `text/css`; `/vendor/xterm/LICENSE-xterm.txt` → 404. `test_la_pagina_no_carga_nada_de_fuera` sigue en verde.
- [x] `gestor/web/terminal.js`:

```js
export const TEMA = {
  background: '#030511', foreground: '#dfe4fb', cursor: '#f2c14e', cursorAccent: '#030511',
  selectionBackground: 'rgba(168, 184, 255, 0.3)',
  black: '#0b1026', red: '#ff6b4a', green: '#5cc8b8', yellow: '#f2c14e',
  blue: '#a9c4ff', magenta: '#9b8cff', cyan: '#7fd6e8', white: '#b6bfe0',
  brightBlack: '#7f8ab2', brightRed: '#ff8f75', brightGreen: '#8fe0d3', brightYellow: '#ffd873',
  brightBlue: '#c4d6ff', brightMagenta: '#bbb0ff', brightCyan: '#a8e6f2', brightWhite: '#eef1ff',
};

// alTeclear(texto) · alCambiarTamano(filas, columnas)
export function crearTerminal({ alTeclear, alCambiarTamano })
//   → { nodo, escribir(bytes /* Uint8Array */), reiniciar(), mostrar(), ocultar(), enfocar(), destruir() }
```

  - Opciones de `Terminal`: `fontFamily: '"JetBrains Mono", "JetBrainsMono Nerd Font", "Noto Sans Mono", Hack, monospace'`, `fontSize: 13`, `lineHeight: 1.15`, `cursorBlink: true`, `scrollback: 10000`, `theme: TEMA`.
  - `escribir` vale antes de `mostrar` (xterm guarda lo escrito). `mostrar()` abre la terminal en `nodo` la primera vez, carga WebGL (con `try`; ante `onContextLoss`, se suelta y sigue el pintado normal), ajusta con `FitAddon` y vigila el tamaño de `nodo` con `ResizeObserver` (un ajuste por cuadro). `ocultar()` suelta WebGL y deja de vigilar: solo la terminal a la vista gasta un contexto WebGL.
  - `onData` → `alTeclear`; `onResize` → `alCambiarTamano(rows, cols)`.
  - Ctrl+Mayús+C copia la selección (`navigator.clipboard.writeText`) con `preventDefault`, sin enviar nada a la sesión. Pegar lo hace el navegador.
- [x] Pasa la prueba nueva. Commit: «xterm.js copiada en vendor y envoltorio de la terminal».

### Tarea 8 · Modo sesión en la página

**Ficheros:** crear `gestor/web/sesion.js`; `gestor/web/app.js`, `gestor/web/index.html`, `estilos/entrada.css`, `gestor/web/estilo.css` (generado).

**Consume:** `crearTerminal` (tarea 7); `api`, `avisar`, `fallo`, `h`, `icono`, `colorDeProyecto`, `guardado`, constantes `PANEL` y `BOTON` de `app.js`; la API de la tarea 6.

**Produce** (`sesion.js`):

```js
export function crearModoSesion({ llave, api, avisar, alCambiar, alQuedarVacio, alPerderLlave, nueva })
//   → { vista, pestanas, abiertas(), mostrar(id), entrar(), salir() }
```

Comportamiento:

- **Flujo.** Al crearse, lee `/api/terminales/flujo` con `fetch` (cabecera `X-Gestor-Token`), `getReader()` y `TextDecoder`, partiendo por saltos de línea. `alta` de una terminal conocida → `reiniciar()` (viene una foto nueva); `al_dia` → se retiran las que la foto no trajo; `salida` → base64 a `Uint8Array` y `escribir`; `fin` → marca terminada; `baja` → se quita. Si el flujo cae, reintenta a 1 s, 2 s y luego cada 5 s. Con 403, `alPerderLlave()`.
- **Teclas.** Una cola por terminal: un solo `POST` en vuelo, hasta `TROZO = 8192` caracteres por envío (un pegado largo sale en varios, en orden). Si un envío falla, se vacía la cola y se avisa; con 404 o 409, la pestaña queda como terminada.
- **Pestañas** (`pestanas`, va en la cabecera): «← Cabina»; una por terminal con un punto del color de su proyecto, el título y un aspa; «+» abre otra sesión del proyecto elegido (`nueva()`). Una terminada sale apagada. Cerrar una viva pide dos pulsaciones: la primera cambia el aspa a «¿Cerrar?» durante 4 s; sin diálogos del navegador.
- **Vista** (`vista`, va en `<main>`): un panel con cabecera (punto verde o gris, título, proyecto) y el hueco donde vive el `nodo` de cada terminal; solo el de la activa sin `hidden`. Si la activa terminó, una línea al pie: «La sesión terminó (código N). Cierra la pestaña cuando quieras.»
- `mostrar(id)` vale aunque su `alta` no haya llegado aún. `entrar()` muestra y enfoca la activa; `salir()` la oculta. Al quitarse la última, `alQuedarVacio()`. `alCambiar()` tras cada alta, fin o baja.
- La activa se recuerda con `guardado('gestor-terminal', id)`.

Cambios en `app.js`:

- `estado.modo` (`'cabina'` | `'sesion'`), recordado con `guardado('gestor-modo', …)`. `cambiarModo(modo)` alterna `hidden` entre `cabina` y `modoSesion.vista`, y entre `#proyectos` y `modoSesion.pestanas`; llama a `entrar()` o `salir()`; al volver a la cabina, `cargar()`.
- `pintarTodo` monta los dos: `principal.replaceChildren(cabina, modoSesion.vista)`.
- `abrirDentro(boton, ruta, extra)`: `POST`, `modoSesion.mostrar(datos.terminal.id)`, `cambiarModo('sesion')`. Lo usan «Nueva sesión», «Crear ficha» y los dos «Reanudar».
- «Abrir en Konsole»: enlace discreto bajo el botón principal y botón con el icono `FUERA` (`title="Reanudar en Konsole"`) junto a cada «Reanudar»; usan el `lanzar` de hoy con `fuera: true` y el aviso «… abierta en Konsole.»
- En la cabecera, a la derecha, un botón `#ir-a-sesiones` («N abiertas», con punto verde) visible solo en la cabina y con alguna terminal; lleva al modo sesión.
- Al arrancar: si `gestor-modo` era `sesion` y tras el primer `al_dia` hay terminales, se entra en modo sesión con la recordada.
- Cabecera del fichero: la excepción de las teclas, como en `servidor.py`.

`index.html`: `<nav id="sesiones-abiertas" hidden>` junto a `#proyectos` (mismas clases) y el botón `#ir-a-sesiones`.

`estilos/entrada.css`: `@source` para `sesion.js` y `terminal.js`; en `@layer components`, el relleno de `.xterm` (0.6rem 0.8rem) y la barra de desplazamiento de `.xterm-viewport` con los colores del tema. Después, `npm run css`.

- [x] Escribir `sesion.js` y los cambios anteriores. `npm run css`.
- [x] Pruebas del repo en verde (la web no tiene automáticas).
- [x] Comprobar con Chrome sin ventana por el protocolo de depuración, como en las fases anteriores (`--enable-unsafe-swiftshader --use-angle=swiftshader`), arrancando `bin/gestor --no-abrir --puerto 8790` (pid guardado) con una bóveda desechable sobre este repo:
  1. «Nueva sesión» entra en modo sesión y se ve la bienvenida de Claude Code con colores.
  2. Escribir `/help` y Enter (no gasta tokens): aparece la ayuda; Escape la cierra.
  3. Cambiar el tamaño de la ventana: la terminal se reajusta sin texto cortado.
  4. Recargar la página: vuelve al modo sesión con la misma pantalla.
  5. «← Cabina» y «N abiertas»: ida y vuelta sin perder nada. «Reanudar» sobre la abierta lleva a su pestaña.
  6. Dos sesiones: cambiar de pestaña conserva cada pantalla.
  7. `/exit`: la pestaña queda terminada con su aviso. Aspa dos veces en una viva: se cierra.
  8. Consola del navegador sin errores ni avisos de la política de seguridad.
  9. Ctrl+C en `gestor` con una sesión abierta: `ps -eo pid,cmd | grep '[c]laude --add-dir'` no devuelve nada.
- [x] Commit: «Modo sesión: la terminal de Claude Code dentro del panel».

### Tarea 9 · Documentos, bóveda y parada

- [x] `docs/diseno-sesion-en-navegador.md`: sección «Fase 5, decisiones de detalle» con lo que haya quedado distinto del diseño (formato del flujo, trampolín, memoria de 512 kB, `GET /api/terminales` suprimida porque la foto llega por el flujo, una sola terminal con WebGL a la vez).
- [x] Bóveda (`~/Boveda/Proyectos/Gestor/`): líneas nuevas en `Mapa.md` (terminales, flujo y rutas, `terminal.js`, `sesion.js`, xterm en vendor, cómo se comprobó); `Ficha.md` (estado y «lo que más pesa»: la excepción de las teclas, xterm en vendor); `Tareas.md`: «Que el usuario pruebe la fase 5 en su navegador».
- [x] Pruebas completas en verde; commit: «Documentación de la fase 5».
- [ ] **Parada.** Contar al usuario qué probar (lista de abajo) y esperar su visto bueno antes de unir la rama a `main` y de empezar la fase 6.

## Verificación de extremo a extremo

1. `cd ~/Projects/Gestor && python3 -m unittest discover -s tests -t .` → todo en verde (222 de antes más unas 45 nuevas).
2. `npm run css` no deja cambios sin guardar en `gestor/web/estilo.css`.
3. Los nueve puntos de la tarea 8, sin ventana.
4. Lo que solo puede ver el usuario, con su gráfica y su teclado: `gestor`, «Nueva sesión» en el Gestor, una conversación corta de verdad, pegar un texto largo, fluidez al escribir con la escena 3D detrás, y que «Abrir en Konsole» sigue funcionando.

## Fuera de esta fase

Columna «En vivo» y ganchos (fase 6), órbita 3D y marcas de «sesión abierta» en la cabina (fases 6 y 7), «Adjuntar» dentro del navegador, y pausar la escena en modo sesión (solo si el punto 4 muestra que hace falta).

## Cómo ejecutarlo

Tarea a tarea en una sola sesión, sin subagentes: las tareas comparten interfaces y son pocas. Esta sesión ya es larga: lo sensato es hacer aquí la tarea 1 (dejar diseño y plan en el repo), cerrar con `/bitacora` y ejecutar el resto en una sesión nueva, que arranca leyendo `docs/plan-fase-5-terminal.md`.
