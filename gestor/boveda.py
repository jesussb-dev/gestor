"""Lee y escribe las notas de un proyecto en la bóveda y construye su resumen de arranque."""

import os
import re
from dataclasses import dataclass
from pathlib import Path

TOPE_RESUMEN = 7000
TOPE_LECCIONES = 9000
LECCIONES_SIEMPRE = "proceso"
TAREAS_EN_RESUMEN = 5

_CASILLA = re.compile(r"^(\s*[-*] \[)([ xX])(\] )(.*)$")
_AUTO = re.compile(r"(^|\s)#auto\b")
_REVISAR = re.compile(r"(^|\s)#revisar\b")
_ITEM = re.compile(r"^\s*[-*]\s+")
_SEGUIR_POR = re.compile(r"^\s*[-*]\s+Seguir por:\s*(.*)$", re.IGNORECASE)


class TareaNoEncontrada(Exception):
    """La tarea que se quiere marcar ya no está en el fichero."""


@dataclass
class Tarea:
    linea: int
    ambito: str
    texto: str
    hecha: bool
    auto: bool  # la puede tomar el agente autónomo
    revisar: bool = False  # el agente la dejó hecha en su rama, pendiente de que alguien la revise


@dataclass
class Entrada:
    titulo: str
    cuerpo: str


def leer(ruta):
    """Texto de una nota, o cadena vacía si no existe."""
    try:
        return Path(ruta).read_text(encoding="utf-8")
    except (FileNotFoundError, NotADirectoryError):
        return ""


def _escribir(ruta, texto):
    ruta = Path(ruta)
    temporal = ruta.with_name(f".{ruta.name}.tmp")
    temporal.write_text(texto, encoding="utf-8")
    os.replace(temporal, ruta)


def leer_cabecera(texto):
    """Separa la cabecera `clave: valor` del cuerpo. Devuelve (cabecera, cuerpo)."""
    if not texto.startswith("---\n"):
        return {}, texto
    fin = texto.find("\n---", 3)
    if fin == -1:
        return {}, texto
    cabecera = {}
    for linea in texto[4:fin].splitlines():
        clave, separador, valor = linea.partition(":")
        if separador and clave.strip():
            cabecera[clave.strip()] = valor.strip().strip("\"'")
    cuerpo = texto[fin + 1 :].partition("\n")[2]
    return cabecera, cuerpo.lstrip("\n")


def _fuera_de_comentarios(lineas):
    """Pares (índice, línea) de las líneas que no están dentro de un comentario HTML."""
    dentro = False
    for indice, linea in enumerate(lineas):
        if dentro:
            dentro = "-->" not in linea
            continue
        if "<!--" in linea:
            dentro = "-->" not in linea.split("<!--", 1)[1]
            continue
        yield indice, linea


def leer_tareas(texto):
    tareas = []
    ambito = ""
    for indice, linea in _fuera_de_comentarios(texto.splitlines()):
        if linea.startswith("## "):
            ambito = linea[3:].strip()
            continue
        casilla = _CASILLA.match(linea)
        if casilla:
            contenido = casilla.group(4).strip()
            tareas.append(
                Tarea(
                    linea=indice,
                    ambito=ambito,
                    texto=contenido,
                    hecha=casilla.group(2) != " ",
                    auto=bool(_AUTO.search(contenido)),
                    revisar=bool(_REVISAR.search(contenido)),
                )
            )
    return tareas


def marcar_tarea(ruta, linea, texto, hecha):
    """Marca o desmarca la casilla de una tarea.

    La tarea se identifica por su línea y su texto. Si el fichero cambió y la línea ya no
    coincide, se busca por el texto; si no aparece una sola vez, no se escribe nada.
    """
    lineas = leer(ruta).splitlines(keepends=True)

    def es_la_tarea(indice):
        casilla = _CASILLA.match(lineas[indice].rstrip("\n"))
        return bool(casilla) and casilla.group(4).strip() == texto

    if not (0 <= linea < len(lineas) and es_la_tarea(linea)):
        candidatas = [
            indice
            for indice, _ in _fuera_de_comentarios([l.rstrip("\n") for l in lineas])
            if es_la_tarea(indice)
        ]
        if len(candidatas) != 1:
            raise TareaNoEncontrada(texto)
        linea = candidatas[0]

    sin_salto = lineas[linea].rstrip("\n")
    salto = lineas[linea][len(sin_salto) :]
    casilla = _CASILLA.match(sin_salto)
    marca = "x" if hecha else " "
    lineas[linea] = f"{casilla.group(1)}{marca}{casilla.group(3)}{casilla.group(4)}{salto}"
    _escribir(ruta, "".join(lineas))


def archivar_hechas(carpeta, fecha):
    """Pasa las tareas marcadas de `Tareas.md` al principio de `Tareas-hechas.md`.

    Devuelve cuántas ha movido.
    """
    carpeta = Path(carpeta)
    ruta_tareas = carpeta / "Tareas.md"
    texto = leer(ruta_tareas)
    hechas = [t for t in leer_tareas(texto) if t.hecha]
    if not hechas:
        return 0

    lineas = texto.splitlines(keepends=True)
    for tarea in reversed(hechas):
        del lineas[tarea.linea]

    ruta_hechas = carpeta / "Tareas-hechas.md"
    archivo = leer(ruta_hechas) or f"# Tareas hechas — {carpeta.name}\n\n"
    if not archivo.endswith("\n"):
        archivo += "\n"
    lineas_archivo = archivo.splitlines(keepends=True)
    destino = next(
        (
            indice
            for indice, linea in _fuera_de_comentarios([l.rstrip("\n") for l in lineas_archivo])
            if linea.startswith("- ")
        ),
        len(lineas_archivo),
    )
    lineas_archivo[destino:destino] = [f"- {fecha} · {t.texto}\n" for t in hechas]

    _escribir(ruta_hechas, "".join(lineas_archivo))
    _escribir(ruta_tareas, "".join(lineas))
    return len(hechas)


def leer_bitacora(texto, limite=None):
    """Entradas de la bitácora en el orden del fichero (la más reciente, primero)."""
    entradas = []
    for _, linea in _fuera_de_comentarios(texto.splitlines()):
        if linea.startswith("## "):
            if limite is not None and len(entradas) == limite:
                break
            entradas.append(Entrada(titulo=linea[3:].strip(), cuerpo=""))
        elif entradas:
            entradas[-1].cuerpo += linea + "\n"
    for entrada in entradas:
        entrada.cuerpo = entrada.cuerpo.strip("\n")
    return entradas


def seguir_por(cuerpo):
    """Paso siguiente que dejó apuntado una entrada de la bitácora, o cadena vacía."""
    lineas = cuerpo.splitlines()
    for indice, linea in enumerate(lineas):
        hallado = _SEGUIR_POR.match(linea)
        if not hallado:
            continue
        partes = [hallado.group(1)]
        for siguiente in lineas[indice + 1 :]:
            if not siguiente.strip() or _ITEM.match(siguiente):
                break
            partes.append(siguiente)
        return " ".join(parte.strip() for parte in partes if parte.strip())
    return ""


def herramientas_de(ficha):
    """Herramientas que declara la cabecera de una ficha: `herramientas: [java-maven, postgresql]`."""
    cabecera, _ = leer_cabecera(ficha)
    crudo = cabecera.get("herramientas", "").strip("[]")
    return [h.strip().strip("\"'").lower() for h in crudo.split(",") if h.strip()]


def _lecciones_de_un_fichero(texto):
    """La regla de cada lección (lo que va antes del « — por qué »); el porqué se queda en el fichero."""
    lineas = [linea for _, linea in _fuera_de_comentarios(texto.splitlines()) if linea.startswith("- ")]
    return [linea.split(" — ")[0].rstrip() for linea in lineas]


def lecciones_de(raiz, carpeta, tope=TOPE_LECCIONES):
    """Lecciones de `Agente/Lecciones/` que tocan al proyecto: las de proceso y las de sus herramientas.

    Las herramientas salen de `herramientas:` en la cabecera de la ficha; cada una es el nombre de un
    fichero de la carpeta, sin la extensión y en minúsculas. Nunca pasa de `tope` caracteres: lo que
    no cabe se deja dicho, con su fichero, para que se lea a mano.
    """
    carpeta_de_lecciones = Path(raiz) / "Agente" / "Lecciones"
    if not carpeta_de_lecciones.is_dir():
        return ""
    ficheros = {ruta.stem.lower(): ruta for ruta in sorted(carpeta_de_lecciones.glob("*.md"))}
    nombres = [LECCIONES_SIEMPRE, *herramientas_de(leer(Path(carpeta) / "Ficha.md"))]
    partes, omitidas, usado = [], [], 0
    for nombre in dict.fromkeys(nombres):
        ruta = ficheros.get(nombre)
        if ruta is None:
            continue
        lineas = _lecciones_de_un_fichero(leer(ruta))
        if not lineas:
            continue
        bloque = f"### {ruta.stem}\n\n" + "\n".join(lineas) + "\n"
        if usado + len(bloque) > tope:
            omitidas.append(ruta)
            continue
        partes.append(bloque)
        usado += len(bloque)
    if not partes and not omitidas:
        return ""
    texto = "## Lecciones de otras sesiones\n\nPara el proceso y para las herramientas de este proyecto.\n\n"
    texto += "\n".join(partes)
    if omitidas:
        texto += "\nNo caben aquí, léelas antes de tocar esa herramienta: " + ", ".join(f"`{r}`" for r in omitidas) + "\n"
    return texto


def construir_resumen(nombre, carpeta, reglas, tope=TOPE_RESUMEN, lecciones=""):
    """Texto con el que arranca una sesión: ficha, tareas abiertas, última entrada y reglas.

    Nunca pasa de `tope` caracteres: si no cabe, lo que se recorta es la ficha. Las `lecciones`
    van aparte, detrás, con su propio tope (`lecciones_de`), y no restan sitio a la ficha.
    """
    carpeta = Path(carpeta)
    _, ficha = leer_cabecera(leer(carpeta / "Ficha.md"))
    abiertas = [t for t in leer_tareas(leer(carpeta / "Tareas.md")) if not t.hecha]
    entradas = leer_bitacora(leer(carpeta / "Bitacora.md"), 1)

    entrada = (
        f"Resumen de arranque de {nombre}, sacado de la bóveda (`{carpeta}`). "
        "Ya está cargado: no vuelvas a leer estas notas.\n"
    )

    if abiertas:
        primeras = abiertas[:TAREAS_EN_RESUMEN]
        cuantas = (
            f"{len(primeras)} de {len(abiertas)}; el resto, en `Tareas.md`"
            if len(abiertas) > len(primeras)
            else str(len(abiertas))
        )
        tareas = f"## Tareas abiertas ({cuantas})\n\n" + "".join(f"- [ ] {t.texto}\n" for t in primeras)
    else:
        tareas = "## Tareas abiertas\n\nNinguna.\n"

    partes_fijas = [tareas]
    if entradas:
        partes_fijas.append(
            f"## Última entrada de la bitácora\n\n### {entradas[0].titulo}\n\n{entradas[0].cuerpo}\n"
        )
    partes_fijas.append(reglas.strip("\n") + "\n")

    ficha = ficha.strip("\n") + "\n"
    ocupado = len(entrada) + sum(len(p) for p in partes_fijas) + len(partes_fijas) + 1
    hueco = tope - ocupado
    if len(ficha) > hueco:
        aviso = f"\n\n[Ficha recortada: entera, en `{carpeta / 'Ficha.md'}`]\n"
        ficha = ficha[: max(0, hueco - len(aviso))].rstrip() + aviso

    resumen = "\n".join([entrada, ficha, *partes_fijas])[:tope]
    return resumen.rstrip("\n") + "\n\n" + lecciones if lecciones else resumen
