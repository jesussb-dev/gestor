"""Compone la orden de `claude` para un proyecto y la abre en una terminal."""

import os
import subprocess
import threading
from pathlib import Path

from managents import boveda, sesiones
from managents.idioma import largo, t

# Lo que Claude Code deja en el entorno de lo que lanza para reconocerlo como cosa suya. Si
# ManAgents se arrancó desde una sesión de Claude Code, las que abre el panel no deben heredarlo:
# con `CLAUDE_CODE_CHILD_SESSION`, por ejemplo, no guardarían su transcripción.
MARCAS_DE_SESION = frozenset(
    {
        "AI_AGENT",
        "CLAUDECODE",
        "CLAUDE_CODE_CHILD_SESSION",
        "CLAUDE_CODE_ENTRYPOINT",
        "CLAUDE_CODE_EXECPATH",
        "CLAUDE_CODE_MESSAGING_SOCKET",
        "CLAUDE_CODE_MESSAGING_TOKEN",
        "CLAUDE_CODE_SESSION_ATTENDED",
        "CLAUDE_CODE_SESSION_ID",
        "CLAUDE_PID",
    }
)


def entorno_de_sesion(entorno=None):
    """El entorno de ManAgents sin las marcas de la sesión de Claude Code desde la que se arrancó."""
    entorno = os.environ if entorno is None else entorno
    return {clave: valor for clave, valor in entorno.items() if clave not in MARCAS_DE_SESION}


def orden_de_sesion(
    proyecto, configuracion, resumen, hoy, reanudar=None, claude="claude", nueva=None, ajustes=None
):
    """Orden de `claude` para abrir una sesión nueva del proyecto o reanudar una.

    Con `nueva`, la sesión nace con ese identificador: quien la abre sabe cuál es desde el principio.
    Con `ajustes`, lleva además ese fichero de ajustes, solo para ella (los ganchos de «En vivo»).
    """
    for identificador in (reanudar, nueva):
        if identificador is not None and not sesiones.es_id(identificador):
            raise ValueError(f"No es un identificador de sesión: {identificador!r}")
    if reanudar is not None and nueva is not None:
        raise ValueError("Una sesión se reanuda o se estrena, no las dos cosas.")
    orden = [claude, "--add-dir", str(configuracion.boveda), "--append-system-prompt-file", str(resumen)]
    if ajustes is not None:
        orden += ["--settings", str(ajustes)]
    if reanudar is not None:
        return [*orden, "--resume", reanudar]
    if nueva is not None:
        orden += ["--session-id", nueva]
    return [*orden, "-n", f"{proyecto.nombre} · {hoy}"]


def orden_de_ficha(proyecto, configuracion, claude="claude", ajustes=None):
    """Orden de `claude` para una sesión que redacta la ficha de un proyecto que no la tiene."""
    encargo = largo(
        "encargo-de-ficha",
        boveda=configuracion.boveda,
        notas=configuracion.boveda / "Proyectos" / proyecto.nombre,
        plantillas=configuracion.boveda / "Plantillas",
        nombre=proyecto.nombre,
        ruta=proyecto.ruta,
    )
    de_ajustes = ["--settings", str(ajustes)] if ajustes is not None else []
    return [claude, "--add-dir", str(configuracion.boveda), *de_ajustes, "-n", t("Ficha · {proyecto}", proyecto=proyecto.nombre), encargo]


def orden_de_definir(proyecto, configuracion, resumen, hoy, claude="claude", nueva=None, ajustes=None):
    """Una sesión nueva como las demás, que empieza preguntando para completar las notas del proyecto."""
    orden = orden_de_sesion(proyecto, configuracion, resumen, hoy, claude=claude, nueva=nueva, ajustes=ajustes)
    return [*orden, largo("encargo-de-definir", notas=proyecto.notas)]


def orden_de_terminal(configuracion, directorio, orden):
    return [parte.replace("{dir}", str(directorio)) for parte in configuracion.terminal] + list(orden)


def guardar_resumen(proyecto, configuracion):
    """Escribe el resumen de arranque del proyecto y devuelve su ruta."""
    reglas = boveda.leer(configuracion.boveda / "Agente" / "Reglas.md")
    lecciones = boveda.lecciones_de(configuracion.boveda)
    texto = boveda.construir_resumen(proyecto.nombre, proyecto.notas, reglas, configuracion.tope_resumen, lecciones)
    ruta = Path(configuracion.cache) / "resumen" / f"{proyecto.nombre}.md"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(texto, encoding="utf-8")
    return ruta


def lanzar(configuracion, directorio, orden, abrir=subprocess.Popen):
    """Abre la terminal con la orden y vuelve sin esperar a que termine."""
    proceso = abrir(
        orden_de_terminal(configuracion, directorio, orden),
        cwd=str(directorio),
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    # Alguien tiene que recoger el proceso cuando se cierre la terminal, o queda como zombi.
    threading.Thread(target=proceso.wait, daemon=True).start()
    return proceso
