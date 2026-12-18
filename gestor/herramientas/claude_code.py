"""Claude Code como herramienta del panel.

Es el código que ya había (`lanzador`, `sesiones`, `vivo`, `agentes`) detrás de la interfaz de
`herramientas.base`: no cambia nada de cómo se lanza ni de cómo se lee.
"""

from gestor import agentes, lanzador, sesiones, vivo
from gestor.herramientas.base import Capacidades


class ClaudeCode:
    nombre = "claude-code"
    capacidades = Capacidades(
        reanudar=True, nombrar=True, listar_sesiones=True, uso=True, en_vivo=True, agente=True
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

    def orden_de_sesion(self, proyecto, configuracion, resumen, hoy, reanudar=None, nueva=None, ajustes=None):
        return lanzador.orden_de_sesion(
            proyecto, configuracion, resumen, hoy, reanudar=reanudar, claude=self.claude, nueva=nueva, ajustes=ajustes
        )

    def orden_de_ficha(self, proyecto, configuracion, ajustes=None):
        return lanzador.orden_de_ficha(proyecto, configuracion, claude=self.claude, ajustes=ajustes)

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

    def orden_de_adjuntar(self, identificador):
        return agentes.orden_de_adjuntar(identificador, claude=self.claude)

    def opciones_de_modelo(self, configuracion):
        return agentes.opciones_de_modelo(configuracion)
