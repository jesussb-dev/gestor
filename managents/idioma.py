"""El idioma de ManAgents: uno solo para la página, la terminal, las notas nuevas y lo que se le pide a los agentes.

El código está escrito en español y el propio texto español es la clave: `t("Sin título")` devuelve su
traducción de `textos/<idioma>.json`, o el mismo texto si el idioma es el español. Los textos largos
(plantillas de notas, encargos) van enteros en `textos/<idioma>/<nombre>.md` y se piden con `largo`.

Para añadir un idioma: su línea en `IDIOMAS`, su `textos/<código>.json`, su carpeta `textos/<código>/` y su
`ejemplo/<código>/`. `tests/test_idioma.py` dice qué falta.

Las notas que ya hay no se traducen. Sus nombres de fichero, las claves de su cabecera, `#auto` y `#revisar` son
los mismos en todos los idiomas; lo que se busca por su texto («Seguir por:») vale en cualquiera (`en_todos`).
"""

import json
import os
from dataclasses import dataclass
from functools import cache
from pathlib import Path

TEXTOS = Path(__file__).with_name("textos")
ORIGEN = "es"  # en el que está escrito el código: no tiene catálogo
POR_DEFECTO = "en"  # para quien tiene el sistema en un idioma que no está


@dataclass(frozen=True)
class Idioma:
    nombre: str  # como lo llama quien lo habla: es lo que enseña el selector
    region: str  # fechas y cifras de la página
    decimal: str  # el separador en lo que escribe el servidor


IDIOMAS = {"es": Idioma("Español", "es-ES", ","), "en": Idioma("English", "en-GB", ".")}

_actual = ORIGEN


def actual():
    return _actual


def poner(codigo):
    global _actual
    if codigo not in IDIOMAS:
        raise ValueError(f"idioma desconocido: {codigo!r}")
    _actual = codigo


@cache
def catalogo(codigo):
    """Texto español → su traducción."""
    return {} if codigo == ORIGEN else json.loads((TEXTOS / f"{codigo}.json").read_text(encoding="utf-8"))


def t(texto, /, **huecos):
    """El texto en el idioma de ahora. Con `huecos`, rellena sus `{nombre}`; sin ellos no toca las llaves."""
    traducido = catalogo(_actual).get(texto, texto)
    return traducido.format(**huecos) if huecos else traducido


def marca(texto):
    """Señala un texto que se traduce después, con `t(…)`: el de una constante, que se calcula al importar."""
    return texto


@cache
def _largo(codigo, nombre):
    return (TEXTOS / codigo / f"{nombre}.md").read_text(encoding="utf-8")


def largo(nombre, /, **huecos):
    """Un texto de `textos/<idioma>/`, con sus `{huecos}` rellenos."""
    texto = _largo(_actual, nombre)
    return texto.format(**huecos) if huecos else texto


def en_todos(texto):
    """Ese texto en cada idioma, sin repetir: para reconocerlo en unas notas escritas en cualquiera."""
    return list(dict.fromkeys(catalogo(codigo).get(texto, texto) for codigo in IDIOMAS))


def del_sistema(entorno=None):
    """El idioma del entorno, con el orden de preferencia de gettext, o `POR_DEFECTO` si no está entre los que hay."""
    entorno = os.environ if entorno is None else entorno
    local = next((entorno[clave] for clave in ("LC_ALL", "LC_MESSAGES", "LANG") if entorno.get(clave)), "")
    if local.split(".")[0] in ("", "C", "POSIX"):
        return POR_DEFECTO
    for candidato in [*entorno.get("LANGUAGE", "").split(":"), local]:
        codigo = candidato.replace("-", "_").split("_")[0].split(".")[0].lower()
        if codigo in IDIOMAS:
            return codigo
    return POR_DEFECTO


def _elegido(datos):
    return Path(datos) / "idioma"


def recordado(datos):
    """El que se eligió en el panel, o None si no se ha elegido ninguno (o ya no existe)."""
    try:
        codigo = _elegido(datos).read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return None
    return codigo if codigo in IDIOMAS else None


def elegir(datos, codigo):
    """Pone el idioma y lo recuerda para los próximos arranques."""
    if codigo not in IDIOMAS:
        raise ValueError(f"idioma desconocido: {codigo!r}")
    Path(datos).mkdir(parents=True, exist_ok=True)
    _elegido(datos).write_text(codigo + "\n", encoding="utf-8")
    poner(codigo)
