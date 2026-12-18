"""OpenCode como segunda herramienta del panel: solo abrir una sesión y continuar la última.

Lo que sabemos de ella está en `docs/herramientas/opencode.md` (comprobado con 1.19.6). Sin lista de
sesiones, sin uso, sin «En vivo» y sin agente autónomo: eso son fases posteriores.
"""

import json

from gestor.herramientas.base import Capacidades


class OpenCode:
    nombre = "opencode"
    capacidades = Capacidades(
        reanudar=False, nombrar=False, listar_sesiones=False, uso=False, en_vivo=False, agente=False,
        continuar_ultima=True,
    )
    modelos = ()

    def __init__(self, modelo, ejecutable="opencode"):
        self.modelo = modelo
        self.ejecutable = ejecutable

    def orden_de_sesion(self, proyecto, configuracion, resumen, hoy, continuar=False):
        """Orden de OpenCode: el resumen de arranque va por `instructions` de una configuración que
        solo vive en esa sesión (`OPENCODE_CONFIG_CONTENT`), sin escribir nada en el proyecto, y el
        modelo se fija con `-m`. `continuar` retoma la última sesión de la carpeta."""
        contenido = json.dumps({"instructions": [str(resumen)]}, ensure_ascii=False)
        orden = ["env", f"OPENCODE_CONFIG_CONTENT={contenido}", self.ejecutable, "-m", self.modelo]
        return [*orden, "--continue"] if continuar else orden
