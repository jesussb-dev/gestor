"""Qué herramientas de agentes hay en este equipo, además de Claude Code, que siempre está.

Se mira una vez, al arrancar ManAgents. Hoy solo OpenCode: Codex entrará cuando tenga adaptador
para abrir sesiones, que se apunta en `servidor.ADAPTADORES`. Lo comprobado con OpenCode 1.19.6
está en `docs/herramientas/opencode.md` · «Detección».
"""

import json
import shutil
import subprocess
from dataclasses import dataclass

from managents.idioma import marca, t

ESPERA = 15  # segundos que se espera a `opencode debug config` (con 1.19.6 tarda 1,3 s)

SIN_MODELO = marca(
    "Falta el modelo: ponlo en «model» de la configuración de OpenCode (~/.config/opencode/opencode.json) "
    "o en «herramientas.opencode.modelo» de ~/.config/managents/config.json. Sin él, OpenCode usaría uno "
    "gratuito que recibe el código del proyecto."
)


@dataclass(frozen=True)
class Detectada:
    nombre: str
    ejecutable: str  # la ruta encontrada
    modelo: str | None = None
    motivo: str | None = None  # por qué no se puede usar; None si se puede

    @property
    def disponible(self):
        return self.motivo is None


def detectar(configuracion, buscar=shutil.which, ejecutar=subprocess.run):
    """(detectadas, avisos). Lo de `herramientas` en la configuración manda: su `ejecutable` gana al
    PATH y su `modelo` al de la propia herramienta. Una herramienta configurada que no aparece no se
    ofrece, y se avisa."""
    detectadas, avisos = [], []
    ajustes = configuracion.herramientas.get("opencode", {})
    buscado = ajustes.get("ejecutable", "opencode")
    ejecutable = buscar(buscado)
    if ejecutable is None:
        if "opencode" in configuracion.herramientas:
            avisos.append(t("«herramientas.opencode» de la configuración: no se encuentra «{buscado}»; no se ofrece OpenCode", buscado=buscado))
        return detectadas, avisos
    modelo, motivo = ajustes.get("modelo"), None
    if modelo is None:
        modelo, motivo = modelo_de_opencode(ejecutable, ejecutar)
    detectadas.append(Detectada("opencode", ejecutable, modelo, motivo))
    return detectadas, avisos


def modelo_de_opencode(ejecutable, ejecutar=subprocess.run):
    """(modelo, motivo): el `model` que resuelve OpenCode con su propia configuración, o por qué no
    se tiene. `--pure` no carga sus plugins (que pueden tardar minutos en instalarse) y la carpeta
    `/` deja fuera el `opencode.json` de cualquier proyecto."""
    try:
        hecho = ejecutar(
            [ejecutable, "debug", "config", "--pure"], cwd="/", capture_output=True, text=True, timeout=ESPERA
        )
    except subprocess.TimeoutExpired:
        return None, _ilegible(t("tardó más de {espera} s", espera=ESPERA))
    except OSError as error:
        return None, _ilegible(str(error))
    if hecho.returncode != 0:
        return None, _ilegible(hecho.stderr.strip() or t("salió con el código {codigo}", codigo=hecho.returncode))
    try:
        resuelta = json.loads(hecho.stdout)
    except ValueError:
        resuelta = None
    if not isinstance(resuelta, dict):
        return None, _ilegible(t("`opencode debug config` no devolvió JSON"))
    modelo = resuelta.get("model")
    if not isinstance(modelo, str) or not modelo:
        return None, t(SIN_MODELO)
    return modelo, None


def _ilegible(detalle):
    return (
        t(
            "No se pudo leer el modelo de la configuración de OpenCode ({detalle}). Ponlo en "
            "«herramientas.opencode.modelo» de ~/.config/managents/config.json.", detalle=detalle)
    )
