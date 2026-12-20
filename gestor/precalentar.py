"""Precalentar una herramienta al arrancar el gestor, para que su primera sesión no se quede colgada.

OpenCode, la primera vez que carga un plugin en una carpeta de configuración nueva, instala
`@opencode-ai/plugin` y tarda unos 3 minutos (después, un segundo). El gestor lo hace en segundo
plano nada más arrancar, y mientras sigue en ello el panel no abre una sesión que cargue el plugin:
dice cuánto lleva y la página enseña una barra de carga (`Panel._abrir_con_otra`).
"""

import subprocess
import threading
import time

TOPE = 600  # segundos: si tarda más, se deja y la sesión se abre como siempre


class Precalentado:
    def __init__(self, orden, ejecutar=subprocess.run, reloj=time.monotonic, tope=TOPE):
        self.orden = orden
        self._ejecutar = ejecutar
        self._reloj = reloj
        self._tope = tope
        self._inicio = None
        self._hecho = threading.Event()

    def empezar(self):
        self._inicio = self._reloj()
        threading.Thread(target=self._correr, name="precalentar", daemon=True).start()

    def _correr(self):
        try:
            self._ejecutar(
                self.orden,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=self._tope,
            )
        except (OSError, subprocess.SubprocessError):
            pass  # sin precalentar, la sesión se abre igual: solo tardará en pintarse
        finally:
            self._hecho.set()

    def cargando(self):
        """Segundos que lleva, o None si no ha empezado o ya acabó."""
        if self._inicio is None or self._hecho.is_set():
            return None
        return self._reloj() - self._inicio

    def esperar(self, segundos=None):
        """Si ha acabado (o no llegó a empezar) dentro de esos segundos."""
        return self._inicio is None or self._hecho.wait(segundos)
