"""Lee y escribe las notas de un proyecto en la bóveda y construye su resumen de arranque."""

import os
import re
from dataclasses import dataclass
from pathlib import Path

from managents.idioma import en_todos, t

TOPE_RESUMEN = 7000
TOPE_LECCIONES = 4500
LECCIONES_SIEMPRE = "Proceso"
TAREAS_EN_RESUMEN = 5

_CASILLA = re.compile(r"^(\s*[-*] \[)([ xX])(\] )(.*)$")
_AUTO = re.compile(r"(^|\s)#auto\b")
_REVISAR = re.compile(r"(^|\s)#revisar\b")
_HECHA = re.compile(r"- (?:(\d{4}-\d{2}-\d{2}) · )?(.+)")  # como las escribe `archivar_hechas`
_ITEM = re.compile(r"^\s*[-*]\s+")
_SEGUIR_POR = re.compile(rf"^\s*[-*]\s+(?:{'|'.join(map(re.escape, en_todos('Seguir por')))}):\s*(.*)$", re.IGNORECASE)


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
class Hecha:
    fecha: str  # vacía si se apuntó a mano sin ella
    texto: str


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
    archivo = leer(ruta_hechas) or t("# Tareas hechas — {carpeta}\n\n", carpeta=carpeta.name)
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


def leer_hechas(texto):
    """Las tareas de `Tareas-hechas.md`, en el orden del fichero: la más reciente, primero."""
    encontradas = (_HECHA.match(linea) for _, linea in _fuera_de_comentarios(texto.splitlines()))
    return [Hecha(hecha.group(1) or "", hecha.group(2).strip()) for hecha in encontradas if hecha]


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


def anadir_a_bitacora(ruta, entrada):
    """Pone una entrada encima de la más reciente. Lo demás del fichero no cambia."""
    ruta = Path(ruta)
    texto = leer(ruta) or t("# Bitácora — {carpeta}\n", carpeta=ruta.parent.name)
    lineas = texto.splitlines(keepends=True)
    for indice, linea in _fuera_de_comentarios([l.rstrip("\n") for l in lineas]):
        if linea.startswith("## "):
            lineas.insert(indice, f"{entrada}\n\n")
            break
    else:
        lineas = [texto.rstrip("\n"), f"\n\n{entrada}\n"]
    _escribir(ruta, "".join(lineas))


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


def _reglas_de_lecciones(texto):
    """La regla de cada lección (lo que va antes del « — por qué »); el porqué se queda en el fichero."""
    lineas = [linea for _, linea in _fuera_de_comentarios(texto.splitlines()) if linea.startswith("- ")]
    return [linea.split(" — ")[0].rstrip() for linea in lineas]


def lecciones_de(raiz, tope=TOPE_LECCIONES):
    """Lecciones de proceso (`Agente/Lecciones/Proceso.md`): las que valen siempre y viajan en el resumen.

    Las de cada herramienta no van aquí: son skills (`Agente/Skills/`) que el agente invoca cuando las
    necesita. Solo viaja la regla de cada lección; nunca pasa de `tope` caracteres.
    """
    lineas = _reglas_de_lecciones(leer(Path(raiz) / "Agente" / "Lecciones" / f"{LECCIONES_SIEMPRE}.md"))
    if not lineas:
        return ""
    texto = t("## Lecciones de proceso\n\n") + "\n".join(lineas) + "\n"
    if len(texto) > tope:
        texto = texto[:tope].rsplit("\n", 1)[0] + t("\n\n[Recortadas: enteras en `Agente/Lecciones/Proceso.md`]\n")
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
        t(
            "Resumen de arranque de {nombre}, sacado de la bóveda (`{carpeta}`). Ya está cargado: no vuelvas a leer "
            "estas notas.\n", nombre=nombre, carpeta=carpeta)
    )

    if abiertas:
        primeras = abiertas[:TAREAS_EN_RESUMEN]
        cuantas = (
            t("{primeras} de {abiertas}; el resto, en `Tareas.md`", primeras=len(primeras), abiertas=len(abiertas))
            if len(abiertas) > len(primeras)
            else str(len(abiertas))
        )
        tareas = t("## Tareas abiertas ({cuantas})\n\n", cuantas=cuantas) + "".join(f"- [ ] {t.texto}\n" for t in primeras)
    else:
        tareas = t("## Tareas abiertas\n\nNinguna.\n")

    partes_fijas = [tareas]
    if entradas:
        partes_fijas.append(
            t("## Última entrada de la bitácora\n\n### {titulo}\n\n{cuerpo}\n", titulo=entradas[0].titulo, cuerpo=entradas[0].cuerpo)
        )
    partes_fijas.append(reglas.strip("\n") + "\n")

    ficha = ficha.strip("\n") + "\n"
    ocupado = len(entrada) + sum(len(p) for p in partes_fijas) + len(partes_fijas) + 1
    hueco = tope - ocupado
    if len(ficha) > hueco:
        aviso = t("\n\n[Ficha recortada: entera, en `{ruta}`]\n", ruta=carpeta / "Ficha.md")
        ficha = ficha[: max(0, hueco - len(aviso))].rstrip() + aviso

    resumen = "\n".join([entrada, ficha, *partes_fijas])[:tope]
    return resumen.rstrip("\n") + "\n\n" + lecciones if lecciones else resumen
