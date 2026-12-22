"""Configuración de ManAgents y descubrimiento de proyectos."""

import json
from dataclasses import dataclass, field, fields
from pathlib import Path

from managents import servicios
from managents.boveda import TOPE_RESUMEN, leer, leer_cabecera
from managents.idioma import t

RUTA = Path.home() / ".config" / "managents" / "config.json"
_RUTAS = ("boveda", "proyectos", "sesiones", "cache", "datos", "codex", "opencode", "papelera")


class ConfiguracionInvalida(Exception):
    pass


@dataclass
class Configuracion:
    boveda: Path = Path.home() / "Boveda"
    proyectos: Path = Path.home() / "Projects"
    sesiones: Path = Path.home() / ".claude" / "projects"
    cache: Path = Path.home() / ".cache" / "managents"
    codex: Path = Path.home() / ".codex"  # CODEX_HOME: de sus registros salen la cuota y los tokens de Codex
    opencode: Path = Path.home() / ".local" / "share" / "opencode"  # la carpeta de su base (`opencode.db`)
    datos: Path = Path.home() / ".local" / "share" / "managents"  # lo que se guarda para siempre (libro de coste)
    papelera: Path = Path.home() / ".local" / "share" / "Trash"  # la del sistema: ahí van los proyectos borrados
    # Orden que abre la terminal; detrás se añade la orden de `claude`. `{dir}` es el proyecto.
    terminal: list = field(default_factory=lambda: ["konsole", "--separate", "--workdir", "{dir}", "-e"])
    aviso_contexto: int = 150_000
    tope_resumen: int = TOPE_RESUMEN
    # Qué se puede arrancar en cada proyecto: nombre → lista de `servicios.Servicio`.
    servicios: dict = field(default_factory=dict)
    tope_agente: int = 30  # minutos que puede trabajar un agente autónomo antes de que se le pare
    modelo_agente: str | None = None  # el que sale marcado al lanzar un agente; None: ninguno
    # Otras herramientas además de Claude Code, que siempre está. Se detectan solas al arrancar
    # (`managents/herramientas/detectar.py`); aquí solo se fija su modelo o su ejecutable:
    # nombre → {"modelo": …, "ejecutable": …}.
    herramientas: dict = field(default_factory=dict)
    herramienta: str = "claude-code"  # la de «Nueva sesión» si el proyecto no dice otra en su ficha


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
        raise ConfiguracionInvalida(t("{ruta} no es JSON válido: {error}", ruta=ruta, error=error)) from error
    if not isinstance(datos, dict):
        raise ConfiguracionInvalida(t("{ruta} debe contener un objeto JSON", ruta=ruta))

    conocidas = {campo.name for campo in fields(Configuracion)}
    desconocidas = sorted(set(datos) - conocidas)
    if desconocidas:
        raise ConfiguracionInvalida(
            t("{ruta}: clave desconocida {claves}. Valen: {validas}", ruta=ruta, claves=', '.join(desconocidas), validas=', '.join(sorted(conocidas)))
        )

    for clave in _RUTAS:
        if clave in datos:
            if not isinstance(datos[clave], str):
                raise ConfiguracionInvalida(t("{ruta}: «{clave}» debe ser una ruta entre comillas", ruta=ruta, clave=clave))
            datos[clave] = Path(datos[clave]).expanduser()
    for clave in ("aviso_contexto", "tope_resumen", "tope_agente"):
        if clave in datos and (not isinstance(datos[clave], int) or datos[clave] <= 0):
            raise ConfiguracionInvalida(t("{ruta}: «{clave}» debe ser un número entero mayor que cero", ruta=ruta, clave=clave))
    if "terminal" in datos:
        terminal = datos["terminal"]
        if not (isinstance(terminal, list) and terminal and all(isinstance(parte, str) for parte in terminal)):
            raise ConfiguracionInvalida(t("{ruta}: «terminal» debe ser una lista de textos", ruta=ruta))
    if not isinstance(datos.get("modelo_agente", "x"), str) or datos.get("modelo_agente") == "":
        raise ConfiguracionInvalida(t("{ruta}: «modelo_agente» debe ser el nombre de un modelo, como \"sonnet\"", ruta=ruta))
    if "herramientas" in datos:
        datos["herramientas"] = _herramientas(ruta, datos["herramientas"])
    if not isinstance(datos.get("herramienta", ""), str):
        raise ConfiguracionInvalida(t("{ruta}: «herramienta» debe ser el nombre de una herramienta", ruta=ruta))
    por_defecto = datos.get("herramienta", "claude-code")
    if por_defecto not in ("claude-code", *HERRAMIENTAS_ADMITIDAS):
        raise ConfiguracionInvalida(
            t(
                "{ruta}: «herramienta» es «{por_defecto}», que no se conoce. Valen: {validas}",
                ruta=ruta, por_defecto=por_defecto, validas=', '.join(('claude-code', *HERRAMIENTAS_ADMITIDAS)))
        )
    if "servicios" in datos:
        try:
            datos["servicios"] = servicios.definir(datos["servicios"])
        except servicios.DefinicionInvalida as error:
            raise ConfiguracionInvalida(f"{ruta}: {error}") from error
    return Configuracion(**datos)


HERRAMIENTAS_ADMITIDAS = ("opencode",)


def _herramientas(ruta, crudo):
    """`herramientas` ya comprobada. El modelo puede faltar: entonces se lee de la propia herramienta
    al detectarla, y si allí tampoco está, no se ofrece (`detectar.SIN_MODELO`)."""
    if not isinstance(crudo, dict):
        raise ConfiguracionInvalida(t("{ruta}: «herramientas» debe ser un objeto, como {{\"opencode\": {{\"modelo\": …}}}}", ruta=ruta))
    definidas = {}
    for nombre, valor in crudo.items():
        if nombre not in HERRAMIENTAS_ADMITIDAS:
            raise ConfiguracionInvalida(
                t(
                    "{ruta}: herramienta desconocida «{nombre}». Claude Code siempre está; además valen: {validas}",
                    ruta=ruta, nombre=nombre, validas=', '.join(HERRAMIENTAS_ADMITIDAS))
            )
        if not isinstance(valor, dict) or set(valor) - {"modelo", "ejecutable"}:
            raise ConfiguracionInvalida(t("{ruta}: «{nombre}» solo admite «modelo» y «ejecutable»", ruta=ruta, nombre=nombre))
        for clave in ("modelo", "ejecutable"):
            if clave in valor and (not isinstance(valor[clave], str) or not valor[clave]):
                raise ConfiguracionInvalida(t("{ruta}: «{nombre}.{clave}» debe ser un texto", ruta=ruta, nombre=nombre, clave=clave))
        definidas[nombre] = valor
    return definidas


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
