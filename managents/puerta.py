"""La puerta local de fusión: para los repos en los que GitHub no puede proteger la rama principal.

Con ella, `gh pr merge` solo pasa si las pruebas del commit exacto constan en verde, y a la rama principal no se
sube directamente. Lo decide `guardian.py`; aquí se mira en qué caso está el proyecto, se pone y se quita, y se
ejecutan las pruebas que valen como pase local.

Es local: no cubre un clic en la web ni lo que se haga desde otro equipo.
"""

import json
import subprocess
from pathlib import Path
from urllib.parse import quote

from managents import guardian, servicios
from managents.idioma import t

SIN_GITHUB, SERVIDOR, DISPONIBLE, LOCAL, NO_SE_SABE = "sin_github", "servidor", "disponible", "local", "no_se_sabe"
ESPERA = 20  # segundos para cada consulta a GitHub


class NoContesta(Exception):
    pass


class Situacion:
    def __init__(self, caso, repo="", principal="", motivo=""):
        self.caso, self.repo, self.principal, self.motivo = caso, repo, principal, motivo


def _consultar(ejecutar, ruta, *orden):
    """Lo que contesta `gh`, o None si dice que el plan no lo admite."""
    try:
        resultado = ejecutar(["gh", *orden], directorio=ruta, espera=ESPERA)
    except OSError as error:
        raise NoContesta(t("No se pudo ejecutar «{orden}»: {error}.", orden="gh", error=error.strerror or error)) from error
    if resultado.codigo != 0:
        if "Upgrade to GitHub" in resultado.error + resultado.salida:
            return None
        raise NoContesta(servicios.motivo(resultado))
    try:
        return json.loads(resultado.salida)
    except ValueError as error:
        raise NoContesta(str(error)) from error


def situacion(ruta, ejecutar=servicios.ejecutar):
    """Quién exige las pruebas al fusionar en este proyecto, preguntándoselo a GitHub."""
    remoto = ejecutar(["git", "remote", "get-url", "origin"], directorio=ruta)
    repo = guardian.repo_de(remoto.salida.strip()) if remoto.codigo == 0 and "github.com" in remoto.salida else None
    if repo is None:
        return Situacion(SIN_GITHUB)
    try:
        datos = _consultar(ejecutar, ruta, "repo", "view", repo, "--json", "defaultBranchRef") or {}
        principal = (datos.get("defaultBranchRef") or {}).get("name")
        if not principal:
            raise NoContesta(t("el repo aún no tiene rama principal"))
        rama = quote(principal, safe="")
        clasica = (_consultar(ejecutar, ruta, "api", f"repos/{repo}/branches/{rama}") or {}).get("protection") or {}
        exigidas = clasica.get("required_status_checks") or {}
        if clasica.get("enabled") and exigidas.get("contexts") and exigidas.get("enforcement_level") == "everyone":
            return Situacion(SERVIDOR, repo, principal)
        normas = _consultar(ejecutar, ruta, "api", f"repos/{repo}/rules/branches/{rama}")
    except NoContesta as error:
        return Situacion(NO_SE_SABE, repo, motivo=str(error))
    if normas is None:
        return Situacion(LOCAL, repo, principal)
    exige = any(norma.get("type") == "required_status_checks" for norma in normas)
    return Situacion(SERVIDOR if exige else DISPONIBLE, repo, principal)


def _limpio_en(ruta):
    """El commit puesto, o None si hay algo sin confirmar: entonces las pruebas no dirían nada de él."""
    cabeza = guardian._git(["rev-parse", "HEAD"], ruta).strip()
    return None if guardian._git(["status", "--porcelain"], ruta).strip() else cabeza


def _lanzar(orden, ruta):
    return subprocess.run(["bash", "-c", orden], cwd=ruta, stdin=subprocess.DEVNULL).returncode


def probar(puerta, ruta, solo=None, decir=print, lanzar=_lanzar):
    """Ejecuta, una detrás de otra, las órdenes que faltan sobre el commit puesto y apunta las que acaban con 0.

    Se para en la primera que falla. Devuelve si ha pasado lo pedido: todas o, con `solo`, esa."""
    ruta = Path(guardian._git(["rev-parse", "--show-toplevel"], ruta).strip())
    if not puerta.ordenes:
        decir(t("Este proyecto no tiene órdenes de prueba. Las dice la persona: managents reglas pruebas --help"))
        return False
    commit = _limpio_en(ruta)
    if commit is None:
        decir(t("Hay cambios sin confirmar: el pase es de un commit exacto. Confírmalos o apártalos y repite."))
        return False
    faltan = puerta.faltan(commit)
    for numero, orden in enumerate(puerta.ordenes, 1):
        if solo not in (None, numero) or orden not in faltan:
            continue
        decir(f"[{numero}/{len(puerta.ordenes)}] {orden}")
        codigo = lanzar(orden, ruta)
        if codigo != 0:
            decir(t("Acabó con el código {codigo}: no se apunta.", codigo=codigo))
            return False
        if _limpio_en(ruta) != commit:
            decir(t("El commit o los ficheros han cambiado durante la prueba: no se apunta."))
            return False
        puerta.apuntar(commit, orden)
    quedan = len(puerta.faltan(commit))
    if quedan:
        decir(t("{commit}: faltan {quedan} de {total} órdenes de prueba.", commit=commit[:8], quedan=quedan, total=len(puerta.ordenes)))
    else:
        decir(t("{commit}: todas las órdenes de prueba han acabado con código 0. Ya se puede fusionar.", commit=commit[:8]))
    return True  # lo que falla sale antes; con `solo` pueden faltar otras, y ya se ha dicho cuántas
