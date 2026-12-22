"""Baja de un proyecto: su carpeta y sus notas van a la papelera del sistema y se quita de `Inicio.md`.

La papelera es la de freedesktop.org, la que enseñan Dolphin y Nautilus: lo borrado en `files/` y, en `info/`,
de dónde salió. Se mueve con un cambio de nombre: o va entero o no va, y si algo falla a medias se devuelve.
"""

import os
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from managents import boveda, config, servicios
from managents.idioma import t

ESPERA_DE_GIT = 10


class NoSePuede(Exception):
    """No se ha borrado nada, salvo que el mensaje diga otra cosa. `codigo` es el de la respuesta HTTP."""

    def __init__(self, codigo, mensaje):
        super().__init__(mensaje)
        self.codigo = codigo


def _igual(nombre):
    """Una tilde se puede guardar de dos formas y se escriben igual."""
    return unicodedata.normalize("NFC", nombre).strip()


def _que_hay(proyecto):
    """Lo que se movería: la carpeta, si existe, y las notas, si tiene."""
    return [ruta for ruta in (proyecto.ruta if proyecto.existe else None, proyecto.notas) if ruta]


def impedimentos(configuracion, proyecto):
    """Por qué no se puede borrar, por lo que hay en el disco. La ruta sale de la ficha, que se escribe a
    mano: solo vale una carpeta de dentro de la de proyectos que no lleve nada más que el proyecto."""
    lista = []
    if proyecto.existe:
        real, raiz = proyecto.ruta.resolve(), configuracion.proyectos.resolve()
        necesarias = [getattr(configuracion, clave) for clave in config._RUTAS]
        if proyecto.ruta.is_symlink():
            lista.append(t("{ruta} es un enlace a otra carpeta: bórralo a mano.", ruta=proyecto.ruta))
        elif raiz not in real.parents:
            lista.append(t("{ruta} no está dentro de {carpeta}: bórrala a mano.", ruta=proyecto.ruta, carpeta=configuracion.proyectos))
        elif Path(__file__).resolve().is_relative_to(real):
            lista.append(t("Es el ManAgents que está en marcha: no se puede borrar a sí mismo."))
        else:
            for necesaria in necesarias:
                if necesaria.resolve().is_relative_to(real):
                    lista.append(t("Dentro está {ruta}, que ManAgents necesita.", ruta=necesaria))
            for otro in config.descubrir(configuracion):
                if otro.nombre != proyecto.nombre and otro.ruta.resolve().is_relative_to(real):
                    lista.append(t("Su carpeta es también la de «{otro}», o la contiene.", otro=otro.nombre))
    try:
        disco = _disco(configuracion.papelera)
        if any(os.lstat(ruta).st_dev != disco for ruta in _que_hay(proyecto)):
            lista.append(t("La papelera ({papelera}) está en otro disco.", papelera=configuracion.papelera))
    except OSError as error:
        lista.append(t("No se puede usar la papelera: {error}", error=error))
    return lista


def _disco(ruta):
    """El de la ruta o, si aún no existe, el de la primera carpeta de encima que sí."""
    ruta = Path(os.path.abspath(ruta))
    return next(carpeta for carpeta in (ruta, *ruta.parents) if carpeta.exists()).stat().st_dev


def avisos(proyecto, ejecutar=servicios.ejecutar):
    """Lo que se perdería de vista al borrar la carpeta. No impide nada: se puede restaurar."""
    if not proyecto.existe:
        return []
    if not (proyecto.ruta / ".git").exists():
        return [t("La carpeta no tiene git: no hay otra copia de lo que hay en ella.")]

    def git(*orden):
        try:
            resultado = ejecutar(["git", *orden], proyecto.ruta, ESPERA_DE_GIT)
        except OSError:
            return None
        return resultado.salida if resultado.codigo == 0 else None

    cambios, remotos = git("status", "--porcelain"), git("remote")
    sin_subir = git("rev-list", "--count", "--branches", "--not", "--remotes")
    worktrees = git("worktree", "list", "--porcelain")
    if None in (cambios, remotos, sin_subir, worktrees):
        return [t("Git no ha contestado: no se sabe si hay cambios sin guardar.")]
    lista = []
    if cambios.strip():
        lista.append(t("Ficheros con cambios sin commit: {n}.", n=len(cambios.splitlines())))
    if not remotos.strip():
        lista.append(t("El repo no tiene remoto: no hay otra copia de él."))
    elif int(sin_subir):
        lista.append(t("Commits sin subir: {n}.", n=int(sin_subir)))
    otros = sum(linea.startswith("worktree ") for linea in worktrees.splitlines()) - 1
    if otros > 0:
        lista.append(t("Otros worktrees del repo: {n}. Los que estén fuera de la carpeta dejarán de funcionar.", n=otros))
    return lista


def borrar(configuracion, proyecto, confirmacion):
    """Mueve el proyecto a la papelera y devuelve dónde ha quedado cada cosa. Si algo falla, lo devuelve."""
    if _igual(confirmacion) != _igual(proyecto.nombre):
        raise NoSePuede(400, t("Ese no es el nombre del proyecto: no se ha borrado nada."))
    motivos = impedimentos(configuracion, proyecto)
    if motivos:
        raise NoSePuede(409, " ".join(motivos))
    movidas = []
    try:
        for ruta in _que_hay(proyecto):
            movidas.append(_a_la_papelera(configuracion.papelera, ruta))
        _desenlazar(configuracion.boveda / "Inicio.md", proyecto.nombre)
    except (OSError, ValueError) as error:  # ValueError: `Inicio.md` no es UTF-8
        perdidas = [str(destino) for origen, destino, info in reversed(movidas) if not _devolver(origen, destino, info)]
        if perdidas:
            raise NoSePuede(
                500, t("El borrado se quedó a medias ({error}). En la papelera: {rutas}", error=error, rutas=", ".join(perdidas))
            ) from error
        raise NoSePuede(500, t("No se pudo borrar el proyecto y todo sigue en su sitio: {error}", error=error)) from error
    return [str(destino) for _, destino, _ in movidas]


def _a_la_papelera(papelera, ruta):
    """Devuelve (de dónde salió, dónde está, su `.trashinfo`)."""
    origen = ruta.parent.resolve() / ruta.name
    ficheros, fichas = papelera / "files", papelera / "info"
    for carpeta in (ficheros, fichas):
        carpeta.mkdir(mode=0o700, parents=True, exist_ok=True)
    ficha = (
        f"[Trash Info]\nPath={quote(os.fsencode(origen))}\nDeletionDate={datetime.now().isoformat(timespec='seconds')}\n"
    )
    vez = 1
    while True:
        nombre = ruta.name if vez == 1 else f"{ruta.name}.{vez}"
        destino, info = ficheros / nombre, fichas / f"{nombre}.trashinfo"
        vez += 1
        # `rename` sustituye sin avisar una carpeta vacía: hay que mirar también el destino.
        if os.path.lexists(destino):
            continue
        try:
            with info.open("x", encoding="utf-8") as fichero:  # reserva el nombre: falla si otro lo tiene
                fichero.write(ficha)
        except FileExistsError:
            continue
        break
    try:
        os.rename(origen, destino)
    except OSError:
        info.unlink(missing_ok=True)
        raise
    return origen, destino, info


def _devolver(origen, destino, info):
    try:
        os.rename(destino, origen)
        info.unlink(missing_ok=True)
    except OSError:
        return False
    return True


def _desenlazar(inicio, nombre):
    """Quita de la lista de `Inicio.md` la línea del proyecto. El resto queda igual."""
    lineas = boveda.leer(inicio).splitlines(keepends=True)
    quedan = [linea for linea in lineas if not linea.startswith(f"- [[Proyectos/{nombre}/")]
    if len(quedan) != len(lineas):
        boveda._escribir(inicio, "".join(quedan))
