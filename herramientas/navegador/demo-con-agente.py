#!/usr/bin/env python3
"""`gestor --demo` con un agente autónomo simulado, para grabar las animaciones del README.

El modelo es de mentira; lo demás es de verdad, en la carpeta temporal de la demostración: el
worktree, los ficheros, las pruebas que pasa, el commit y las notas que deja. Así el registro y el
informe que se graban los escribe el Gestor con lo que encuentra. Sin argumentos arranca el panel; con
ellos hace de `claude`.
"""

import json
import os
import re
import shlex
import subprocess
import sys
import time
import uuid
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
RAIZ = Path(os.environ.get("GESTOR_DEMO_RAIZ", "/no-existe"))
PRUEBA = '''import pathlib
import unittest


class Pagina(unittest.TestCase):
    def test_ensena_la_hora_de_la_ultima_lectura(self):
        pagina = pathlib.Path("index.html").read_text(encoding="utf-8")
        self.assertIn('<time datetime="08:40">08:40</time>', pagina)
'''


def arrancar():
    from gestor import agentes, demo, servidor

    preparar = demo.preparar

    def con_agente(raiz, ahora):
        configuracion, claude = preparar(raiz, ahora)
        repo = configuracion.proyectos / "Faro"
        (repo / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")
        for orden in (["init", "-q", "-b", "main"], ["config", "user.name", "Demo"], ["config", "user.email", "demo@example.com"],
                      ["add", "."], ["commit", "-q", "-m", "Faro"]):
            subprocess.run(["git", "-C", str(repo), *orden], check=True)
        ruta = Path(raiz) / "claude-con-agente"
        ruta.write_text(
            f"#!/bin/sh\nexport GESTOR_DEMO_RAIZ={shlex.quote(str(raiz))} GESTOR_DEMO_CLAUDE={shlex.quote(claude)}\n"
            f'exec {shlex.join([sys.executable, str(Path(__file__).resolve())])} "$@"\n', encoding="utf-8")
        ruta.chmod(0o755)
        return configuracion, str(ruta)

    demo.preparar = con_agente
    agentes.orden_de_tope = lambda *_: ["true"]  # el agente simulado acaba solo: sin temporizador de systemd
    servidor.main(["--demo", "--no-abrir"])


def apuntar(agente):
    provisional = RAIZ / "agente.tmp"
    provisional.write_text(json.dumps([agente], ensure_ascii=False), encoding="utf-8")
    provisional.replace(RAIZ / "agente.json")


def lanzar(argumentos):
    def valor(nombre):
        return argumentos[argumentos.index(nombre) + 1]

    agente = {
        "id": uuid.uuid4().hex[:8], "kind": "background", "state": "working", "pid": 1, "startedAt": int(time.time() * 1000),
        "sessionId": str(uuid.uuid4()), "name": valor("-n"), "cwd": str(Path.cwd() / ".claude" / "worktrees" / valor("-w")),
    }
    apuntar(agente)
    subprocess.Popen([sys.executable, __file__, "trabajar", valor("--append-system-prompt-file"), argumentos[-1]],
                     start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"backgrounded · {agente['id']} · {agente['name']}")


def trabajar(instrucciones, encargo):
    agente = json.loads((RAIZ / "agente.json").read_text(encoding="utf-8"))[0]
    worktree, repo = Path(agente["cwd"]), Path.cwd()
    reglas = Path(instrucciones).read_text(encoding="utf-8")
    afirmaciones, bitacora, informe, tareas = (Path(re.search(patron, reglas)[1]) for patron in (
        r"escribe en `([^`]+)`", r"añade en `([^`]+)`", r"Informe → `([^`]+)`", r"en `([^`]+)` cambia"))
    base = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    rama = f"worktree-{worktree.name}"
    subprocess.run(["git", "worktree", "add", "-q", "-b", rama, str(worktree)], check=True)
    transcripcion = RAIZ / "claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(worktree)) / f"{agente['sessionId']}.jsonl"
    transcripcion.parent.mkdir(parents=True)
    inicio = time.time()

    def apunta(tipo, **mas):
        ahora = time.time()
        marca = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(ahora)) + f".{int(ahora % 1 * 1000):03d}Z"
        with transcripcion.open("a", encoding="utf-8") as fichero:
            fichero.write(json.dumps({"type": tipo, "timestamp": marca, **mas}, ensure_ascii=False) + "\n")

    def dice(texto):
        apunta("assistant", message={"content": [{"type": "text", "text": texto}]})
        time.sleep(0.9)

    def usa(nombre, entrada, hacer=lambda: ""):
        clave = uuid.uuid4().hex
        apunta("assistant", message={"content": [{"type": "tool_use", "id": clave, "name": nombre, "input": entrada}]})
        time.sleep(0.9)
        salida = hacer()
        codigo, texto = salida if isinstance(salida, tuple) else (0, salida)
        apunta("user", toolUseResult={"stdout": texto}, message={"content": [{
            "type": "tool_result", "tool_use_id": clave, "is_error": codigo != 0, "content": f"Exit code {codigo}\n{texto}" if codigo else texto}]})

    def ejecuta(orden):
        def hacer():
            r = subprocess.run(orden, shell=True, cwd=worktree, capture_output=True, text=True, check=False)
            return r.returncode, r.stdout + r.stderr
        usa("Bash", {"command": orden}, hacer)

    def escribe(herramienta, relativa, texto):
        ruta = worktree / relativa
        ruta.parent.mkdir(exist_ok=True)
        usa(herramienta, {"file_path": str(ruta)}, lambda: ruta.write_text(texto, encoding="utf-8") and "")

    apunta("worktree-state", worktreeSession={"originalHeadCommit": base, "worktreeBranch": rama, "worktreePath": str(worktree), "originalBranch": "main"})
    apunta("user", message={"content": encargo})
    dice("Miro la página y escribo primero la prueba.")
    usa("Read", {"file_path": str(worktree / "index.html")})
    escribe("Write", "tests/test_pagina.py", PRUEBA)
    probar = "python3 -m unittest tests/test_pagina.py"
    ejecuta(probar)
    dice("Falla, como debe: la hora aún no está. La añado.")
    pagina = (worktree / "index.html").read_text(encoding="utf-8")
    escribe("Edit", "index.html", pagina.replace("</p></html>", '</p><p>Última lectura: <time datetime="08:40">08:40</time></p></html>'))
    ejecuta(probar)
    ejecuta("git add index.html tests/test_pagina.py && git commit -q -m 'Página: hora de la última lectura'")
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=worktree, capture_output=True, text=True, check=True).stdout.strip()
    afirmaciones.write_text(json.dumps({"afirmaciones": [
        {"afirmacion": "La página enseña la hora de la última lectura", "orden": probar},
        {"afirmacion": "El cambio y su prueba están en la rama", "commit": commit},
        {"afirmacion": "La hora se lee bien en el móvil"},
    ], "pendiente": ["Tomar la hora de la lectura real: ahora es fija"]}, ensure_ascii=False), encoding="utf-8")
    titulo = agente["name"].split(" · ")[-1]
    entrada = (f"## {date.today().isoformat()} · Agente · {titulo}\n\n- Hecho: la página enseña la hora de la última lectura, con su prueba.\n"
               f"- Informe → `{informe}`\n- Rama y commit: `{rama}` · `{commit}`\n\n")
    bitacora.write_text(re.sub(r"(?m)^## ", lambda _: entrada + "## ", bitacora.read_text(encoding="utf-8"), count=1), encoding="utf-8")
    tareas.write_text("".join(
        linea.replace("#auto", "#revisar") if titulo in linea else linea
        for linea in tareas.read_text(encoding="utf-8").splitlines(keepends=True)), encoding="utf-8")
    dice("Hecho: la prueba pasa y el cambio está en mi rama.")
    apunta("cost-state", totalCostUSD=0.18, totalDuration=int((time.time() - inicio) * 1000))
    apunta("system", subtype="turn_duration")
    agente.pop("pid")
    apuntar({**agente, "state": "done"})


if len(sys.argv) == 1:
    arrancar()
elif sys.argv[1] == "trabajar":
    trabajar(*sys.argv[2:])
elif sys.argv[1] == "agents":
    lista = RAIZ / "agente.json"
    print(lista.read_text(encoding="utf-8") if lista.exists() else "[]")
elif "--bg" in sys.argv:
    lanzar(sys.argv[1:])
else:
    os.execv(os.environ["GESTOR_DEMO_CLAUDE"], [os.environ["GESTOR_DEMO_CLAUDE"], *sys.argv[1:]])
