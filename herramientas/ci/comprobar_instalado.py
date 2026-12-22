"""Comprueba el `managents` instalado (el del PATH, no el del repo) arrancando su demostración.

Mira que se sirva cada fichero de la web, que se lean los proyectos, que se abra una sesión y que al
parar no quede su carpeta. Uso: comprobar_instalado.py [ruta del ejecutable]
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
WEB = REPO / "managents" / "web"
SERVIDOS = {".html", ".js", ".css", ".woff2"}


def exigir(condicion, mensaje):
    if not condicion:
        sys.exit(f"MAL: {mensaje}")


def comprobar(direccion, llave):
    def pedir(ruta, datos=None):
        cuerpo = None if datos is None else json.dumps(datos).encode()
        cabeceras = {"X-ManAgents-Token": llave, "Content-Type": "application/json", "Origin": direccion}
        with urllib.request.urlopen(urllib.request.Request(direccion + ruta, cuerpo, cabeceras), timeout=20) as respuesta:
            return respuesta.read()

    ficheros = [ruta for ruta in WEB.rglob("*") if ruta.suffix in SERVIDOS]
    exigir(ficheros, f"no hay web en {WEB}")
    for ruta in ficheros:
        relativa = ruta.relative_to(WEB).as_posix()
        if relativa != "index.html":  # sus textos los pone el servidor: se mira aparte, con cada idioma
            exigir(pedir(f"/{relativa}") == ruta.read_bytes(), f"/{relativa} no es el del repo")
    print(f"web: {len(ficheros)} ficheros, iguales que los del repo")

    for idioma, texto in (("es", "Buscar tareas y sesiones"), ("en", "Search tasks and sessions")):
        pedir("/api/idioma", {"idioma": idioma})
        pagina = pedir("/index.html").decode()
        exigir(f'<html lang="{idioma}">' in pagina and texto in pagina and "{{" not in pagina, f"la página no sale en «{idioma}»")
        exigir(f'IDIOMA = "{idioma}"' in pedir("/textos.js").decode(), f"los textos no salen en «{idioma}»")
    print("idiomas: es, en")

    nombres = [proyecto["nombre"] for proyecto in json.loads(pedir("/api/proyectos"))["proyectos"]]
    exigir("Faro" in nombres, f"faltan los proyectos de la demostración: {nombres}")
    print(f"proyectos: {', '.join(nombres)}")

    terminal = json.loads(pedir("/api/sesion", {"proyecto": "Faro"})).get("terminal")
    exigir(terminal and terminal["proyecto"] == "Faro", "no se abrió la sesión")
    print("sesión: abierta")


def main():
    ejecutable = sys.argv[1] if len(sys.argv) > 1 else shutil.which("managents")
    exigir(ejecutable, "no hay ningún `managents` en el PATH")
    real = Path(ejecutable).resolve()
    exigir(not real.is_relative_to(REPO), f"{ejecutable} es el del repo ({real}), no uno instalado")
    with tempfile.TemporaryDirectory() as temporal:
        proceso = subprocess.Popen(
            [ejecutable, "--demo", "--no-abrir"], cwd=temporal, env={**os.environ, "TMPDIR": temporal},
            stdout=subprocess.PIPE, text=True,
        )
        limite = threading.Timer(60, proceso.kill)  # si se queda colgado, que la lectura de abajo acabe
        limite.start()
        try:
            enlace = None
            for linea in proceso.stdout:
                enlace = re.search(r"(http://127\.0\.0\.1:\d+)/#t=([\w-]+)", linea)
                if enlace:
                    break
            exigir(enlace, "no arrancó")
            comprobar(*enlace.groups())
            proceso.terminate()
            proceso.communicate(timeout=20)
        finally:
            limite.cancel()
            proceso.kill()
        exigir(not list(Path(temporal).glob("managents-demo-*")), "al parar quedó la carpeta de la demostración")
    print("parada: limpia")


main()
