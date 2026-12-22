"""Cuota y tokens de Codex, leídos de los registros de sus sesiones.

Codex guarda un `rollout-*.jsonl` por sesión en `<CODEX_HOME>/sessions/AAAA/MM/DD/`. Sus eventos
`token_count` traen el total acumulado de tokens y, a veces, `rate_limits` con dos ventanas:
`primary` (la de 5 horas) y `secondary` (la semanal), cada una con `used_percent` y `resets_at`.

El formato sale de lo que cuentan quienes lo han leído, no de la documentación de Codex, y cambia
entre versiones: lo que no se reconoce se dice en la nota, sin inventar. El dato es tan fresco como
la última actividad de Codex.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from managents.cuota import Cuota, Ventana
from managents.idioma import t

COLA = 1_048_576  # bytes del final de un registro que se leen: ahí está lo último
CABEZA = 65_536  # bytes del principio: ahí está `session_meta`
RECIENTES = 8  # registros que se miran, del más nuevo al más viejo, buscando una cuota


@dataclass(frozen=True)
class UsoCodex:
    sesion: str
    proyecto_ruta: str
    tokens: int
    instante: float


def _registros(home):
    carpeta = Path(home) / "sessions"
    try:
        hallados = [ruta for ruta in carpeta.glob("*/*/*/rollout-*.jsonl") if ruta.is_file()]
    except OSError:
        return []
    return sorted(hallados, key=lambda ruta: ruta.stat().st_mtime, reverse=True)


def _cola(ruta):
    with ruta.open("rb") as fichero:
        tamano = fichero.seek(0, 2)
        fichero.seek(max(0, tamano - COLA))
        contenido = fichero.read().decode("utf-8", errors="replace")
    lineas = contenido.splitlines()
    return lineas[1:] if tamano > COLA and lineas else lineas  # la primera puede venir cortada


def _eventos(lineas):
    """Los eventos que se leen, del último al primero; las líneas rotas se saltan."""
    for linea in reversed(lineas):
        try:
            evento = json.loads(linea)
        except ValueError:
            continue
        if isinstance(evento, dict):
            yield evento


def _carga(evento):
    carga = evento.get("payload")
    return carga if isinstance(carga, dict) and carga.get("type") == "token_count" else None


def _numero(valor):
    return valor if isinstance(valor, (int, float)) and not isinstance(valor, bool) else None


def _ventana(dato):
    if not isinstance(dato, dict):
        return None
    uso, reinicio = _numero(dato.get("used_percent")), _numero(dato.get("resets_at"))
    return None if uso is None or reinicio is None else Ventana(float(uso), float(reinicio))


def leer_cuota(home, ahora):
    """La cuota del último `token_count` con `rate_limits` de los registros más recientes."""
    registros = _registros(home)
    if not registros:
        return Cuota(None, None, None, t("No hay sesiones de Codex en {carpeta}.", carpeta=Path(home) / 'sessions'))
    reconocida = False
    for ruta in registros[:RECIENTES]:
        try:
            lineas = _cola(ruta)
        except OSError:
            continue
        for evento in _eventos(lineas):
            carga = _carga(evento)
            limites = carga.get("rate_limits") if carga else None
            if not isinstance(limites, dict):
                continue
            cinco, semana = _ventana(limites.get("primary")), _ventana(limites.get("secondary"))
            if cinco is None and semana is None:
                reconocida = True
                continue
            return Cuota(cinco, semana, ruta.stat().st_mtime, None)
    if reconocida:
        return Cuota(None, None, None, t("Codex ha cambiado el formato de rate_limits: ManAgents no lo reconoce."))
    return Cuota(None, None, None, t("Los registros de Codex no traen rate_limits (¿otro plan o modo exec?)."))


_usos = {}  # ruta → ((tamaño, mtime), UsoCodex o None): un registro que no ha cambiado no se relee


def _leer_uso(ruta):
    with ruta.open("rb") as fichero:
        cabeza = fichero.read(CABEZA).decode("utf-8", errors="replace").splitlines()
    lineas = _cola(ruta)
    instante = ruta.stat().st_mtime
    meta = None
    for crudo in cabeza[:-1] if len(cabeza) > 1 else cabeza:
        try:
            evento = json.loads(crudo)
        except ValueError:
            continue
        if isinstance(evento, dict) and evento.get("type") == "session_meta":
            meta = evento.get("payload")
            break
    if not isinstance(meta, dict) or not isinstance(meta.get("cwd"), str):
        return None
    tokens = None
    for evento in _eventos(lineas):
        carga = _carga(evento)
        info = carga.get("info") if carga else None
        total = info.get("total_token_usage") if isinstance(info, dict) else None
        tokens = _numero(total.get("total_tokens")) if isinstance(total, dict) else None
        if tokens is not None:
            break
    if tokens is None:
        return None
    return UsoCodex(str(meta.get("id") or ruta.stem), meta["cwd"], int(tokens), instante)


def uso_de_sesiones(home):
    """Tokens acumulados de cada sesión de Codex y la carpeta donde trabajó."""
    usos = []
    for ruta in _registros(home):
        try:
            estado = ruta.stat()
            clave = (estado.st_size, estado.st_mtime_ns)
            guardado = _usos.get(ruta)
            if guardado is None or guardado[0] != clave:
                guardado = (clave, _leer_uso(ruta))
                _usos[ruta] = guardado
        except OSError:
            continue
        if guardado[1] is not None:
            usos.append(guardado[1])
    return usos
