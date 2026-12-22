"""La demostración (`managents --demo`): una bóveda y unas sesiones inventadas en una carpeta desechable.

Las notas y el `config.json` de ejemplo están en `managents/ejemplo/<idioma>/`: la demostración sale en el que haya al arrancar. Aquí se copian con sus huecos
rellenos (`{{proyectos}}`, y `{{hace:N}}`, la fecha de hace N días) y se inventan las sesiones, el
libro de coste y la cuota. Todas las rutas de la configuración caen dentro de la carpeta: ni se leen
ni se tocan los proyectos, la bóveda o las sesiones de quien la prueba.
"""

import json
import re
import shlex
import sys
import uuid
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

from managents import config, vivo
from managents.idioma import TEXTOS, actual, marca, t
from managents.libro import Libro
from managents.sesiones import carpeta_de_sesiones

EJEMPLO = Path(__file__).resolve().parent / "ejemplo"
_HACE = re.compile(r"\{\{hace:(\d+)\}\}")

# Proyecto → (título, horas que hace, contexto en tokens, coste en dólares, rama)
SESIONES = {
    "Faro": [
        (marca("Aviso cuando falta una lectura"), 20, 96_000, 3.42, "umbrales"),
        (marca("Avisos por correo"), 143, 312_000, 11.87, "main"),
        (marca("Leer la previsión de viento"), 310, 58_000, 1.96, "main"),
    ],
    "Marea": [
        (marca("Tabla de mareas de un año"), 98, 124_000, 4.10, "main"),
        (marca("Guardar la tabla sin conexión"), 170, 41_000, 0.88, "main"),
    ],
    "Imprenta": [(marca("Márgenes del cuaderno en A5"), 580, 73_000, 2.15, "main")],
}
# Lo gastado en sesiones que ya no están: (proyecto, días que hace, coste)
GASTADO_ANTES = [("Faro", 40, 9.30), ("Faro", 72, 6.05), ("Marea", 45, 3.20), ("Imprenta", 65, 5.75)]
FICHEROS = {
    "Faro/index.html": marca(
        '<!doctype html><html lang="es"><meta charset="utf-8"><title>Faro</title><h1>Faro</h1><p>Viento: 14 nudos. Sin avisos.</p></html>\n'
    ),
    "Faro/faro/avisos.py": "UMBRAL = 25  # nudos\n\n\ndef decidir(viento):\n    return viento is None or viento >= UMBRAL\n",
    "Marea/marea.js": "export const altura = (hora) => 2 + 1.5 * Math.cos((2 * Math.PI * hora) / 12.42);\n",
    "Imprenta/imprenta.py": 'PAPELES = {"A5": (148, 210), "A6": (105, 148)}\n',
    "Prototipo/README.md": marca("# Prototipo\n\nUna carpeta que aún no tiene ficha en la bóveda.\n"),
}


def preparar(raiz, ahora):
    """Monta la demostración en `raiz`. Devuelve (configuración, ruta del `claude` de mentira)."""
    raiz = Path(raiz)
    rutas = {clave: raiz / clave for clave in config._RUTAS}
    rutas |= {"boveda": raiz / "Boveda", "proyectos": raiz / "Projects", "sesiones": raiz / "claude" / "projects"}
    configuracion = replace(config.cargar(EJEMPLO / actual() / "config.json"), **rutas)
    _copiar_boveda(configuracion, ahora)
    for relativa, texto in FICHEROS.items():
        _escribir(configuracion.proyectos / relativa, t(texto))
    _inventar_sesiones(configuracion, ahora)
    _inventar_gasto(configuracion, ahora)
    return configuracion, str(_claude(raiz, configuracion.sesiones))


def _escribir(ruta, texto):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(texto, encoding="utf-8")


def _copiar_boveda(configuracion, ahora):
    origen = EJEMPLO / actual() / "Boveda"
    for nota in origen.rglob("*.md"):
        texto = nota.read_text(encoding="utf-8").replace("{{proyectos}}", str(configuracion.proyectos))
        texto = _HACE.sub(lambda hueco: (ahora - timedelta(days=int(hueco[1]))).date().isoformat(), texto)
        _escribir(configuracion.boveda / nota.relative_to(origen), texto)


def _inventar_sesiones(configuracion, ahora):
    for proyecto, lista in SESIONES.items():
        carpeta = carpeta_de_sesiones(configuracion.proyectos / proyecto, configuracion.sesiones)
        for titulo, horas, contexto, coste, rama in lista:
            cuando = (ahora - timedelta(hours=horas)).timestamp()
            entradas = [
                {"type": "ai-title", "aiTitle": t(titulo)},
                {
                    "type": "assistant",
                    "isSidechain": False,
                    "timestamp": _en_utc(cuando),
                    "gitBranch": rama,
                    "message": {"usage": {"input_tokens": 500, "cache_read_input_tokens": contexto - 500}},
                },
                {"type": "cost-state", "totalCostUSD": coste},
            ]
            _escribir(carpeta / f"{uuid.uuid4()}.jsonl", "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entradas))


def _en_utc(instante):
    return datetime.fromtimestamp(instante, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _inventar_gasto(configuracion, ahora):
    libro = Libro(configuracion.datos / "libro.jsonl")
    for proyecto, dias, coste in GASTADO_ANTES:
        libro.anotar(proyecto, "claude-code", str(uuid.uuid4()), coste, None, (ahora - timedelta(days=dias)).timestamp())
    instante = ahora.timestamp()
    cuota = {
        "five_hour": {"used_percentage": 38, "resets_at": instante + 2.5 * 3600},
        "seven_day": {"used_percentage": 21, "resets_at": instante + 4 * 86400},
        "t": instante,
    }
    _escribir(vivo.fichero_de_cuota(configuracion.cache), json.dumps(cuota))


def _claude(raiz, sesiones):
    """Un ejecutable propio: al instalar el paquete se puede perder el permiso de ejecución."""
    ruta = raiz / "claude-de-mentira"
    orden = shlex.join([sys.executable, str(EJEMPLO / "claude.py")])
    entorno = f"MANAGENTS_DEMO_SESIONES={shlex.quote(str(sesiones))} MANAGENTS_DEMO_TEXTOS={shlex.quote(str(TEXTOS / f'{actual()}.json'))}"
    _escribir(ruta, f'#!/bin/sh\nexport {entorno}\nexec {orden} "$@"\n')
    ruta.chmod(0o755)
    return ruta
