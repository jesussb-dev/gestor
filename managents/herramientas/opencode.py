"""OpenCode como segunda herramienta del panel: abrir, continuar la última y reanudar una sesión, su
lista con el uso de cada una (leída de su base), «En vivo» con un plugin y el agente autónomo
(`opencode_agentes`).

Lo que sabemos de ella está en `docs/herramientas/opencode.md` (comprobado con 1.19.6).
"""

import json
from pathlib import Path

from managents import sesiones, vivo
from managents.config import Configuracion
from managents.herramientas import opencode_base
from managents.herramientas.base import Capacidades, FalloDeHerramienta
from managents.herramientas.opencode_agentes import AgentesDeOpenCode
from managents.idioma import marca, t

GANCHO = Path(__file__).with_name("opencode_vivo.js")  # el plugin de «En vivo»
PLUGINS = [GANCHO.as_uri()]  # lo que carga cada sesión del panel, y lo que se precalienta

# Lo que dice el plugin al frenar un mensaje que iba a otro modelo; él rellena los huecos.
FRENO = marca(
    "ManAgents: no se ha enviado. Iba a {modelo} y el panel pidió {pedido}. Si lo quieres así, envíalo otra vez."
)


class OpenCode:
    nombre = "opencode"
    capacidades = Capacidades(
        reanudar=True, nombrar=False, listar_sesiones=True, uso=True, en_vivo=True, agente=True,
        continuar_ultima=True, borrar=True,
    )
    modelos = ()  # el agente usa el modelo de OpenCode que se detectó, sin elegir otro

    def __init__(self, modelo, ejecutable="opencode", datos=None, agentes=None, encargado=None):
        self.modelo = modelo
        self.ejecutable = ejecutable
        self.datos = Path(datos) if datos is not None else Configuracion.opencode  # la carpeta de su base
        # `agentes`: dónde se apunta lo de sus agentes autónomos, en los datos de ManAgents. Sin ella no
        # tiene ninguno ni lanza ninguno.
        self.encargado = encargado or AgentesDeOpenCode(agentes, opencode=ejecutable, datos=self.datos)

    def preparar_ganchos(self, configuracion):
        """(ajustes, avisos) de «En vivo»: OpenCode no lleva ajustes, solo el fichero de avisos."""
        return None, vivo.preparar_avisos(configuracion.cache)

    def listar_sesiones(self, proyecto, configuracion):
        """Las de la carpeta del proyecto que se pueden reanudar, de la más reciente a la más antigua."""
        return [s for s in opencode_base.sesiones_de(self.datos, proyecto.ruta) if sesiones.es_id_de_opencode(s.id)]

    def sesiones_de_agentes(self, proyecto, configuracion):
        """Las de los worktrees de sus agentes: no se listan para reanudar, pero lo que gastan es del proyecto."""
        raiz = Path(proyecto.ruta) / ".claude" / "worktrees"
        return [sesion for carpeta in opencode_base.carpetas_bajo(self.datos, raiz) for sesion in opencode_base.sesiones_de(self.datos, carpeta)]

    def orden_de_sesion(self, proyecto, configuracion, resumen, hoy, continuar=False, avisos=None, reanudar=None):
        """Orden de OpenCode: el resumen de arranque va por `instructions` de una configuración que
        solo vive en esa sesión (`OPENCODE_CONFIG_CONTENT`), sin escribir nada en el proyecto, y el
        modelo se fija con `-m`. `reanudar` retoma esa sesión; si no, `continuar`, la última de la
        carpeta. Con `avisos`, la sesión carga el plugin de «En vivo», que apunta ahí y corta el
        primer mensaje que vaya a ir a otro modelo."""
        if reanudar is not None and not sesiones.es_id_de_opencode(reanudar):
            raise ValueError(f"identificador de sesión de OpenCode no válido: {reanudar!r}")
        ajustes = {"instructions": [str(resumen)]}
        entorno = []
        if avisos is not None:
            ajustes["plugin"] = list(PLUGINS)
            entorno += [f"MANAGENTS_AVISOS={avisos}", f"MANAGENTS_MODELO={self.modelo}", f"MANAGENTS_FRENO={t(FRENO)}"]
        contenido = json.dumps(ajustes, ensure_ascii=False)
        orden = ["env", f"OPENCODE_CONFIG_CONTENT={contenido}", *entorno, self.ejecutable, "-m", self.modelo]
        if reanudar is not None:
            return [*orden, "-s", reanudar]
        return [*orden, "--continue"] if continuar else orden

    def orden_de_precalentar(self):
        """Deja instalado lo que necesitan los plugins de las sesiones del panel, sin abrir la interfaz
        ni hablar con ningún modelo: la primera carga de un plugin instala `@opencode-ai/plugin` en la
        carpeta de configuración de OpenCode y tarda unos 3 minutos (`managents/precalentar.py`)."""
        contenido = json.dumps({"plugin": PLUGINS}, ensure_ascii=False)
        return ["env", f"OPENCODE_CONFIG_CONTENT={contenido}", self.ejecutable, "debug", "config"]

    def uso_5h(self, ahora):
        """Lo usado en las últimas 5 horas, de todas las carpetas, o None si no se puede saber: los
        tokens en diez tramos de media hora, su suma y los dólares.

        OpenCode no tiene ventana de cuota propia: no hay un límite que llenar, así que el panel
        enseña cuándo se usó y cuánto, leído de su base."""
        return opencode_base.uso_desde(self.datos, ahora - 5 * 3600, ahora, 10)

    # ---------- El agente autónomo ----------

    def listar_agentes(self, proyecto):
        return self.encargado.listar(proyecto)

    def lanzar_agente(self, proyecto, configuracion, tarea, modelo=None):
        if modelo is not None:
            raise FalloDeHerramienta(t("El agente de OpenCode usa el modelo que se detectó; no se elige otro."))
        return self.encargado.lanzar(proyecto, configuracion, tarea, self.modelo)

    def parar_agente(self, proyecto, identificador):
        return self.encargado.parar(proyecto, identificador)

    def registro_de_agente(self, configuracion, sesion):
        return self.encargado.registro(sesion)

    def transcripcion_de_agente(self, configuracion, sesion):
        return self.encargado.transcripcion(sesion)

    def borrar_agente(self, proyecto, identificador, rama):
        return self.encargado.borrar(proyecto, identificador, rama)

    def borrar_sesion(self, proyecto, configuracion, sesion):
        return self.encargado.borrar_sesion(proyecto, sesion)

    def orden_de_adjuntar(self, identificador):
        return self.encargado.orden_de_adjuntar(identificador)

    def opciones_de_modelo(self, configuracion):
        """Una sola: el modelo con el que se detectó OpenCode."""
        return [{"id": None, "nombre": self.modelo, "nota": t("El modelo de OpenCode con el que arrancó ManAgents"), "defecto": True}]
