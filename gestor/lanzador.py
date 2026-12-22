"""Compone la orden de `claude` para un proyecto y la abre en una terminal."""

import os
import subprocess
import threading
from pathlib import Path

from gestor import boveda, sesiones

ENCARGO_DE_FICHA = """Da de alta este proyecto en mi bóveda de Obsidian ({boveda}).

1. Crea la carpeta `{notas}` y copia en ella `{plantillas}/Ficha.md` y `{plantillas}/Mapa.md`.
2. Rellena `Ficha.md` (5.000 caracteres como máximo) a partir del README, de `CLAUDE.md` si existe, \
de la estructura del repo y de `git log`. En la cabecera pon `proyecto: {nombre}` y `ruta: {ruta}`.
3. Rellena `Mapa.md` con punteros al repo (tema → ruta · parte que leer). No copies contenido.
4. Crea `Tareas.md`, `Tareas-hechas.md` y `Bitacora.md` con el mismo formato que los de otro \
proyecto de `{boveda}/Proyectos/`. Pregúntame qué tareas hay pendientes.
5. Añade el enlace a la ficha en `{boveda}/Inicio.md`.

No escribas en la bóveda secretos, credenciales ni datos personales. No modifiques este repo."""

ENCARGO_DE_DEFINIR = """Acabo de crear este proyecto desde el gestor. El repo solo tiene un README y sus notas en la \
bóveda ({notas}) están casi vacías. Ayúdame a definirlo:

1. Pregúntame, de una en una, lo que necesites saber: para quién es, qué problema resuelve, qué entra y qué \
no en la primera versión, y con qué se va a hacer. Si no lo tengo claro, propón tú algo concreto.
2. Cuando lo tengas, enséñame un resumen y espera a que te lo confirme.
3. Con mi confirmación, completa `Ficha.md` (5.000 caracteres como máximo; no cambies `proyecto` ni `ruta` en \
la cabecera), apunta en `Tareas.md` las primeras tareas, una línea cada una, y pon al día `README.md`.

No escribas código todavía. No escribas en la bóveda secretos, credenciales ni datos personales."""

# Lo que Claude Code deja en el entorno de lo que lanza para reconocerlo como cosa suya. Si el
# gestor se arrancó desde una sesión de Claude Code, las que abre el panel no deben heredarlo:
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
    """El entorno del gestor sin las marcas de la sesión de Claude Code desde la que se arrancó."""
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
    encargo = ENCARGO_DE_FICHA.format(
        boveda=configuracion.boveda,
        notas=configuracion.boveda / "Proyectos" / proyecto.nombre,
        plantillas=configuracion.boveda / "Plantillas",
        nombre=proyecto.nombre,
        ruta=proyecto.ruta,
    )
    de_ajustes = ["--settings", str(ajustes)] if ajustes is not None else []
    return [claude, "--add-dir", str(configuracion.boveda), *de_ajustes, "-n", f"Ficha · {proyecto.nombre}", encargo]


def orden_de_definir(proyecto, configuracion, resumen, hoy, claude="claude", nueva=None, ajustes=None):
    """Una sesión nueva como las demás, que empieza preguntando para completar las notas del proyecto."""
    orden = orden_de_sesion(proyecto, configuracion, resumen, hoy, claude=claude, nueva=nueva, ajustes=ajustes)
    return [*orden, ENCARGO_DE_DEFINIR.format(notas=proyecto.notas)]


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
