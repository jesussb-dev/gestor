"""Configuración del gestor y descubrimiento de proyectos."""

import json
from dataclasses import dataclass, field, fields
from pathlib import Path

from gestor import servicios
from gestor.boveda import TOPE_RESUMEN, leer, leer_cabecera

RUTA = Path.home() / ".config" / "gestor" / "config.json"
_RUTAS = ("boveda", "proyectos", "sesiones", "cache")


class ConfiguracionInvalida(Exception):
    pass


@dataclass
class Configuracion:
    boveda: Path = Path.home() / "Boveda"
    proyectos: Path = Path.home() / "Projects"
    sesiones: Path = Path.home() / ".claude" / "projects"
    cache: Path = Path.home() / ".cache" / "gestor"
    # Orden que abre la terminal; detrás se añade la orden de `claude`. `{dir}` es el proyecto.
    terminal: list = field(default_factory=lambda: ["konsole", "--separate", "--workdir", "{dir}", "-e"])
    aviso_contexto: int = 150_000
    tope_resumen: int = TOPE_RESUMEN
    # Qué se puede arrancar en cada proyecto: nombre → lista de `servicios.Servicio`.
    servicios: dict = field(default_factory=dict)
    tope_agente: int = 30  # minutos que puede trabajar un agente autónomo antes de que se le pare
    modelo_agente: str | None = None  # modelo de los agentes; None es el de siempre de Claude Code


@dataclass
class Proyecto:
    nombre: str
    ruta: Path
    notas: Path | None  # carpeta del proyecto en la bóveda; None si aún no tiene ficha
    cabecera: dict
    existe: bool


def cargar(ruta=RUTA):
    """Valores por defecto, con lo que cambie el fichero de configuración si existe."""
    try:
        datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Configuracion()
    except ValueError as error:
        raise ConfiguracionInvalida(f"{ruta} no es JSON válido: {error}") from error
    if not isinstance(datos, dict):
        raise ConfiguracionInvalida(f"{ruta} debe contener un objeto JSON")

    conocidas = {campo.name for campo in fields(Configuracion)}
    desconocidas = sorted(set(datos) - conocidas)
    if desconocidas:
        raise ConfiguracionInvalida(
            f"{ruta}: clave desconocida {', '.join(desconocidas)}. Valen: {', '.join(sorted(conocidas))}"
        )

    for clave in _RUTAS:
        if clave in datos:
            if not isinstance(datos[clave], str):
                raise ConfiguracionInvalida(f"{ruta}: «{clave}» debe ser una ruta entre comillas")
            datos[clave] = Path(datos[clave]).expanduser()
    for clave in ("aviso_contexto", "tope_resumen", "tope_agente"):
        if clave in datos and (not isinstance(datos[clave], int) or datos[clave] <= 0):
            raise ConfiguracionInvalida(f"{ruta}: «{clave}» debe ser un número entero mayor que cero")
    if "terminal" in datos:
        terminal = datos["terminal"]
        if not (isinstance(terminal, list) and terminal and all(isinstance(parte, str) for parte in terminal)):
            raise ConfiguracionInvalida(f"{ruta}: «terminal» debe ser una lista de textos")
    if not isinstance(datos.get("modelo_agente", "x"), str) or datos.get("modelo_agente") == "":
        raise ConfiguracionInvalida(f"{ruta}: «modelo_agente» debe ser el nombre de un modelo, como \"sonnet\"")
    if "servicios" in datos:
        try:
            datos["servicios"] = servicios.definir(datos["servicios"])
        except servicios.DefinicionInvalida as error:
            raise ConfiguracionInvalida(f"{ruta}: {error}") from error
    return Configuracion(**datos)


def descubrir(configuracion):
    """Proyectos con ficha en la bóveda, más las carpetas de proyectos que aún no tienen ficha."""
    proyectos = {}
    carpeta_de_fichas = configuracion.boveda / "Proyectos"
    if carpeta_de_fichas.is_dir():
        for notas in carpeta_de_fichas.iterdir():
            cabecera, _ = leer_cabecera(leer(notas / "Ficha.md"))
            if not cabecera.get("ruta"):
                continue
            ruta = Path(cabecera["ruta"]).expanduser()
            proyectos[notas.name] = Proyecto(notas.name, ruta, notas, cabecera, ruta.is_dir())

    con_ficha = {proyecto.ruta.resolve() for proyecto in proyectos.values()}
    if configuracion.proyectos.is_dir():
        for carpeta in configuracion.proyectos.iterdir():
            if carpeta.name.startswith(".") or not carpeta.is_dir():
                continue
            # Si una ficha ya usa ese nombre para otra ruta, manda la ficha.
            if carpeta.resolve() in con_ficha or carpeta.name in proyectos:
                continue
            proyectos[carpeta.name] = Proyecto(carpeta.name, carpeta, None, {}, True)

    return sorted(proyectos.values(), key=lambda proyecto: proyecto.nombre.casefold())
