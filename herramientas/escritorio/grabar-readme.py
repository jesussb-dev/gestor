#!/usr/bin/env python3
"""Graba las imágenes de la aplicación de escritorio que salen en los README, sobre la demostración.

    grabar-readme.py <carpeta de salida> <escena> [es|en]     → <escena>.webp

La abre en un KWin virtual, con cuenta y buses aparte: no sale ninguna ventana en la pantalla de verdad ni nada de quien
la graba. El ratón y el teclado son de verdad para la aplicación (protocolo `org_kde_kwin_fake_input`) y los cuadros los
da KWin por D-Bus. Las posiciones son las de una ventana de 1440 × 900: si cambia el reparto, hay que mirarlas otra vez.
Cómo se usa, en `herramientas/navegador/LEEME.md`.
"""

import os
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

AQUI = Path(__file__).resolve()
REPO = AQUI.parents[2]
ANCHO, ALTO, CUADROS = 1440, 900, 12
FORMATOS = {4: "bgr0", 5: "bgra", 6: "bgra", 16: "rgb0", 17: "rgba", 18: "rgba"}  # los de QImage, como los llama ffmpeg
NOMBRE = "io.github.jesussb_dev.ManAgents.Demo"
OBJETO = "/" + NOMBRE.replace(".", "/")
CON_MOVIMIENTO = {"cabina", "sesion"}  # en las demás la escena se queda quieta, y el fichero pesa mucho menos


def montar(salida, escena, lengua):
    programa = Path(os.environ.get("MANAGENTS_ESCRITORIO") or REPO / "escritorio/target/release/managents-escritorio")
    if not programa.exists():
        sys.exit(f"Falta {programa}: compílalo, o di dónde está con MANAGENTS_ESCRITORIO")
    video = salida / f"{escena}.mkv"
    video.unlink(missing_ok=True)
    cuenta = Path(tempfile.mkdtemp(prefix="mg-"))
    try:
        for carpeta in ("casa/.config", "sesion", "tmp"):
            (cuenta / carpeta).mkdir(parents=True, mode=0o700)
        # Los servicios de la demostración son unidades de systemd del usuario.
        (cuenta / "sesion/systemd").symlink_to(f"/run/user/{os.getuid()}/systemd")
        (cuenta / "casa/.config/kwinrulesrc").write_text(
            "[General]\ncount=1\nrules=1\n[1]\nDescription=entera\nwmclass=ManAgents\nwmclassmatch=2\n"
            "maximizehoriz=true\nmaximizehorizrule=2\nmaximizevert=true\nmaximizevertrule=2\n", encoding="utf-8")
        if escena not in CON_MOVIMIENTO:
            (cuenta / "casa/.config/gtk-4.0").mkdir()
            (cuenta / "casa/.config/gtk-4.0/settings.ini").write_text("[Settings]\ngtk-enable-animations=false\n", encoding="utf-8")
        orden = cuenta / "managents"
        orden.write_text(f'#!/bin/sh\nexec {sys.executable} {REPO}/herramientas/navegador/demo-con-agente.py "$@"\n', encoding="utf-8")
        orden.chmod(0o700)
        # Un bus sin servicios: los portales y la accesibilidad del sistema no arrancan aquí y harían esperar a la aplicación.
        (cuenta / "bus.conf").write_text(
            f"<busconfig><type>session</type><listen>unix:tmpdir={cuenta}/tmp</listen><policy context='default'><allow send_destination='*' "
            "eavesdrop='true'/><allow eavesdrop='true'/><allow own='*'/></policy></busconfig>", encoding="utf-8")
        entorno = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "MANAGENTS_", "WAYLAND_", "DBUS_", "CLAUDE", "QT_", "GTK_"))
                   and k not in ("DISPLAY", "LANGUAGE", "LC_ALL", "LC_MESSAGES")}
        entorno |= {
            "HOME": str(cuenta / "casa"), "XDG_RUNTIME_DIR": str(cuenta / "sesion"), "TMPDIR": str(cuenta / "tmp"), "XDG_CURRENT_DESKTOP": "KDE",
            "LANG": {"es": "es_ES.UTF-8", "en": "en_US.UTF-8"}[lengua], "KWIN_SCREENSHOT_NO_PERMISSION_CHECKS": "1",
            "KWIN_WAYLAND_NO_PERMISSION_CHECKS": "1", "MANAGENTS_ORDEN": str(orden),
            "PROGRAMA": str(programa), "GTK_A11Y": "none",
        }
        with open(salida / f"{escena}-kwin.log", "w", encoding="utf-8") as registro:
            subprocess.run(
                ["dbus-run-session", f"--config-file={cuenta}/bus.conf", "--", "kwin_wayland", "--virtual", "--width", str(ANCHO), "--height", str(ALTO), "--no-lockscreen",
                 "--no-global-shortcuts", "--exit-with-session", f"{sys.executable} {AQUI} --dentro {salida} {escena} {lengua}"],
                env=entorno, timeout=170, stdout=registro, stderr=registro, check=False)
    finally:
        shutil.rmtree(cuenta, ignore_errors=True)
    if not video.exists():
        sys.exit((salida / f"{escena}-kwin.log").read_text(encoding="utf-8"))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-vf", "scale=1000:-2:flags=lanczos", "-c:v", "libwebp_anim", "-quality", "60",
                    "-loop", "0", salida / f"{escena}.webp"], check=True)


class Entrada:
    """Un cliente de Wayland con lo justo para mover el ratón y teclear."""

    TECLAS = {c: n for fila, primera in (("qwertyuiop", 16), ("asdfghjkl", 30), ("zxcvbnm", 44)) for n, c in enumerate(fila, primera)} | {" ": 57, "\n": 28}

    def __init__(self):
        self.s = socket.socket(socket.AF_UNIX)
        self.s.connect(str(Path(os.environ["XDG_RUNTIME_DIR"]) / os.environ["WAYLAND_DISPLAY"]))
        self.x, self.y = ANCHO * 0.5, ALTO * 0.62
        self.mandar(1, 1, struct.pack("I", 2))  # wl_display.get_registry
        self.mandar(1, 0, struct.pack("I", 3))  # wl_display.sync
        resto = b""
        while True:
            resto += self.s.recv(65536)
            while len(resto) >= 8 and len(resto) >= (largo := struct.unpack_from("I", resto, 4)[0] >> 16):
                quien, que = struct.unpack_from("II", resto)
                cuerpo, resto = resto[8:largo], resto[largo:]
                if quien == 2 and que & 0xFFFF == 0:
                    numero, n = struct.unpack_from("II", cuerpo)
                    if cuerpo[8:8 + n - 1] == b"org_kde_kwin_fake_input":
                        self.mandar(2, 0, struct.pack("I", numero) + self.cadena("org_kde_kwin_fake_input") + struct.pack("II", 4, 4))
                        self.mandar(4, 0, self.cadena("grabar") + self.cadena("README"))
                if quien == 3:
                    self.poner(self.x, self.y)
                    return

    @staticmethod
    def cadena(texto):
        crudo = texto.encode() + b"\0"
        return struct.pack("I", len(crudo)) + crudo + b"\0" * (-len(crudo) % 4)

    def mandar(self, quien, que, cuerpo=b""):
        self.s.sendall(struct.pack("II", quien, (8 + len(cuerpo)) << 16 | que) + cuerpo)

    def poner(self, x, y):
        self.x, self.y = x, y
        self.mandar(4, 9, struct.pack("ii", int(x * 256), int(y * 256)))

    def ir(self, x, y, tarda=0.6):
        de_x, de_y, pasos = self.x, self.y, int(tarda * 60)
        for paso in range(1, pasos + 1):
            u = paso / pasos
            u = u * u * (3 - 2 * u)
            self.poner(de_x + (x - de_x) * u, de_y + (y - de_y) * u)
            time.sleep(1 / 60)

    def boton(self, abajo):
        self.mandar(4, 2, struct.pack("II", 0x110, abajo))

    def pulsar(self, x, y, espera=1.2):
        self.ir(x, y)
        time.sleep(0.25)
        self.boton(1)
        time.sleep(0.09)
        self.boton(0)
        time.sleep(espera)

    def rueda(self, cuanto):
        for _ in range(cuanto):
            self.mandar(4, 3, struct.pack("Ii", 0, 15 * 256))
            time.sleep(0.12)

    def tecla(self, codigo, pausa=0.02):
        for abajo in (1, 0):
            self.mandar(4, 10, struct.pack("II", codigo, abajo))
            time.sleep(pausa)

    def escribir(self, texto):
        for letra in texto:
            self.tecla(self.TECLAS[letra])


class Camara:
    def __init__(self):
        from gi.repository import Gio, GLib

        self.Gio, self.GLib = Gio, GLib
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)

    def cuadro(self):
        lee, escribe = os.pipe()
        trozos = []
        lector = threading.Thread(target=lambda: trozos.extend(iter(lambda: os.read(lee, 1 << 20), b"")))
        lector.start()
        lista = self.Gio.UnixFDList.new()
        lista.append(escribe)
        os.close(escribe)
        dicho, _ = self.bus.call_with_unix_fd_list_sync(
            "org.kde.KWin", "/org/kde/KWin/ScreenShot2", "org.kde.KWin.ScreenShot2", "CaptureWorkspace",
            self.GLib.Variant("(a{sv}h)", ({"include-cursor": self.GLib.Variant("b", True)}, 0)),
            None, self.Gio.DBusCallFlags.NONE, 10000, lista, None)
        del lista
        lector.join()
        os.close(lee)
        datos = dicho.unpack()[0]
        assert (datos["width"], datos["height"], datos["stride"]) == (ANCHO, ALTO, ANCHO * 4), datos
        self.formato = FORMATOS[datos["format"]]
        return b"".join(trozos)

    def ffmpeg(self, *mas):
        return subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", self.formato, "-s", f"{ANCHO}x{ALTO}", "-r", str(CUADROS),
                                 "-i", "-", *map(str, mas)], stdin=subprocess.PIPE)

    def grabar(self, fichero):
        # Sin pérdida, y el WebP se hace al acabar: comprimir a la vez que se graba quitaría cuadros.
        self.cuadro()  # para saber el formato
        self.video = self.ffmpeg("-c:v", "libx264rgb", "-qp", 0, "-preset", "ultrafast", fichero)
        self.parar = threading.Event()
        self.nuevos = self.puestos = 0

        def seguir():
            inicio = time.monotonic()
            while not self.parar.is_set():
                cuadro = self.cuadro()
                self.nuevos += 1
                hasta = int((time.monotonic() - inicio) * CUADROS) + 1
                while self.puestos < hasta:  # si KWin tarda, se repite: que no corra más de la cuenta
                    self.video.stdin.write(cuadro)
                    self.puestos += 1
                time.sleep(max(0, inicio + self.puestos / CUADROS - time.monotonic()))

        self.hilo = threading.Thread(target=seguir)
        self.hilo.start()

    def cortar(self):
        self.parar.set()
        self.hilo.join()
        self.video.stdin.close()
        self.video.wait()
        print(f"{self.puestos / CUADROS:.1f} s; {self.nuevos} cuadros distintos de {self.puestos}", flush=True)


def dentro(salida, escena, lengua):
    with open(salida / f"{escena}.log", "w", encoding="utf-8") as registro:
        aplicacion = subprocess.Popen([os.environ["PROGRAMA"], "--demo"], stdout=registro, stderr=registro)
    try:
        for _ in range(100):
            r = subprocess.run(["gdbus", "call", "--session", "--dest", NOMBRE, "--object-path", OBJETO, "--method", "org.gtk.Actions.List"],
                               capture_output=True, text=True, check=False)
            if "nueva-sesion" in r.stdout:
                break
            time.sleep(0.2)
        else:
            sys.exit(f"La aplicación no se ha abierto: {r.stdout}{r.stderr}")
        time.sleep(4)
        entrada, camara, video = Entrada(), Camara(), salida / f"{escena}.mkv"
        time.sleep(0.5)
        camara.grabar(video)
        try:
            ESCENAS[escena](entrada, lambda es, en: en if lengua == "en" else es)
        except BaseException:
            camara.cortar()
            video.unlink()  # sin vídeo, quien lo pidió sabe que ha fallado
            raise
        camara.cortar()
    finally:
        aplicacion.send_signal(signal.SIGTERM)  # con la demostración, para también su servidor
        aplicacion.wait(10)


def cabina(e, di):
    time.sleep(2)
    e.pulsar(*di((872, 528), (877, 528)), 1.5)
    e.pulsar(530, 27, 3)
    e.pulsar(266, 27, 2.5)


def sesion(e, di):
    time.sleep(0.5)
    e.pulsar(190, 312, 1)
    e.ir(700, 860)
    time.sleep(1.5)
    e.escribir(di("guarda un umbral de viento para cada puerto\n", "store a wind threshold for each harbour\n"))
    time.sleep(11)


def notas(e, di):
    time.sleep(0.6)
    e.pulsar(1190, 101, 2)
    e.pulsar(1307, 101, 2)
    e.pulsar(1070, 101, 1)
    e.pulsar(1080, 28, 0.2)
    e.escribir(di("viento", "wind"))
    time.sleep(2.2)
    e.tecla(1)
    time.sleep(0.8)
    e.pulsar(1062, 257, 1.6)
    e.pulsar(1118, di(765, 743), 2)


def servicios(e, di):
    time.sleep(0.6)
    e.pulsar(97, di(763, 739), 3)
    e.pulsar(289, di(785, 761), 0.8)
    for ruta in ("", "index.html", "faro/avisos.py"):
        with urllib.request.urlopen(f"http://127.0.0.1:8765/{ruta}") as r:
            r.read()
        time.sleep(1.4)
    time.sleep(1.5)
    e.tecla(1)
    time.sleep(0.8)
    e.pulsar(97, di(785, 761), 2.5)


def agente(e, di):
    time.sleep(0.8)
    e.pulsar(1147, 512, 1)
    e.pulsar(1275, di(537, 557), 1)
    e.ir(190, 640)
    e.rueda(8)
    time.sleep(0.6)
    e.pulsar(257, di(708, 683), 9)  # el registro, hasta que acaba
    e.tecla(1)
    time.sleep(1)
    e.pulsar(1147, 512, 2.5)  # el informe, desde la tarea que ha dejado por revisar
    e.ir(720, 600)
    for _ in range(3):
        e.rueda(5)
        time.sleep(2)
    e.tecla(1)
    time.sleep(0.8)
    e.pulsar(257, di(726, 701), 3)


ESCENAS = {f.__name__: f for f in (cabina, sesion, notas, servicios, agente)}

if __name__ == "__main__":
    if sys.argv[1] == "--dentro":
        dentro(Path(sys.argv[2]), *sys.argv[3:5])
    else:
        carpeta = Path(sys.argv[1]).resolve()
        carpeta.mkdir(parents=True, exist_ok=True)
        montar(carpeta, sys.argv[2], (sys.argv[3:] or ["es"])[0])
