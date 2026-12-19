"""OpenCode como segunda herramienta del panel: solo abrir una sesión y continuar la última.

Lo que sabemos de ella está en `docs/herramientas/opencode.md` (comprobado con 1.19.6). Sin lista de
sesiones, sin uso, sin «En vivo» y sin agente autónomo: eso son fases posteriores.
"""

import json
from pathlib import Path

from gestor import vivo
from gestor.config import Configuracion
from gestor.herramientas import opencode_base
from gestor.herramientas.base import Capacidades

GANCHO = Path(__file__).with_name("opencode_vivo.js")  # el plugin de «En vivo»


class OpenCode:
    nombre = "opencode"
    capacidades = Capacidades(
        reanudar=False, nombrar=False, listar_sesiones=False, uso=False, en_vivo=True, agente=False,
        continuar_ultima=True,
    )
    modelos = ()

    def __init__(self, modelo, ejecutable="opencode", datos=None):
        self.modelo = modelo
        self.ejecutable = ejecutable
        self.datos = Path(datos) if datos is not None else Configuracion.opencode  # la carpeta de su base

    def preparar_ganchos(self, configuracion):
        """(ajustes, avisos) de «En vivo»: OpenCode no lleva ajustes, solo el fichero de avisos."""
        return None, vivo.preparar_avisos(configuracion.cache)

    def orden_de_sesion(self, proyecto, configuracion, resumen, hoy, continuar=False, avisos=None):
        """Orden de OpenCode: el resumen de arranque va por `instructions` de una configuración que
        solo vive en esa sesión (`OPENCODE_CONFIG_CONTENT`), sin escribir nada en el proyecto, y el
        modelo se fija con `-m`. `continuar` retoma la última sesión de la carpeta. Con `avisos`,
        la sesión carga el plugin de «En vivo», que apunta ahí."""
        ajustes = {"instructions": [str(resumen)]}
        entorno = []
        if avisos is not None:
            ajustes["plugin"] = [GANCHO.as_uri()]
            entorno.append(f"GESTOR_AVISOS={avisos}")
        contenido = json.dumps(ajustes, ensure_ascii=False)
        orden = ["env", f"OPENCODE_CONFIG_CONTENT={contenido}", *entorno, self.ejecutable, "-m", self.modelo]
        return [*orden, "--continue"] if continuar else orden

    def gasto_5h(self, ahora):
        """Dólares de las últimas 5 horas, de todas las carpetas, o None si no se puede saber.

        OpenCode no tiene ventana de cuota propia: se suma lo que costó cada respuesta del asistente
        de esas 5 horas, leído de su base."""
        return opencode_base.gasto_desde(self.datos, ahora - 5 * 3600)
