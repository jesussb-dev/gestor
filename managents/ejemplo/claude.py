"""Hace de `claude` en `managents --demo`: enseña el resumen con el que arrancaría la sesión y simula turnos.

No llama a ningún modelo ni toca `~/.claude`. En cada turno lanza los ganchos de sus ajustes y
escribe su transcripción, como Claude Code, para que «En vivo» tenga algo que enseñar; los ficheros
que dice leer y editar no se tocan.
"""
import json
import os
import re
import subprocess
import sys
import time
import uuid

argumentos = sys.argv[1:]
try:  # corre suelto, sin el paquete: el catálogo le llega por su ruta (en español no hay)
    with open(os.environ.get("MANAGENTS_DEMO_TEXTOS", ""), encoding="utf-8") as fichero:
        TEXTOS = json.load(fichero)
except OSError:
    TEXTOS = {}


def t(texto):
    return TEXTOS.get(texto, texto)


if argumentos[:1] == ["agents"]:
    print("[]")
    sys.exit(0)
if argumentos[:1] in (["rm"], ["stop"], ["attach"], ["daemon"]) or "--bg" in argumentos:
    sys.exit(t("Esto es una demostración: aquí no se lanzan agentes de verdad."))


def argumento(nombre):
    return argumentos[argumentos.index(nombre) + 1] if nombre in argumentos[:-1] else None


AJUSTES = argumento("--settings")
SESION = argumento("--session-id") or argumento("--resume")
SESIONES = os.environ.get("MANAGENTS_DEMO_SESIONES")  # las inventadas; nunca las de ~/.claude
RITMO = float(os.environ.get("MANAGENTS_DEMO_RITMO", "1"))  # 0: sin esperas (las pruebas)
SKILLS = ["bitacora", "escribir-y-verificar-codigo", "servidores-http", "frontend-design"]
# Lo que hace el turno: herramienta, su dato y segundos que tarda.
PASOS = [
    ("Read", "faro/avisos.py", 0.7),
    ("Skill", "escribir-y-verificar-codigo", 0.6),
    ("Read", "index.html", 0.6),
    ("Edit", "faro/avisos.py", 1.3),
    ("Write", "faro/umbrales.py", 1.5),
    ("Edit", "faro/avisos.py", 0.9),
    ("Write", "tests/test_umbrales.py", 1.4),
]
contexto = 21_400


def gancho(suceso, **mas):
    if not AJUSTES:
        return
    with open(AJUSTES, encoding="utf-8") as fichero:
        grupos = json.load(fichero)["hooks"].get(suceso, [])
    aviso = json.dumps({"hook_event_name": suceso, "session_id": SESION, "cwd": os.getcwd(), **mas})
    for grupo in grupos:
        if grupo.get("matcher") and not re.fullmatch(grupo["matcher"], mas.get("tool_name", "")):
            continue
        for uno in grupo["hooks"]:
            subprocess.run(uno["command"], shell=True, input=aviso, text=True, check=False)


def transcripcion():
    if not (SESIONES and SESION):
        return None
    return os.path.join(SESIONES, re.sub(r"[^A-Za-z0-9]", "-", os.getcwd()), f"{SESION}.jsonl")


def transcribir(*entradas):
    ruta = transcripcion()
    if ruta:
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, "a", encoding="utf-8") as fichero:
            fichero.writelines(json.dumps(entrada, ensure_ascii=False) + "\n" for entrada in entradas)


def respuesta():
    uso = {"input_tokens": 200, "cache_read_input_tokens": contexto - 200}
    return {
        "type": "assistant",
        "isSidechain": False,
        "gitBranch": "umbrales",
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()),
        "message": {"model": "claude-opus-5-5", "usage": uso},
    }


def turno(peticion):
    global contexto
    gancho("UserPromptSubmit", prompt=peticion)
    transcribir({"type": "user", "message": {"role": "user", "content": peticion}}, respuesta())
    for herramienta, dato, segundos in PASOS:
        entrada = {"skill": dato} if herramienta == "Skill" else {"file_path": os.path.join(os.getcwd(), dato)}
        identificador = f"toolu_{uuid.uuid4().hex}"
        print(f"\x1b[32m●\x1b[0m \x1b[1m{herramienta}\x1b[0m({dato})", flush=True)
        gancho("PreToolUse", tool_name=herramienta, tool_input=entrada, tool_use_id=identificador)
        time.sleep(segundos * RITMO)
        gancho("PostToolUse", tool_name=herramienta, tool_input=entrada, tool_use_id=identificador)
        contexto += 2_300
        transcribir(respuesta())
    transcribir({"type": "ai-title", "aiTitle": t("Un umbral para cada puerto")}, {"type": "cost-state", "totalCostUSD": round(contexto / 60_000, 2)})
    gancho("Stop")
    print(f"\x1b[32m●\x1b[0m {t('Turno simulado: es una demostración, no hay ningún modelo y no se ha tocado ningún fichero.')}\n", flush=True)


print(f"\x1b[1m{t('Demostración de ManAgents')}\x1b[0m · {t('aquí se abriría Claude Code.')}\n")
resumen = argumento("--append-system-prompt-file")
if resumen:
    print(t("La sesión empezaría con este resumen ya cargado:") + "\n")
    with open(resumen, encoding="utf-8") as fichero:
        for linea in fichero:
            print(f"\x1b[2m│\x1b[0m {linea}", end="")
print(f"\n\x1b[2m{t('Escribe algo para ver un turno simulado, o /exit para cerrarla.')}\x1b[0m", flush=True)
gancho("SessionStart", source="resume" if argumento("--resume") else "startup")
if argumento("--resume") and transcripcion() and os.path.exists(transcripcion()):
    with open(transcripcion(), encoding="utf-8") as fichero:
        usos = [json.loads(linea).get("message", {}).get("usage") for linea in fichero]
    contexto = next((u["input_tokens"] + u["cache_read_input_tokens"] for u in reversed(usos) if u), contexto)
else:
    transcribir({"type": "attachment", "attachment": {"type": "skill_listing", "names": SKILLS, "isInitial": True}})
try:
    while (peticion := input("\x1b[36m>\x1b[0m ").strip()) != "/exit":
        if peticion:
            turno(peticion)
except (EOFError, KeyboardInterrupt):
    print()
