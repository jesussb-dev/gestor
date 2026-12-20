"""Arranca el gestor de verdad (`servidor.main`) con una bóveda desechable sobre este repo.

Para comprobar la interfaz con un navegador sin tocar la bóveda ni la configuración de nadie.
Uso: lanzar.py real|falso PUERTO CARPETA   (ver LEEME.md)
  real  → el `claude` de verdad; no se listan sesiones (carpeta de sesiones vacía).
  falso → un `claude` de mentira y una sesión de mentira que reanudar; Konsole no se abre: se apunta.
"""
import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
# El proyecto de la ficha desechable es este repo, salvo que se pida otra carpeta (para que un agente que edita no toque el repo).
PROYECTO = Path(os.environ.get("RUTA_DEL_PROYECTO", REPO))
sys.path.insert(0, str(REPO))

from gestor import config, servidor, sesiones  # noqa: E402

modo, puerto, raiz = sys.argv[1], sys.argv[2], Path(sys.argv[3])
ID = "11111111-1111-4111-8111-111111111111"

boveda = raiz / "Boveda"
notas = boveda / "Proyectos" / "Gestor"
notas.mkdir(parents=True, exist_ok=True)
(boveda / "Agente").mkdir(exist_ok=True)
(boveda / "Agente" / "Reglas.md").write_text("Bóveda desechable de una prueba.\n", encoding="utf-8")
(notas / "Ficha.md").write_text(
    f"---\nproyecto: Gestor\nresumen: Prueba de la fase 5\nruta: {PROYECTO}\nestado: activo\n---\n\n# Gestor\n\nBóveda desechable.\n",
    encoding="utf-8",
)
(notas / "Tareas.md").write_text("# Tareas — Gestor\n\n## Desarrollo\n\n- [ ] Una tarea de prueba\n", encoding="utf-8")
(notas / "Bitacora.md").write_text("# Bitácora — Gestor\n", encoding="utf-8")
(raiz / "Projects").mkdir(exist_ok=True)

configuracion = config.Configuracion(
    boveda=boveda, proyectos=raiz / "Projects", sesiones=raiz / "sesiones", cache=raiz / "cache", datos=raiz / "datos"
)
# OpenCode se detecta como en el gestor de verdad: si está en el PATH, con el `model` de su configuración.
# OPENCODE=ruta lo fija en la configuración (un ejecutable de mentira, o el de verdad con
# OPENCODE_MODELO=proveedor/modelo; un modelo que no existe hace que OpenCode use otro en silencio).
if os.environ.get("OPENCODE"):
    configuracion.herramientas = {"opencode": {"modelo": os.environ.get("OPENCODE_MODELO", "opencode/de-mentira"), "ejecutable": os.environ["OPENCODE"]}}
if os.environ.get("OPENCODE_DATOS"):  # la carpeta de la base de OpenCode (`opencode.db`) de la que salen sus sesiones
    configuracion.opencode = Path(os.environ["OPENCODE_DATOS"])
if os.environ.get("BOVEDA_REAL"):  # solo lectura: la bóveda de siempre ya está confiada para `--add-dir`, la desechable no
    configuracion.boveda = Path.home() / "Boveda"
if os.environ.get("SESIONES_REALES"):  # para ver «En vivo» con el `claude` de verdad: su contexto sale de ahí
    configuracion.sesiones = Path.home() / ".claude" / "projects"
if os.environ.get("TOPE_AGENTE"):  # minutos del agente autónomo (para ver el tope sin esperar 30)
    configuracion.tope_agente = int(os.environ["TOPE_AGENTE"])
if os.environ.get("MODELO_AGENTE"):  # el que sale marcado al lanzar un agente
    configuracion.modelo_agente = os.environ["MODELO_AGENTE"]
config.cargar = lambda: configuracion

fuera = raiz / "fuera.log"


def apuntar(configuracion, directorio, orden):
    """En vez de abrir Konsole, apunta lo que habría abierto."""
    with fuera.open("a", encoding="utf-8") as registro:
        registro.write(json.dumps({"directorio": str(directorio), "orden": orden}) + "\n")


if modo == "real" and os.environ.get("APUNTAR_TERMINAL"):  # «Adjuntar» y Konsole, sin abrir ventanas
    PanelReal = servidor.Panel
    servidor.Panel = lambda configuracion, claude, detectadas: PanelReal(
        configuracion, claude=claude, lanzar=apuntar, detectadas=detectadas
    )

if modo == "falso":
    registros = sesiones.carpeta_de_sesiones(PROYECTO, configuracion.sesiones)
    registros.mkdir(parents=True, exist_ok=True)
    (registros / f"{ID}.jsonl").write_text(
        json.dumps({"type": "ai-title", "aiTitle": "Sesión de mentira"})
        + "\n"
        + json.dumps(
            {
                "type": "assistant",
                "isSidechain": False,
                "timestamp": "2026-11-13T10:00:00.000Z",
                "gitBranch": "main",
                "message": {"usage": {"input_tokens": 1000, "cache_read_input_tokens": 60000}},
            }
        )
        + "\n",
        encoding="utf-8",
    )
    # El `claude` de mentira escribe aquí su transcripción cuando hace como que trabaja.
    os.environ["GESTOR_FALSO_TRANSCRIPCIONES"] = str(registros)
    PanelDeVerdad = servidor.Panel
    servidor.Panel = lambda configuracion, claude, detectadas: PanelDeVerdad(
        configuracion, claude=str(Path(__file__).with_name("falso-claude.py")), lanzar=apuntar, detectadas=detectadas
    )

servidor.main(["--no-abrir", "--puerto", puerto])
