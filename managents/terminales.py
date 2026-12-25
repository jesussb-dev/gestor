"""Terminales abiertas dentro del panel: una orden por pseudoterminal y su salida, repartida.

Cada orden corre en su propia sesión, con la pseudoterminal como terminal de control, así que
recibe los cambios de tamaño y muere si el panel desaparece. Un hilo por terminal lee lo que
pinta, guarda lo reciente (para repintar una página que se recarga) y lo reparte a quien escucha.
Qué orden se abre lo decide quien llama, nunca el navegador.
"""

import base64
import os
import pty
import queue
import re
import secrets
import signal
import subprocess
import sys
import termios
import threading
import time

from managents.idioma import t

FILAS = (2, 500)  # los tamaños que se aceptan
COLUMNAS = (2, 1000)
TAMANO_INICIAL = (30, 120)  # mientras la página no ha dicho cuánto mide su hueco
MEMORIA = 512 * 1024  # bytes de salida reciente que se guardan por terminal
ESPERA_AL_CERRAR = 3.0  # segundos entre SIGHUP y SIGKILL
LECTURA = 65536  # bytes por lectura de la pseudoterminal
REPINTADO = 0.15  # segundos con el tamaño cambiado para que la orden vuelva a pintar
BUSCA_LINEA = 4096  # bytes en los que se busca un principio de línea al recortar la memoria
ATRASO = 256  # sucesos sin recoger tras los que se corta a quien escucha

# Los modos de la terminal (`ESC [ ? n h` los activa y `… l` los quita) y el reinicio completo (`ESC c`).
MODOS = re.compile(rb"\x1b\[\?([0-9;]+)([hl])|\x1bc")
PANTALLA_COMPLETA = (b"1049", b"1047", b"47")
SINCRONIA = b"2026"  # «no pintes hasta que acabe»: repetirlo dejaría la terminal esperando

# Lo que ejecuta el hijo antes de la orden: sesión propia y la pseudoterminal como terminal de
# control. Va en un proceso aparte (y no en `preexec_fn`) porque el servidor tiene hilos.
TRAMPOLIN = """\
import fcntl, os, sys, termios
mensaje = sys.argv.pop(1)
os.setsid()
fcntl.ioctl(0, termios.TIOCSCTTY, 0)
try:
    os.execvp(sys.argv[1], sys.argv[1:])
except OSError as error:
    sys.exit(mensaje.format(orden=sys.argv[1], error=error))
"""


class NoExiste(Exception):
    """No hay ninguna terminal abierta con ese identificador."""


class Terminada(Exception):
    """La orden de esa terminal ya acabó."""


class _Terminal:
    def __init__(self, proyecto, titulo, sesion, proceso, maestro, filas, columnas, herramienta=None):
        self.id = secrets.token_urlsafe(12)
        self.proyecto = proyecto
        self.titulo = titulo
        self.sesion = sesion
        self.herramienta = herramienta  # de qué herramienta es la sesión: la franja de cuota la sigue
        self.proceso = proceso
        self.maestro = maestro  # None cuando ya se ha cerrado
        self.uso = threading.Lock()  # quien escribe en el maestro, lo redimensiona o lo cierra
        self.memoria = bytearray()
        self.modos = {}  # los que quedaron puestos o quitados en lo que ya se ha tirado de la memoria
        self.filas = filas  # el tamaño de ahora: quien repinta la memoria tiene que usar el mismo
        self.columnas = columnas
        self.viva = True
        self.codigo = None
        self.vivo = None  # lo último que se anotó de ella («En vivo»): va en la foto de quien llega

    def foto(self):
        """Lo que hay que pintar para dejar una terminal nueva como esta.

        Un programa a pantalla completa activa sus modos una sola vez, al empezar: si ese principio ya se ha
        tirado, van delante. Primero el cambio de pantalla, que borra lo que haya.
        """
        orden = sorted(self.modos, key=lambda modo: modo not in PANTALLA_COMPLETA)
        return b"".join(b"\x1b[?" + modo + self.modos[modo] for modo in orden) + self.memoria

    @property
    def a_medias(self):
        """A pantalla completa y sin el principio: puede faltar algo que la orden no ha vuelto a pintar."""
        return any(self.modos.get(modo) == b"h" for modo in PANTALLA_COMPLETA)

    def descripcion(self):
        return {
            "id": self.id,
            "proyecto": self.proyecto,
            "sesion": self.sesion,
            "titulo": self.titulo,
            "herramienta": self.herramienta,
            "viva": self.viva,
            "codigo": self.codigo,
            "filas": self.filas,
            "columnas": self.columnas,
        }


def _en_base64(datos):
    return base64.b64encode(datos).decode("ascii")


def _senalar(proceso, senal):
    """Manda la señal al grupo de la orden; si el grupo aún no existe, al proceso.

    Solo mientras el proceso no se haya recogido: después su número puede ser ya de otro.
    """
    if proceso.poll() is not None:
        return
    try:
        os.killpg(proceso.pid, senal)
    except ProcessLookupError:
        proceso.send_signal(senal)


def _rematar(proceso, espera):
    """Hilo de `cerrar`: si la orden no ha hecho caso de la primera señal, la mata."""
    try:
        proceso.wait(espera)
    except subprocess.TimeoutExpired:
        _senalar(proceso, signal.SIGKILL)


class Terminales:
    def __init__(self):
        # Un solo cerrojo para el registro, la memoria de cada terminal y las colas: quien se
        # suscribe ve una foto coherente y, desde ahí, cada suceso una sola vez y en orden.
        self._cerrojo = threading.Lock()
        self._abiertas = {}
        self._colas = []
        # El último tamaño que se sabe que tiene el hueco de la página: con él nacen las nuevas, para
        # que la orden no pinte su primera pantalla a un tamaño y la página la ajuste al instante.
        self._tamano = TAMANO_INICIAL

    def recordar_tamano(self, filas, columnas):
        """Apunta cuánto mide el hueco de la página; lo absurdo se ignora."""
        if FILAS[0] <= filas <= FILAS[1] and COLUMNAS[0] <= columnas <= COLUMNAS[1]:
            self._tamano = (filas, columnas)

    @property
    def escuchan(self):
        with self._cerrojo:
            return len(self._colas)

    def abrir(self, proyecto, titulo, directorio, orden, sesion=None, filas=None, columnas=None, entorno=None, herramienta=None):
        """Abre la orden en una pseudoterminal. Sin `entorno`, hereda el de ManAgents.

        Sin `filas` ni `columnas`, nace con el último tamaño recordado del hueco de la página.
        """
        filas = self._tamano[0] if filas is None else filas
        columnas = self._tamano[1] if columnas is None else columnas
        entorno = os.environ if entorno is None else entorno
        maestro, esclavo = pty.openpty()
        try:
            termios.tcsetwinsize(esclavo, (filas, columnas))
            proceso = subprocess.Popen(
                [sys.executable, "-I", "-c", TRAMPOLIN, t("managents: no se pudo ejecutar {orden}: {error}"), *orden],
                cwd=directorio,
                stdin=esclavo,
                stdout=esclavo,
                stderr=esclavo,
                close_fds=True,
                env={**entorno, "TERM": "xterm-256color", "COLORTERM": "truecolor"},
            )
        except BaseException:
            os.close(maestro)
            raise
        finally:
            os.close(esclavo)
        terminal = _Terminal(proyecto, titulo, sesion, proceso, maestro, filas, columnas, herramienta)
        with self._cerrojo:
            self._abiertas[terminal.id] = terminal
            descripcion = terminal.descripcion()
            self._repartir({"t": "alta", "terminal": descripcion})
        threading.Thread(
            target=self._leer, args=(terminal,), name=f"terminal-{terminal.id}", daemon=True
        ).start()
        return descripcion

    def lista(self):
        with self._cerrojo:
            return [terminal.descripcion() for terminal in self._abiertas.values()]

    def suscribir(self):
        """Una cola de sucesos que empieza con la foto de lo que hay y acaba esa foto en `al_dia`.

        Si quien escucha deja de recoger, a los `ATRASO` sucesos se le corta: la cola se queda
        solo con `corte` y deja de recibir. Le toca suscribirse otra vez, con una foto nueva.
        """
        cola = queue.Queue()
        with self._cerrojo:
            for terminal in self._abiertas.values():
                cola.put({"t": "alta", "terminal": terminal.descripcion()})
                if terminal.memoria:
                    cola.put(
                        {"t": "salida", "id": terminal.id, "d": _en_base64(terminal.foto())}
                    )
                if terminal.vivo is not None:
                    cola.put({"t": "vivo", "id": terminal.id, "vivo": terminal.vivo})
            cola.put({"t": "al_dia"})
            self._colas.append(cola)
            a_medias = [terminal for terminal in self._abiertas.values() if terminal.viva and terminal.a_medias]
        if a_medias:
            threading.Thread(target=self._pedir_repintado, args=(a_medias,), name="repintado", daemon=True).start()
        return cola

    @staticmethod
    def _pedir_repintado(terminales):
        """Un cambio de tamaño de ida y vuelta: a pantalla completa, la orden lo vuelve a pintar todo."""
        for menos in (1, 0):
            for terminal in terminales:
                with terminal.uso:
                    if terminal.maestro is not None:
                        termios.tcsetwinsize(terminal.maestro, (terminal.filas - menos, terminal.columnas))
            if menos:
                time.sleep(REPINTADO)

    def desuscribir(self, cola):
        with self._cerrojo:
            if cola in self._colas:
                self._colas.remove(cola)

    def de_sesion(self, sesion):
        """La terminal viva de esa sesión (de Claude Code u OpenCode), si el panel la tiene abierta."""
        with self._cerrojo:
            for terminal in self._abiertas.values():
                if terminal.viva and terminal.sesion == sesion:
                    return terminal.descripcion()
        return None

    def anotar(self, id, vivo, sesion=None):
        """Guarda lo que se sabe de la sesión de esa terminal y lo reparte a quien escucha.

        Con `sesion`, la terminal pasa a ser la de esa sesión (cambia con `/clear` o con la sesión nueva
        que apunta el plugin de OpenCode).
        """
        with self._cerrojo:
            terminal = self._abiertas.get(id)
            if terminal is None:
                raise NoExiste(id)
            terminal.vivo = vivo
            if sesion:
                terminal.sesion = sesion
            self._repartir({"t": "vivo", "id": id, "vivo": vivo})

    def escribir(self, id, datos):
        """Teclas hacia la orden. `Terminada` si ya acabó."""
        terminal = self._buscar(id)
        with terminal.uso:
            if not terminal.viva or terminal.maestro is None:
                raise Terminada(id)
            pendiente = memoryview(datos)
            while pendiente:
                try:
                    enviados = os.write(terminal.maestro, pendiente)
                except OSError as error:  # la orden acabó a media escritura
                    raise Terminada(id) from error
                pendiente = pendiente[enviados:]

    def redimensionar(self, id, filas, columnas):
        """Cambia el tamaño; la orden se entera con SIGWINCH. En una terminada no hace nada."""
        terminal = self._buscar(id)
        with terminal.uso:
            if terminal.maestro is not None:
                termios.tcsetwinsize(terminal.maestro, (filas, columnas))
                with self._cerrojo:
                    terminal.filas, terminal.columnas = filas, columnas
                self.recordar_tamano(filas, columnas)

    def cerrar(self, id):
        """La quita, avisa de la baja y mata lo que quede, sin esperar a que muera."""
        with self._cerrojo:
            terminal = self._abiertas.pop(id, None)
            if terminal is None:
                raise NoExiste(id)
            self._repartir({"t": "baja", "id": id})
        if terminal.proceso.poll() is None:
            _senalar(terminal.proceso, signal.SIGHUP)
            threading.Thread(
                target=_rematar,
                args=(terminal.proceso, ESPERA_AL_CERRAR),
                name=f"cierre-{id}",
                daemon=True,
            ).start()

    def cerrar_todas(self):
        """Síncrona: al volver no queda ninguna orden viva."""
        with self._cerrojo:
            terminales = list(self._abiertas.values())
            self._abiertas.clear()
        for terminal in terminales:
            _senalar(terminal.proceso, signal.SIGHUP)
        limite = time.monotonic() + ESPERA_AL_CERRAR
        for terminal in terminales:
            try:
                terminal.proceso.wait(max(0.0, limite - time.monotonic()))
            except subprocess.TimeoutExpired:
                _senalar(terminal.proceso, signal.SIGKILL)
                terminal.proceso.wait()

    def _buscar(self, id):
        with self._cerrojo:
            terminal = self._abiertas.get(id)
        if terminal is None:
            raise NoExiste(id)
        return terminal

    def _repartir(self, suceso):
        """Con el cerrojo ya tomado. A quien no recoge se le corta, para no guardarle sin fin."""
        for cola in list(self._colas):
            if cola.qsize() < ATRASO:
                cola.put(suceso)
                continue
            self._colas.remove(cola)
            with cola.mutex:
                cola.queue.clear()
            cola.put({"t": "corte"})

    def _leer(self, terminal):
        """Hilo de cada terminal: reparte lo que pinta la orden y avisa cuando acaba."""
        while True:
            try:
                datos = os.read(terminal.maestro, LECTURA)
            except OSError:  # error 5: la orden cerró su extremo
                break
            if not datos:
                break
            with self._cerrojo:
                if self._abiertas.get(terminal.id) is terminal:
                    self._guardar(terminal, datos)
                    self._repartir({"t": "salida", "id": terminal.id, "d": _en_base64(datos)})
        codigo = terminal.proceso.wait()
        with self._cerrojo:
            terminal.viva = False
            terminal.codigo = codigo
            if self._abiertas.get(terminal.id) is terminal:
                self._repartir({"t": "fin", "id": terminal.id, "codigo": codigo})
        # Con el cerrojo de uso: nadie puede estar escribiendo en un número de fichero que,
        # una vez cerrado, el sistema puede dar a otra cosa.
        with terminal.uso:
            os.close(terminal.maestro)
            terminal.maestro = None

    @staticmethod
    def _guardar(terminal, datos):
        """Añade a la memoria; si se pasa, tira lo más antiguo y apunta los modos que se van con ello.

        Lo que queda empieza en una línea o, si no la hay cerca (a pantalla completa no se escriben), en una
        secuencia: cortada por la mitad se pintaría como texto.
        """
        terminal.memoria += datos
        sobra = len(terminal.memoria) - MEMORIA
        if sobra <= 0:
            return
        corte = terminal.memoria.find(b"\n", sobra, sobra + BUSCA_LINEA) + 1
        if not corte:
            corte = max(sobra, terminal.memoria.find(b"\x1b", sobra))
        for modo in MODOS.finditer(terminal.memoria, 0, corte):
            if modo[1] is None:
                terminal.modos.clear()
                continue
            for numero in modo[1].split(b";"):
                if numero != SINCRONIA:
                    terminal.modos[bytes(numero)] = bytes(modo[2])
        del terminal.memoria[:corte]
