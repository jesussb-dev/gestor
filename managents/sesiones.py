"""Índice de las sesiones de Claude Code de un proyecto.

Cada sesión es un `.jsonl` que puede pesar cientos de megas. El título, el coste y el uso del
último turno están siempre cerca del final, así que solo se lee la cola del fichero.
"""

import json
import re
import shutil
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

VENTANA = 262_144
VENTANA_MAXIMA = 16 * VENTANA
CABECERA = 65_536  # al principio del registro va de qué sesión viene

_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_ID_DE_OPENCODE = re.compile(r"ses_[0-9A-Za-z]{10,64}")
_cache = {}


@dataclass
class Sesion:
    id: str
    titulo: str
    fecha: str
    contexto: int | None
    coste: float | None
    rama: str
    tamano: int
    herramienta: str = "claude-code"  # la que la guardó: con ella se reanuda
    hilo: str = ""  # la primera de las que enlaza `/clear`; ella misma, si no viene de otra

    def __post_init__(self):
        self.hilo = self.hilo or self.id


def es_id(texto):
    return isinstance(texto, str) and bool(_ID.match(texto))


def es_id_de_opencode(texto):
    """Identificador de sesión de OpenCode (`ses_…`): seguro de pasar como argumento de `-s`."""
    return isinstance(texto, str) and bool(_ID_DE_OPENCODE.fullmatch(texto))


def carpeta_de_sesiones(ruta_proyecto, base=None):
    """Carpeta donde Claude Code guarda las sesiones abiertas en `ruta_proyecto`."""
    base = Path(base) if base else Path.home() / ".claude" / "projects"
    return base / re.sub(r"[^A-Za-z0-9]", "-", str(ruta_proyecto))


def borrar(carpeta, sesion, raiz):
    """Borra una conversación de Claude Code de `carpeta`: su `.jsonl`, la carpeta con su nombre
    (subagentes, resultados largos, título) y lo que guarda aparte en `raiz` (`~/.claude`):
    `file-history/<id>` y `session-env/<id>`. Sin el `.jsonl`, `claude --resume` ya no la encuentra.
    Devuelve si estaba. El historial de lo tecleado (`history.jsonl`) es de Claude Code y no se toca."""
    if not es_id(sesion):
        raise ValueError("Eso no es el identificador de una sesión.")
    fichero = Path(carpeta) / f"{sesion}.jsonl"
    if not fichero.is_file():
        return False
    fichero.unlink()
    for resto in (Path(carpeta) / sesion, Path(raiz) / "file-history" / sesion, Path(raiz) / "session-env" / sesion):
        if resto.is_dir() and not resto.is_symlink():
            shutil.rmtree(resto)
    return True


def carpetas_de_worktrees(ruta_proyecto, base=None):
    """Carpetas de las sesiones abiertas en los worktrees del proyecto (`<ruta>/.claude/worktrees/…`,
    donde trabajan los agentes autónomos): la del proyecto seguida de `--claude-worktrees-`."""
    principal = carpeta_de_sesiones(ruta_proyecto, base)
    return sorted(ruta for ruta in principal.parent.glob(f"{principal.name}--claude-worktrees-*") if ruta.is_dir())


def _cola(ruta, tamano, cuanto):
    """Entradas completas de los últimos `cuanto` bytes del registro."""
    inicio = max(0, tamano - cuanto)
    with open(ruta, "rb") as fichero:
        fichero.seek(inicio)
        lineas = fichero.read().split(b"\n")
    if inicio:
        lineas = lineas[1:]
    for linea in lineas:
        if not linea.strip():
            continue
        try:
            entrada = json.loads(linea)
        except ValueError:
            continue
        if isinstance(entrada, dict):
            yield entrada


def ultimas_entradas(ruta, cuanto=VENTANA):
    """Entradas completas de los últimos `cuanto` bytes de la transcripción de una sesión."""
    return _cola(ruta, Path(ruta).stat().st_size, cuanto)


def leer_sesion(ruta):
    ruta = Path(ruta)
    estado = ruta.stat()
    tamano = estado.st_size
    cuanto = VENTANA
    while True:
        hallado = _extraer(_cola(ruta, tamano, cuanto))
        if hallado["contexto"] is not None or cuanto >= tamano or cuanto >= VENTANA_MAXIMA:
            break
        cuanto *= 4

    titulo = hallado["a_mano"] or hallado["de_la_ia"] or hallado["ultimo_mensaje"] or ""
    fecha = hallado["fecha"] or datetime.fromtimestamp(estado.st_mtime, timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%S.000Z"
    )
    return Sesion(
        id=ruta.stem,
        titulo=" ".join(titulo.split()),
        fecha=fecha,
        contexto=hallado["contexto"],
        coste=hallado["coste"],
        rama=hallado["rama"] or "",
        tamano=tamano,
    )


def _de_las_que_viene(ruta):
    """Las sesiones de las que sale esta con `/clear`, la más cercana primero. Claude Code lo apunta al
    empezar el registro (`derived-from`); las compactadas y las reanudadas también salen ahí, y no cuentan."""
    with open(ruta, "rb") as fichero:
        lineas = fichero.read(CABECERA).split(b"\n")
    for linea in lineas:
        if b'"derived-from"' not in linea:
            continue
        try:
            entrada = json.loads(linea)
        except ValueError:
            continue
        if not isinstance(entrada, dict) or entrada.get("type") != "derived-from" or not isinstance(entrada.get("sessions"), list):
            continue
        anteriores = [una for una in entrada["sessions"] if isinstance(una, dict) and una.get("via") == "clear"]
        return [una["id"] for una in anteriores if es_id(una.get("id")) and una["id"] != Path(ruta).stem]
    return []


def _hilo(sesion, vienen):
    """La primera sesión de la cadena de `/clear`, aunque ya esté borrada: así el hilo no cambia de nombre."""
    vistas = {sesion}
    while vienen.get(sesion):
        anterior = next((una for una in vienen[sesion] if una in vienen), vienen[sesion][0])
        if anterior in vistas:
            break
        vistas.add(anterior)
        sesion = anterior
    return sesion


def planetas(las_sesiones):
    """Un planeta por hilo: con `/clear` sigue siendo el mismo. Enseña su sesión más reciente (`sesion`) y lo
    que han costado todas. `las_sesiones`, la más reciente primero."""
    hilos = {}
    for sesion in las_sesiones:
        hilos.setdefault(sesion.hilo, []).append(sesion)
    lista = []
    for hilo, suyas in hilos.items():
        costes = [sesion.coste for sesion in suyas if sesion.coste is not None]
        lista.append({
            "id": hilo,
            "sesion": suyas[0].id,
            "titulo": suyas[0].titulo,
            "contexto": suyas[0].contexto,
            "coste": sum(costes) if costes else None,
            "sesiones": len(suyas),
        })
    return lista


def contexto_de(entrada):
    """Tokens de contexto del turno de una entrada `assistant` del hilo principal; si no, None."""
    if entrada.get("type") != "assistant" or entrada.get("isSidechain"):
        return None
    mensaje = entrada.get("message")
    uso = mensaje.get("usage") if isinstance(mensaje, dict) else None
    if not isinstance(uso, dict):
        return None
    return sum(
        uso.get(clave) or 0 for clave in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    )


def _extraer(entradas):
    hallado = dict.fromkeys(["a_mano", "de_la_ia", "ultimo_mensaje", "fecha", "contexto", "coste", "rama"])
    for entrada in entradas:
        tipo = entrada.get("type")
        if isinstance(entrada.get("timestamp"), str):
            hallado["fecha"] = entrada["timestamp"]
        if tipo == "custom-title":
            hallado["a_mano"] = entrada.get("customTitle")
        elif tipo == "ai-title":
            hallado["de_la_ia"] = entrada.get("aiTitle")
        elif tipo == "last-prompt":
            hallado["ultimo_mensaje"] = entrada.get("lastPrompt")
        elif tipo == "cost-state":
            hallado["coste"] = entrada.get("totalCostUSD")
        elif tipo == "assistant":
            contexto = contexto_de(entrada)
            if contexto:
                hallado["contexto"] = contexto
                hallado["rama"] = entrada.get("gitBranch")
    return hallado


def listar(carpeta):
    """Sesiones de una carpeta de Claude Code, de la más reciente a la más antigua."""
    carpeta = Path(carpeta)
    if not carpeta.is_dir():
        return []
    sesiones, vienen = [], {}
    for ruta in carpeta.glob("*.jsonl"):
        if not (es_id(ruta.stem) and ruta.is_file()):
            continue
        estado = ruta.stat()
        clave = (estado.st_size, estado.st_mtime_ns)
        guardada = _cache.get(ruta)
        if not guardada or guardada[0] != clave:
            guardada = (clave, leer_sesion(ruta), _de_las_que_viene(ruta))
            _cache[ruta] = guardada
        sesiones.append(guardada[1])
        vienen[ruta.stem] = guardada[2]
    sesiones = [replace(sesion, hilo=_hilo(sesion.id, vienen)) for sesion in sesiones]
    return sorted(sesiones, key=lambda s: s.fecha, reverse=True)
