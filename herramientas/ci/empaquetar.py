#!/usr/bin/env python3
"""Hace la descarga de la aplicación de escritorio con el programa ya compilado (`cargo build --release --locked`).

    python3 herramientas/ci/empaquetar.py CARPETA

Deja en CARPETA `managents-escritorio-VERSION-linux-x86_64.tar.gz` y su suma SHA-256. Dentro van el programa, el
instalador, el icono, la entrada del menú y las licencias, también las de las bibliotecas de Rust que lleva dentro.
"""

import hashlib
import json
import platform
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
ESCRITORIO = RAIZ / "escritorio"
LICENCIAS = ("license", "licence", "copying", "notice", "copyright")


def dependencias():
    """Los paquetes de Rust que acaban en el programa: ni los de compilar ni los de probar."""
    orden = ["cargo", "metadata", "--format-version=1", "--locked", f"--filter-platform={platform.machine()}-unknown-linux-gnu"]
    datos = json.loads(subprocess.check_output(orden, cwd=ESCRITORIO))
    nodos = {nodo["id"]: nodo for nodo in datos["resolve"]["nodes"]}
    vistos, quedan = set(), [datos["resolve"]["root"]]
    while quedan:
        actual = quedan.pop()
        if actual in vistos:
            continue
        vistos.add(actual)
        normales = [d["pkg"] for d in nodos[actual]["deps"] if any(tipo["kind"] is None for tipo in d["dep_kinds"])]
        quedan += normales
    propio = datos["resolve"]["root"]
    paquetes = [paquete for paquete in datos["packages"] if paquete["id"] in vistos and paquete["id"] != propio]
    return propio, sorted(paquetes, key=lambda paquete: (paquete["name"], paquete["version"])), datos


def licencias_de_rust(paquetes):
    partes = ["Bibliotecas de Rust que lleva dentro el programa.\nRust libraries built into the program.\n"]
    for paquete in paquetes:
        partes.append(f"\n{'=' * 78}\n{paquete['name']} {paquete['version']} · {paquete['license']} · {paquete['repository']}\n")
        carpeta = Path(paquete["manifest_path"]).parent
        for fichero in sorted(carpeta.iterdir()):
            if fichero.is_file() and fichero.name.lower().startswith(LICENCIAS):
                partes.append(f"\n{fichero.read_text(encoding='utf-8', errors='replace')}\n")
    return "".join(partes)


def empaquetar(destino):
    propio, paquetes, datos = dependencias()
    version = next(paquete["version"] for paquete in datos["packages"] if paquete["id"] == propio)
    nombre = f"managents-escritorio-{version}-linux-{platform.machine()}"
    destino.mkdir(parents=True, exist_ok=True)
    fichero = destino / f"{nombre}.tar.gz"

    def de_nadie(dato):
        dato.uid = dato.gid = 0
        dato.uname = dato.gname = ""
        return dato

    with tempfile.TemporaryDirectory() as carpeta, tarfile.open(fichero, "w:gz") as paquete:
        de_rust = Path(carpeta) / "LICENSE-rust.txt"
        de_rust.write_text(licencias_de_rust(paquetes), encoding="utf-8")
        for origen, sitio in [
            (ESCRITORIO / "target/release/managents-escritorio", "managents-escritorio"),
            (ESCRITORIO / "instalar.sh", "instalar.sh"),
            (RAIZ / "LICENSE", "LICENSE"),
            (de_rust, "LICENSE-rust.txt"),
            *((uno, f"recursos/{uno.name}") for uno in sorted((ESCRITORIO / "recursos").iterdir()) if uno.suffix != ".ttf"),
        ]:
            paquete.add(origen, f"{nombre}/{sitio}", filter=de_nadie)
    suma = hashlib.sha256(fichero.read_bytes()).hexdigest()
    Path(f"{fichero}.sha256").write_text(f"{suma}  {fichero.name}\n")
    return fichero


if __name__ == "__main__":
    print(empaquetar(Path(sys.argv[1])))
