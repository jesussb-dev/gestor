"""Pone y quita, proyecto a proyecto, los controles que hacen cumplir las reglas de las skills.

Lo que decide es `guardian.py`. Aquí se copia a los datos de ManAgents, a una ruta que no cambia al
actualizar, y se engancha en dos sitios del proyecto: sus ajustes locales de Claude Code y la
configuración local de su git. Ninguno de los dos se sube al repo.

`managents reglas activar|desactivar|estado [proyecto]` y `managents reglas permitir <regla>`.
"""

import argparse
import json
import os
import re
import shlex
import shutil
import sys
from pathlib import Path

from managents import boveda, config, guardian, idioma, servicios
from managents.idioma import t

GUION = Path(guardian.__file__)
VERSION_MINIMA = (2, 1, 295)  # de Claude Code: la primera con `onFailure`
ESPERA_DE_GANCHO = 60  # segundos; al pasarse, la acción se rechaza
_AJUSTES = ".claude/settings.local.json"
_APUNTE = "# ManAgents: los controles de las reglas son de este equipo"


class NoSePuede(Exception):
    pass


def carpeta(configuracion):
    return Path(configuracion.datos) / "reglas"


def skills(configuracion):
    return Path(configuracion.boveda) / "Agente" / "Skills"


def _python():
    """Un Python que siga ahí tras actualizar ManAgents: el del entorno de pipx puede desaparecer."""
    del_sistema = Path("/usr/bin/python3")
    return str(del_sistema if del_sistema.exists() else Path(sys.executable).resolve())


def _orden(configuracion, modo):
    return shlex.join([_python(), "-I", "-S", str(carpeta(configuracion) / "guardian.py"), modo])


def instalar(configuracion):
    """Copia el guardián y le dice dónde están las skills. Se repite sin daño."""
    donde = carpeta(configuracion)
    donde.mkdir(parents=True, exist_ok=True)
    datos = {"skills": str(skills(configuracion)), "idioma": idioma.actual()}
    boveda._escribir(donde / "ajustes.json", json.dumps(datos, ensure_ascii=False))
    boveda._escribir(donde / "guardian.py", GUION.read_text(encoding="utf-8"))


def refrescar(configuracion):
    """Al arrancar ManAgents: si hay algún proyecto con reglas, que usen el guardián de esta versión."""
    if (carpeta(configuracion) / "guardian.py").exists():
        instalar(configuracion)


def ganchos(configuracion, modo="claude"):
    """La parte `hooks` de unos ajustes de Claude Code."""
    orden = {"type": "command", "command": _orden(configuracion, modo), "timeout": ESPERA_DE_GANCHO}
    return {
        # Sin `matcher`: también las herramientas que lleguen mañana, si traen una orden o un fichero.
        "PreToolUse": [{"hooks": [{**orden, "onFailure": "block"}]}],
        "PostToolUse": [{"matcher": "Skill|Read", "hooks": [orden]}],
        "UserPromptExpansion": [{"hooks": [orden]}],
        "SessionStart": [{"hooks": [orden]}],
    }


def _sin_los_nuestros(ajustes, configuracion):
    """Los mismos ajustes sin nuestros ganchos, reconocidos por la ruta del guardián."""
    nuestro = str(carpeta(configuracion) / "guardian.py")
    limpios = {}
    for suceso, grupos in (ajustes.get("hooks") or {}).items():
        quedan = []
        for grupo in grupos:
            suyos = [g for g in grupo.get("hooks", []) if nuestro not in str(g.get("command"))]
            if suyos:
                quedan.append({**grupo, "hooks": suyos})
        if quedan:
            limpios[suceso] = quedan
    resto = {clave: valor for clave, valor in ajustes.items() if clave != "hooks"}
    return {**resto, "hooks": limpios} if limpios else resto


def _leer_ajustes(ruta):
    try:
        ajustes = json.loads(ruta.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except ValueError as error:
        raise NoSePuede(t("{ruta} no es JSON válido: {error}", ruta=ruta, error=error)) from error
    if not isinstance(ajustes, dict) or not isinstance(ajustes.get("hooks") or {}, dict):
        raise NoSePuede(t("{ruta} debe contener un objeto JSON", ruta=ruta))
    return ajustes


class Controles:
    def __init__(self, proyecto, configuracion, ejecutar=servicios.ejecutar, claude="claude"):
        self.ruta, self.configuracion = Path(proyecto.ruta), configuracion
        self.nombre = proyecto.nombre
        self.ejecutar, self.claude = ejecutar, claude
        self.ajustes = self.ruta / _AJUSTES

    def _correr(self, *orden, bien=(0,)):
        try:
            resultado = self.ejecutar(list(orden), directorio=self.ruta)
        except OSError as error:
            raise NoSePuede(t("No se pudo ejecutar «{orden}»: {error}.", orden=orden[0], error=error.strerror or error)) from error
        if resultado.codigo not in bien:
            raise NoSePuede(servicios.motivo(resultado))
        return resultado

    def _git(self, *orden, **mas):
        return self._correr("git", *orden, **mas)

    def _exigir_version(self):
        dicho = self._correr(self.claude, "--version").salida
        hallada = re.match(r"(\d+)\.(\d+)\.(\d+)", dicho.strip())
        if not hallada or tuple(map(int, hallada.groups())) < VERSION_MINIMA:
            raise NoSePuede(
                t(
                    "Hace falta Claude Code {version} o posterior: en los anteriores, si un control falla la acción pasa.",
                    version=".".join(map(str, VERSION_MINIMA)))
            )

    # -------------------------------------------------- estado

    def en_claude(self):
        """Si sus ajustes llevan nuestros ganchos tal como se pondrían ahora y nada los apaga."""
        ajustes = _leer_ajustes(self.ajustes)
        puestos = ajustes.get("hooks") or {}
        return not ajustes.get("disableAllHooks") and all(
            all(grupo in puestos.get(suceso, []) for grupo in grupos) for suceso, grupos in ganchos(self.configuracion).items()
        )

    def en_git(self):
        """Lo dice git, no lo que se escribió: así cuenta también si se ha apagado o si ese git no los admite."""
        lista = self.ejecutar(["git", "hook", "list", "reference-transaction"], directorio=self.ruta)
        orden = self.ejecutar(["git", "config", "--get", "hook.managents.command"], directorio=self.ruta)
        # Uno apagado sale en la lista como «disabled	managents»: tiene que ser la línea entera.
        return "managents" in lista.salida.splitlines() and orden.salida.strip() == _orden(self.configuracion, "git")

    def estado(self):
        donde = carpeta(self.configuracion)
        guion = donde / "guardian.py"
        entero = guion.exists() and guion.read_bytes() == GUION.read_bytes() and (donde / "ajustes.json").exists()
        return {"guardian": entero, "claude": self.en_claude(), "git": self.en_git()}

    # -------------------------------------------------- activar y desactivar

    def activar(self):
        try:
            reglas = guardian.cargar(skills(self.configuracion))
        except guardian.ReglaRota as error:
            raise NoSePuede(t("Hay una regla mal escrita y no se activa nada. {error}", error=error)) from error
        self._git("rev-parse", "--git-dir")
        self._exigir_version()
        if self._git("ls-files", "--", _AJUSTES).salida.strip():
            raise NoSePuede(t("{ruta} está en el repo y los controles son solo de este equipo.", ruta=_AJUSTES))
        ajustes = _leer_ajustes(self.ajustes)
        if ajustes.get("disableAllHooks"):
            raise NoSePuede(t("{ruta} apaga todos los ganchos («disableAllHooks»). Quítalo antes.", ruta=self.ajustes))
        instalar(self.configuracion)
        try:
            self._enganchar_claude(ajustes)
            self._git("config", "--local", "--replace-all", "hook.managents.command", _orden(self.configuracion, "git"))
            self._git("config", "--local", "--replace-all", "hook.managents.event", "reference-transaction")
            if not self.en_git():
                raise NoSePuede(t("Este git no admite ganchos en su configuración: hace falta uno más nuevo."))
        except BaseException:
            self.desactivar()
            raise
        return reglas

    def _enganchar_claude(self, ajustes):
        limpios = _sin_los_nuestros(ajustes, self.configuracion)
        juntos = dict(limpios.get("hooks") or {})
        for suceso, grupos in ganchos(self.configuracion).items():
            juntos[suceso] = [*juntos.get(suceso, []), *grupos]
        self.ajustes.parent.mkdir(exist_ok=True)
        boveda._escribir(self.ajustes, json.dumps({**limpios, "hooks": juntos}, ensure_ascii=False, indent=2) + "\n")
        if self._git("check-ignore", "-q", _AJUSTES, bien=(0, 1)).codigo == 1:
            exclude = self._exclude()
            exclude.parent.mkdir(exist_ok=True)
            boveda._escribir(exclude, f"{boveda.leer(exclude).rstrip()}\n{_APUNTE}\n/{_AJUSTES}\n".lstrip("\n"))

    def _exclude(self):
        return self.ruta / self._git("rev-parse", "--git-path", "info/exclude").salida.strip()

    def desactivar(self):
        ajustes = _leer_ajustes(self.ajustes)
        limpios = _sin_los_nuestros(ajustes, self.configuracion)
        if limpios:
            if limpios != ajustes:
                boveda._escribir(self.ajustes, json.dumps(limpios, ensure_ascii=False, indent=2) + "\n")
        else:
            self.ajustes.unlink(missing_ok=True)
        # 5 y 128: no estaba.
        self._git("config", "--local", "--remove-section", "hook.managents", bien=(0, 5, 128))
        exclude = self._exclude()
        texto = boveda.leer(exclude)
        if _APUNTE in texto:
            boveda._escribir(exclude, texto.replace(f"{_APUNTE}\n/{_AJUSTES}\n", ""))


def ajustes_del_agente(proyecto, configuracion):
    """El fichero de ajustes para el agente autónomo, o None si el proyecto no tiene las reglas activadas.

    Trabaja en un worktree, donde los ajustes locales del proyecto pueden no estar, y sin nadie delante."""
    ajustes = _leer_ajustes(Path(proyecto.ruta) / _AJUSTES)
    if _sin_los_nuestros(ajustes, configuracion) == ajustes:
        return None
    fichero = carpeta(configuracion) / "agente.json"
    boveda._escribir(fichero, json.dumps({"hooks": ganchos(configuracion, "agente")}, ensure_ascii=False))
    return fichero


# ---------------------------------------------------------------- la orden

def _proyecto(configuracion, nombre):
    proyectos = config.descubrir(configuracion)
    if nombre:
        hallado = next((p for p in proyectos if p.nombre == nombre), None)
    else:
        aqui = Path.cwd().resolve()
        hallado = next((p for p in proyectos if Path(p.ruta).resolve() in (aqui, *aqui.parents)), None)
    if hallado is None or not hallado.existe:
        raise NoSePuede(t("No hay ningún proyecto «{nombre}».", nombre=nombre or os.getcwd()))
    return hallado


def main(argumentos, configuracion=None, claude=None):
    """`managents reglas …`. Devuelve el código de salida."""
    if configuracion is None:
        configuracion = config.cargar()
    analizador = argparse.ArgumentParser(prog="managents reglas", description=t("Los controles que hacen cumplir las reglas de las skills."))
    acciones = analizador.add_subparsers(dest="accion", required=True)
    for accion, ayuda in (
        ("activar", t("ponerlos en un proyecto")), ("desactivar", t("quitarlos")), ("estado", t("ver cuáles están puestos de verdad")),
    ):
        acciones.add_parser(accion, help=ayuda).add_argument("proyecto", nargs="?", help=t("por defecto, el de esta carpeta"))
    acciones.add_parser("permitir", help=t("dar una excepción a una regla, para una sola vez")).add_argument("regla")
    opciones = analizador.parse_args(argumentos)
    try:
        if opciones.accion == "permitir":
            return _permitir(opciones.regla, configuracion)
        proyecto = _proyecto(configuracion, opciones.proyecto)
        controles = Controles(proyecto, configuracion, claude=claude or shutil.which("claude") or "claude")
        if opciones.accion == "activar":
            reglas = controles.activar()
            cuantas = len(reglas.de_orden) + len(reglas.de_contenido)
            print(t("{proyecto}: {cuantas} reglas y {lecturas} skills de lectura obligatoria.", proyecto=proyecto.nombre, cuantas=cuantas, lecturas=len(reglas.lecturas)))
            print(t("Las sesiones que ya estén abiertas no lo notan hasta que se abran de nuevo."))
        elif opciones.accion == "desactivar":
            controles.desactivar()
        estado = controles.estado()
    except (NoSePuede, guardian.ReglaRota) as error:
        print(f"managents: {error}", file=sys.stderr)
        return 1
    for clave, nombre in (("guardian", t("Guardián al día")), ("claude", t("Claude Code")), ("git", t("Git"))):
        print(f"  {'✓' if estado[clave] else '✗'} {nombre}")
    return 0 if opciones.accion != "estado" or all(estado.values()) else 1


def _permitir(regla, configuracion):
    reglas = guardian.cargar(skills(configuracion))
    conocidas = sorted(r.id for r in (*reglas.de_orden, *reglas.de_contenido))
    if regla not in conocidas:
        raise NoSePuede(t("No hay ninguna regla «{regla}». Hay: {conocidas}", regla=regla, conocidas=", ".join(conocidas)))
    guardian.Memoria(carpeta(configuracion)).permitir(regla)
    print(t("Permitida una vez: «{regla}».", regla=regla))
    return 0
