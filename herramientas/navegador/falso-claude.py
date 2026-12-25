#!/usr/bin/env python3
"""Hace de `claude` en las pruebas del navegador.

Pinta con colores, cuenta lo que recibe y sale con «q». Con «v» hace como que trabaja: lanza los
ganchos de sus ajustes (`--settings`) igual que Claude Code y escribe una transcripción de mentira,
para ver «En vivo» sin gastar un turno de verdad; deja un fichero a medio escribir, que «w» acaba. Con «c»
hace un `/clear`: sesión nueva, que apunta de cuál viene al escribir su transcripción (con «v»).
"""
import itertools
import json
import os
import re
import subprocess
import sys
import time
import tty
import uuid

# Sesiones en segundo plano de mentira: las de `MANAGENTS_FALSO_AGENTES` (un JSON como el de
# `claude agents --json`), que `rm` quita de la lista y `stop` deja paradas. Sin él, no hay ninguna.
AGENTES_FALSOS = os.environ.get("MANAGENTS_FALSO_AGENTES")
if sys.argv[1:2] in (["agents"], ["rm"], ["stop"]):
    lista = json.loads(open(AGENTES_FALSOS, encoding="utf-8").read()) if AGENTES_FALSOS and os.path.exists(AGENTES_FALSOS) else []
    if sys.argv[1] == "agents":
        print(json.dumps(lista))
        sys.exit(0)
    identificador = sys.argv[2] if len(sys.argv) > 2 else ""
    if not any(agente.get("id") == identificador for agente in lista):
        print(f"No background session {identificador}", file=sys.stderr)
        sys.exit(1)
    if sys.argv[1] == "rm":
        lista = [agente for agente in lista if agente.get("id") != identificador]
        print(f"removed {identificador}")
    else:
        for agente in lista:
            if agente.get("id") == identificador:
                agente.pop("pid", None)
                agente["state"] = "stopped"
    with open(AGENTES_FALSOS, "w", encoding="utf-8") as fichero:
        fichero.write(json.dumps(lista))
    sys.exit(0)


def argumento(nombre):
    return sys.argv[sys.argv.index(nombre) + 1] if nombre in sys.argv[:-1] else None


AJUSTES = argumento("--settings")
SESION = argumento("--session-id") or argumento("--resume") or "33333333-3333-4333-8333-333333333333"
TRANSCRIPCIONES = os.environ.get("MANAGENTS_FALSO_TRANSCRIPCIONES")
SKILLS = ["bitacora", "code-review", "superpowers:brainstorming", "frontend-design"] + [f"skill-{n}" for n in range(37)]
numeros = itertools.count(1)
origen = None  # la sesión de la que se viene con `/clear`, hasta que quede apuntada


def gancho(suceso, **mas):
    """Ejecuta los ganchos de ese suceso con el aviso por la entrada estándar, como Claude Code."""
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


def transcribir(*entradas):
    if not TRANSCRIPCIONES:
        return
    global origen
    with open(os.path.join(TRANSCRIPCIONES, f"{SESION}.jsonl"), "a", encoding="utf-8") as fichero:
        if origen:
            fichero.write(json.dumps({"type": "derived-from", "sessionId": SESION, "sessions": [{"id": origen, "via": "clear"}]}) + "\n")
            origen = None
        for entrada in entradas:
            fichero.write(json.dumps(entrada, ensure_ascii=False) + "\n")


def limpiar():
    global SESION, origen
    origen, SESION = SESION, str(uuid.uuid4())
    gancho("SessionStart", source="clear")
    decir(f"(clear) {SESION}")


def turno(contexto):
    transcribir(
        {
            "type": "assistant",
            "isSidechain": False,
            "gitBranch": "main",
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()),
            "message": {"model": "claude-opus-5-5", "usage": {"input_tokens": 200, "cache_read_input_tokens": contexto - 200}},
        }
    )


def decir(texto):
    os.write(1, (texto + "\r\n").encode())


def antes(herramienta, **entrada):
    identificador = f"toolu_{next(numeros)}"
    detalle = entrada.get("skill") or os.path.relpath(entrada["file_path"])
    decir(f"\x1b[32m●\x1b[0m \x1b[1m{herramienta}\x1b[0m({detalle})")
    gancho("PreToolUse", tool_name=herramienta, tool_input=entrada, tool_use_id=identificador)
    return herramienta, entrada, identificador


def despues(pendiente):
    herramienta, entrada, identificador = pendiente
    gancho("PostToolUse", tool_name=herramienta, tool_input=entrada, tool_use_id=identificador)


def usar(herramienta, **entrada):
    despues(antes(herramienta, **entrada))


def trabajar():
    """Un turno como el de la maqueta: lee, usa skills, edita y se queda escribiendo un fichero."""
    aqui = os.getcwd()
    decir("\x1b[2m>\x1b[0m mete la sesión dentro del panel, con el contexto, las skills y los archivos en vivo")
    gancho("UserPromptSubmit", prompt="mete la sesión dentro del panel")
    transcribir(
        {"type": "attachment", "attachment": {"type": "skill_listing", "names": SKILLS, "isInitial": True}},
        {"type": "attachment", "attachment": {"type": "model", "identity": {"modelId": "claude-opus-5-5", "marketingName": "Opus 5.5"}}},
        {"type": "user", "message": {"role": "user", "content": "una petición anterior"}},
    )
    turno(82_100)
    transcribir({"type": "user", "message": {"role": "user", "content": "mete la sesión dentro del panel"}})
    for ruta in ("docs/diseno.md", "managents/lanzador.py", "managents/sesiones.py"):
        usar("Read", file_path=f"{aqui}/{ruta}")
    usar("Skill", skill="frontend-design")
    for _ in range(3):
        usar("Edit", file_path=f"{aqui}/managents/servidor.py")
    usar("Edit", file_path=f"{aqui}/managents/web/app.js")
    usar("Skill", skill="superpowers:brainstorming")
    turno(84_200)
    return antes("Write", file_path=f"{aqui}/managents/terminal.py")


gancho("SessionStart", source="startup")
print("\x1b[1;32mfalso-claude listo\x1b[0m", " ".join(sys.argv[1:])[:200], flush=True)
print("\x1b[33mamarillo\x1b[0m \x1b[7minverso\x1b[0m \x1b[1mnegrita\x1b[0m", flush=True)
tty.setraw(0)
total = 0
pendiente = None
while True:
    datos = os.read(0, 65536)
    if not datos:
        break
    total += datos.count(b"x")
    if b"\r" in datos:
        os.write(1, f"total={total}\r\n".encode())
        total = 0
    if b"v" in datos and pendiente is None:
        pendiente = trabajar()
    if b"w" in datos and pendiente is not None:
        despues(pendiente)
        pendiente = None
        turno(86_900)
        gancho("Stop")
        decir("\x1b[32m●\x1b[0m Hecho.")
    if b"c" in datos:
        limpiar()
    if b"q" in datos:
        os.write(1, b"adios\r\n")
        sys.exit(3)
