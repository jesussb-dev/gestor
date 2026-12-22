"""Alta de un proyecto nuevo: su carpeta con git y sus notas en la bóveda."""

import re
import shutil
import unicodedata

from gestor import boveda, servicios

NOMBRE_MAXIMO = 60
RESUMEN_MAXIMO = 200
TAREA_MAXIMA = 300
ESPERA_DE_GIT = 20
# El nombre es a la vez una carpeta, un enlace de Obsidian y parte de una orden.
_NOMBRE = re.compile(r"[^\W_][\w .-]*")
_ENLACE = re.compile(r"- \[\[Proyectos/")

FICHA = """---
proyecto: {nombre}
resumen: {resumen}
ruta: {ruta}
estado: activo
actualizada: {hoy}
---

# {nombre}

## Qué es

{resumen}

## Estado ({hoy})

- Recién creado desde el Gestor: el repo solo tiene el README. Rama de trabajo: `main`.

## Cómo arrancarlo

Todavía no hay nada que arrancar.

## Dónde mirar

`Mapa.md` de esta carpeta dirá en qué fichero está cada cosa.
"""

TAREAS = """# Tareas — {nombre}

<!-- Solo tareas abiertas, una línea por tarea: `- [ ] texto`.
     Añade `#auto` al final si la puede tomar el agente autónomo.
     Las hechas pasan a Tareas-hechas.md. -->

## Desarrollo
"""

BITACORA = """# Bitácora — {nombre}

## {hoy} · Alta del proyecto

- Hecho: creado desde el Gestor, con su README y un primer commit
- Seguir por: {seguir}
- Rama y commit: `main`
"""

MAPA = """# Mapa — {nombre}

<!-- Dónde está cada cosa del repo y qué parte leer. Una línea por tema: tema → ruta · parte.
     No entra en el resumen de arranque: se consulta con una búsqueda de texto. -->

## Proceso y estado

## Código

## Arranque y operación
"""


class NoSePuede(Exception):
    """No se ha creado nada. `codigo` es el de la respuesta HTTP."""

    def __init__(self, codigo, mensaje):
        super().__init__(mensaje)
        self.codigo = codigo


def _nombre(texto):
    nombre = unicodedata.normalize("NFC", texto).strip()
    if not nombre:
        raise NoSePuede(400, "Escribe el nombre del proyecto.")
    if len(nombre) > NOMBRE_MAXIMO:
        raise NoSePuede(400, f"El nombre no puede pasar de {NOMBRE_MAXIMO} caracteres.")
    if not _NOMBRE.fullmatch(nombre):
        raise NoSePuede(
            400, "El nombre empieza por una letra o un número y solo lleva letras, números, espacios, puntos y guiones."
        )
    return nombre


def _una_linea(texto, maximo, que):
    """Los saltos de línea abrirían claves en la cabecera u otras tareas; un comentario, ocultaría las notas."""
    linea = " ".join(texto.split()).replace("<!--", "<! --")
    if len(linea) > maximo:
        raise NoSePuede(400, f"{que} no puede pasar de {maximo} caracteres.")
    return linea


def _repetido(carpeta, nombre):
    if not carpeta.is_dir():
        return None
    igual = unicodedata.normalize("NFC", nombre).casefold()
    return next((otra for otra in carpeta.iterdir() if unicodedata.normalize("NFC", otra.name).casefold() == igual), None)


def crear(configuracion, nombre, resumen, tarea, hoy, ejecutar=servicios.ejecutar):
    """Crea el proyecto y devuelve su nombre. Si algo falla, borra lo que haya creado y nada más."""
    nombre = _nombre(nombre)
    resumen = _una_linea(resumen, RESUMEN_MAXIMO, "Qué es")
    if not resumen:
        raise NoSePuede(400, "Di en una frase qué es el proyecto.")
    tarea = _una_linea(tarea, TAREA_MAXIMA, "La primera tarea")

    fichas = configuracion.boveda / "Proyectos"
    for carpeta in (configuracion.proyectos, fichas):
        repetido = _repetido(carpeta, nombre)
        if repetido:
            raise NoSePuede(409, f"Ya hay un proyecto con ese nombre: {repetido}")

    ruta, notas = configuracion.proyectos / nombre, fichas / nombre
    creadas = []
    try:
        for carpeta in (ruta, notas):
            carpeta.parent.mkdir(parents=True, exist_ok=True)
            carpeta.mkdir()  # falla si otra petición la acaba de crear: entonces no es nuestra
            creadas.append(carpeta)
        (ruta / "README.md").write_text(f"# {nombre}\n\n{resumen}\n", encoding="utf-8")
        _iniciar_git(ruta, ejecutar)
        _escribir_notas(notas, nombre, resumen, tarea, ruta, hoy)
        _enlazar(configuracion.boveda / "Inicio.md", nombre, resumen)
    except BaseException as error:
        for carpeta in creadas:
            shutil.rmtree(carpeta, ignore_errors=True)
        if isinstance(error, FileExistsError):
            raise NoSePuede(409, f"Ya hay un proyecto con ese nombre: {error.filename}") from error
        if isinstance(error, OSError):
            raise NoSePuede(500, f"No se pudo crear el proyecto: {error}") from error
        raise
    return nombre


def _iniciar_git(ruta, ejecutar):
    for orden in (
        ["git", "init", "-q", "-b", "main"],
        ["git", "var", "GIT_AUTHOR_IDENT"],  # falla si no hay con qué firmar el commit
        ["git", "add", "README.md"],
        ["git", "commit", "-q", "-m", "Primer commit"],
    ):
        try:
            resultado = ejecutar(orden, ruta, ESPERA_DE_GIT)
        except FileNotFoundError as error:
            raise NoSePuede(500, "Hace falta git para crear un proyecto y no está instalado.") from error
        if resultado.codigo != 0:
            if orden[1] == "var" and resultado.codigo is not None:
                raise NoSePuede(
                    500, "Git no sabe quién firma los commits. Configura user.name y user.email con «git config --global»."
                )
            motivo = resultado.error.strip() or "no ha respondido a tiempo"
            raise NoSePuede(500, f"No se pudo crear el proyecto. Git dice: {motivo}")


def _escribir_notas(notas, nombre, resumen, tarea, ruta, hoy):
    datos = {"nombre": nombre, "resumen": resumen, "ruta": ruta, "hoy": hoy}
    tareas = TAREAS.format(**datos) + (f"\n- [ ] {tarea}\n" if tarea else "")
    for fichero, texto in (
        ("Ficha.md", FICHA.format(**datos)),
        ("Tareas.md", tareas),
        ("Tareas-hechas.md", f"# Tareas hechas — {nombre}\n"),
        ("Bitacora.md", BITACORA.format(**datos, seguir=tarea or "definir el proyecto y sus primeras tareas")),
        ("Mapa.md", MAPA.format(**datos)),
    ):
        (notas / fichero).write_text(texto, encoding="utf-8")


def _enlazar(inicio, nombre, resumen):
    """Añade el proyecto a la lista de `Inicio.md`, detrás del último. Sin ese fichero no hace nada."""
    texto = boveda.leer(inicio)
    if not texto:
        return
    lineas = texto.splitlines(keepends=True)
    if not lineas[-1].endswith("\n"):
        lineas[-1] += "\n"
    enlaces = [indice for indice, linea in enumerate(lineas) if _ENLACE.match(linea)]
    lineas.insert(enlaces[-1] + 1 if enlaces else len(lineas), f"- [[Proyectos/{nombre}/Ficha|{nombre}]] — {resumen}\n")
    boveda._escribir(inicio, "".join(lineas))
