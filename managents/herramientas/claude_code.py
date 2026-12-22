"""Claude Code como herramienta del panel.

Es el código que ya había (`lanzador`, `sesiones`, `vivo`, `agentes`) detrás de la interfaz de
`herramientas.base`: no cambia nada de cómo se lanza ni de cómo se lee.
"""

import json
from pathlib import Path

from managents import agentes, lanzador, sesiones, vivo
from managents.cuota import Cuota, Ventana
from managents.herramientas.base import Capacidades
from managents.idioma import t


class ClaudeCode:
    nombre = "claude-code"
    capacidades = Capacidades(
        reanudar=True, nombrar=True, listar_sesiones=True, uso=True, en_vivo=True, agente=True, cuota=True, borrar=True
    )
    modelos = tuple(agentes.MODELOS)

    def __init__(self, claude="claude", encargado=None):
        self.claude = claude
        self.encargado = encargado or agentes.Agentes(claude=claude)

    def entorno_de_sesion(self):
        return lanzador.entorno_de_sesion()

    def carpeta_de_sesiones(self, proyecto, configuracion):
        return sesiones.carpeta_de_sesiones(proyecto.ruta, configuracion.sesiones)

    def listar_sesiones(self, proyecto, configuracion):
        return sesiones.listar(self.carpeta_de_sesiones(proyecto, configuracion))

    def sesiones_de_agentes(self, proyecto, configuracion):
        """Las de sus worktrees: no se listan para reanudar, pero lo que gastan es del proyecto."""
        return [
            sesion
            for carpeta in sesiones.carpetas_de_worktrees(proyecto.ruta, configuracion.sesiones)
            for sesion in sesiones.listar(carpeta)
        ]

    def orden_de_sesion(self, proyecto, configuracion, resumen, hoy, reanudar=None, nueva=None, ajustes=None):
        return lanzador.orden_de_sesion(
            proyecto, configuracion, resumen, hoy, reanudar=reanudar, claude=self.claude, nueva=nueva, ajustes=ajustes
        )

    def orden_de_ficha(self, proyecto, configuracion, ajustes=None):
        return lanzador.orden_de_ficha(proyecto, configuracion, claude=self.claude, ajustes=ajustes)

    def orden_de_definir(self, proyecto, configuracion, resumen, hoy, nueva=None, ajustes=None):
        return lanzador.orden_de_definir(
            proyecto, configuracion, resumen, hoy, claude=self.claude, nueva=nueva, ajustes=ajustes
        )

    def preparar_ganchos(self, configuracion):
        return vivo.preparar(configuracion.cache)

    def listar_agentes(self, proyecto):
        return self.encargado.listar(proyecto)

    def lanzar_agente(self, proyecto, configuracion, tarea, modelo=None):
        return self.encargado.lanzar(proyecto, configuracion, tarea, modelo=modelo)

    def parar_agente(self, proyecto, identificador):
        return self.encargado.parar(proyecto, identificador)

    def registro_de_agente(self, configuracion, sesion):
        return self.encargado.registro(configuracion, sesion)

    def transcripcion_de_agente(self, configuracion, sesion):
        return self.encargado.transcripcion(configuracion, sesion)

    def borrar_sesion(self, proyecto, configuracion, sesion):
        """La conversación, en la carpeta del proyecto o en la de un worktree de sus agentes; la carpeta
        del worktree, si se queda vacía, también se va."""
        principal = self.carpeta_de_sesiones(proyecto, configuracion)
        raiz = Path(configuracion.sesiones).parent
        for carpeta in (principal, *sesiones.carpetas_de_worktrees(proyecto.ruta, configuracion.sesiones)):
            if sesiones.borrar(carpeta, sesion, raiz):
                if carpeta != principal and not any(carpeta.iterdir()):
                    carpeta.rmdir()
                return True
        return False

    def borrar_agente(self, proyecto, identificador, rama):
        return self.encargado.borrar(proyecto, identificador, rama)

    def orden_de_adjuntar(self, identificador):
        return agentes.orden_de_adjuntar(identificador, claude=self.claude)

    def opciones_de_modelo(self, configuracion):
        return agentes.opciones_de_modelo(configuracion)

    def cuota(self, configuracion, ahora):
        """Lo último que vio la línea de estado de una sesión abierta desde el panel."""
        sin_datos = Cuota(
            None, None, None,
            t("Hace falta una suscripción Pro o Max y una sesión abierta desde el panel que ya haya respondido."),
        )
        try:
            datos = json.loads(vivo.fichero_de_cuota(configuracion.cache).read_text(encoding="utf-8"))
            return Cuota(_ventana(datos["five_hour"]), _ventana(datos["seven_day"]), float(datos["t"]), None)
        except (OSError, ValueError, KeyError, TypeError):
            return sin_datos


def _ventana(dato):
    if dato is None:
        return None
    return Ventana(float(dato["used_percentage"]), float(dato["resets_at"]))
