"""Arranca el ManAgents de verdad (`servidor.main`) con una bóveda desechable sobre este repo.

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

from managents import config, idioma, servidor, sesiones  # noqa: E402

modo, puerto, raiz = sys.argv[1], sys.argv[2], Path(sys.argv[3])
ID = "11111111-1111-4111-8111-111111111111"

boveda = raiz / "Boveda"
notas = boveda / "Proyectos" / "ManAgents"
notas.mkdir(parents=True, exist_ok=True)
(boveda / "Agente").mkdir(exist_ok=True)
(boveda / "Agente" / "Reglas.md").write_text("Bóveda desechable de una prueba.\n", encoding="utf-8")
(notas / "Ficha.md").write_text(
    f"---\nproyecto: ManAgents\nresumen: Prueba de la fase 5\nruta: {PROYECTO}\nestado: activo\n---\n\n# ManAgents\n\nBóveda desechable.\n",
    encoding="utf-8",
)
(notas / "Tareas.md").write_text("# Tareas — ManAgents\n\n## Desarrollo\n\n- [ ] Una tarea de prueba\n", encoding="utf-8")
(notas / "Bitacora.md").write_text("# Bitácora — ManAgents\n", encoding="utf-8")
(raiz / "Projects").mkdir(exist_ok=True)

configuracion = config.Configuracion(
    boveda=boveda, proyectos=raiz / "Projects", sesiones=raiz / "sesiones", cache=raiz / "cache", datos=raiz / "datos",
    papelera=raiz / "papelera",
)
# OpenCode se detecta como en el ManAgents de verdad: si está en el PATH, con el `model` de su configuración.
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
    os.environ["MANAGENTS_FALSO_TRANSCRIPCIONES"] = str(registros)
    if os.environ.get("AGENTE_DE_MENTIRA"):  # un agente que ya acabó y otra conversación que borrar (falso-5-conservar.mjs)
        from managents import informe

        OTRA = "44444444-4444-4444-8444-444444444444"
        DEL_AGENTE = "55555555-5555-4555-8555-555555555555"
        (registros / f"{OTRA}.jsonl").write_text(
            json.dumps({"type": "ai-title", "aiTitle": "Conversación que se borra"}) + "\n"
            + json.dumps({"type": "cost-state", "totalCostUSD": 0.75}) + "\n",
            encoding="utf-8",
        )
        tarea = "Añadir la prueba de la cola"
        (notas / "Tareas.md").write_text(f"# Tareas — ManAgents\n\n## Desarrollo\n\n- [ ] {tarea} #revisar\n", encoding="utf-8")
        worktree = PROYECTO / ".claude" / "worktrees" / "auto-anadir-la-prueba-de-la-cola"
        carpeta = sesiones.carpeta_de_sesiones(worktree, configuracion.sesiones)
        carpeta.mkdir(parents=True, exist_ok=True)
        orden = "python3 -m unittest tests.test_cola"
        entradas = [
            {"type": "user", "timestamp": "2026-12-21T09:00:00.000Z", "message": {"content": f"Tarea: «{tarea}»."}},
            {"type": "assistant", "timestamp": "2026-12-21T09:01:00.000Z", "message": {"content": [
                {"type": "text", "text": "Escribo la prueba de la cola."},
                {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": orden}}]}},
            {"type": "user", "timestamp": "2026-12-21T09:02:00.000Z", "toolUseResult": {"stdout": "Ran 3 tests\n\nOK"},
             "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": "Ran 3 tests\n\nOK", "is_error": False}]}},
            {"type": "assistant", "timestamp": "2026-12-21T09:03:00.000Z", "message": {"content": [{"type": "text", "text": "Hecho: la cola tiene su prueba."}]}},
            {"type": "cost-state", "totalCostUSD": 0.4, "totalDuration": 240000},
            {"type": "system", "subtype": "turn_duration", "timestamp": "2026-12-21T09:03:30.000Z"},
        ]
        (carpeta / f"{DEL_AGENTE}.jsonl").write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entradas), encoding="utf-8")
        from datetime import datetime

        afirmaciones, definitivo = informe.rutas(notas, configuracion.datos, "ManAgents", worktree.name, datetime(2026, 12, 21, 9, 0))
        afirmaciones.parent.mkdir(parents=True, exist_ok=True)
        afirmaciones.write_text(json.dumps({"afirmaciones": [{"afirmacion": "La cola tiene su prueba y pasa", "orden": orden}]}), encoding="utf-8")
        informe.apuntar(configuracion.datos, "cb35fa6e", {
            "proyecto": "ManAgents", "herramienta": "claude-code", "tarea": tarea, "lanzado": "2026-12-21T09:00:00+01:00",
            "tope": 30, "modelo": "sonnet", "afirmaciones": str(afirmaciones), "informe": str(definitivo),
        })
        agentes_falsos = raiz / "agentes-falsos.json"
        agentes_falsos.write_text(json.dumps([{
            "id": "cb35fa6e", "cwd": str(worktree), "kind": "background", "startedAt": 1797843600000,
            "sessionId": DEL_AGENTE, "name": f"auto · ManAgents · {tarea}", "state": "done",
        }]), encoding="utf-8")
        os.environ["MANAGENTS_FALSO_AGENTES"] = str(agentes_falsos)
    PanelDeVerdad = servidor.Panel
    servidor.Panel = lambda configuracion, claude, detectadas: PanelDeVerdad(
        configuracion, claude=str(Path(__file__).with_name("falso-claude.py")), lanzar=apuntar, detectadas=detectadas
    )

# Los guiones pulsan por el texto en español, sea cual sea el idioma del sistema.
idioma.elegir(configuracion.datos, "es")
# Con su propio fichero de encuentro: la aplicación de escritorio de la persona no tiene que dar con este ManAgents.
servidor.main(["--no-abrir", "--puerto", puerto, "--encuentro", str(raiz / "encuentro.json")])
