"""La base de OpenCode (SQLite), leída en solo lectura: las sesiones de una carpeta y lo gastado.

Comprobado con 1.19.6 (`docs/herramientas/opencode.md` · «Sesiones, contexto y coste»). `session list` solo da las del
proyecto de la carpeta desde la que se lanza y arranca Node en cada llamada; la base tiene lo mismo
para todas las carpetas y se lee en milisegundos. Solo se consultan las tablas `session`, `message` y
`part` (lo que hizo cada sesión, para el informe de los agentes): la base guarda también cuentas y
credenciales, que ManAgents no mira.
"""

import json

import contextlib
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from managents.herramientas.base import FalloDeHerramienta
from managents.idioma import t
from managents.sesiones import Sesion

BASE = "opencode.db"
# Lo que puede salir de una base con otro esquema o con valores de otro tipo: nunca debe tumbar el panel.
_ILEGIBLE = (sqlite3.Error, TypeError, ValueError, OverflowError, OSError)

# Las de primer nivel (las de subagentes tienen madre) y sin archivar. El `cost` de una sesión no
# incluye el de sus subagentes: se suma el de todas las que cuelgan de ella. `UNION` (y no `UNION ALL`)
# para que un ciclo en la base no dé vueltas sin fin.
_SESIONES = """
WITH RECURSIVE familia(raiz, id) AS (
  SELECT id, id FROM session WHERE directory IN (?, ?) AND parent_id IS NULL AND time_archived IS NULL
  UNION
  SELECT f.raiz, h.id FROM familia f JOIN session h ON h.parent_id = f.id
)
SELECT s.id, s.title, s.cost, s.time_updated,
  (SELECT sum(h.cost) FROM familia f JOIN session h ON h.id = f.id
   WHERE f.raiz = s.id AND f.id <> s.id AND typeof(h.cost) IN ('integer', 'real'))
FROM session s WHERE s.id IN (SELECT raiz FROM familia)
ORDER BY s.time_updated DESC
"""

# El contexto de cada sesión: el de su última respuesta acabada del asistente que lo trae (una puede
# acabar con 0). Va de la más reciente hacia atrás por el índice de OpenCode y para en la primera que
# vale, sin leer el resto. El CASE evita leer un `data` que no es JSON.
_CONTEXTOS = """
SELECT s.id, (
  SELECT json_extract(m.data, '$.tokens.total') FROM message m
  WHERE m.session_id = s.id AND CASE WHEN json_valid(m.data) THEN
    json_extract(m.data, '$.role') = 'assistant' AND json_extract(m.data, '$.time.completed') IS NOT NULL
    AND json_type(m.data, '$.tokens.total') IN ('integer', 'real') AND json_extract(m.data, '$.tokens.total') > 0
  END
  ORDER BY m.time_created DESC, m.id DESC LIMIT 1
)
FROM session s WHERE s.directory IN (?, ?) AND s.parent_id IS NULL AND s.time_archived IS NULL
"""


def _numero(valor):
    return valor if isinstance(valor, (int, float)) and not isinstance(valor, bool) else None


def _fecha(milisegundos):
    """En el formato de las fechas de Claude Code, para ordenar las dos listas juntas."""
    instante = datetime.fromtimestamp(milisegundos / 1000, timezone.utc)
    return instante.strftime("%Y-%m-%dT%H:%M:%S.") + f"{int(milisegundos) % 1000:03d}Z"


@contextlib.contextmanager
def _abrir(datos):
    """La conexión en solo lectura, o None si no hay base (OpenCode no está o nunca se usó)."""
    ruta = Path(datos).absolute() / BASE  # una URI `file:` no admite rutas relativas
    if not ruta.is_file():
        yield None
        return
    with contextlib.closing(sqlite3.connect(f"{ruta.as_uri()}?mode=ro", uri=True, timeout=1)) as conexion:
        yield conexion


def sesiones_de(datos, carpeta):
    """Las sesiones de OpenCode abiertas en `carpeta`, de la más reciente a la más antigua.

    OpenCode guarda la carpeta ya resuelta: se busca tal cual y con los enlaces resueltos."""
    carpetas = (str(carpeta), os.path.realpath(carpeta))
    try:
        with _abrir(datos) as conexion:
            if conexion is None:
                return []
            filas = conexion.execute(_SESIONES, carpetas).fetchall()
            contextos = {sesion: int(total) for sesion, total in conexion.execute(_CONTEXTOS, carpetas) if total is not None}
        return [
            Sesion(
                id=identificador,
                titulo=" ".join(str(titulo or "").split()),
                fecha=_fecha(actualizada),
                contexto=contextos.get(identificador),
                coste=None if _numero(coste) is None else coste + (de_subagentes or 0),
                rama="",
                tamano=0,
                herramienta="opencode",
            )
            for identificador, titulo, coste, actualizada, de_subagentes in filas
        ]
    except _ILEGIBLE as error:
        raise FalloDeHerramienta(t("No se pudieron leer las sesiones de OpenCode: {error}", error=error)) from error


# Los tokens y el coste de cada mensaje del asistente, solo si son números (`json_extract` daría 1 por
# un `true`). Los CASE anidados evitan leer un `data` que no es JSON, como en `_CONTEXTOS`.
_USO = """
SELECT time_created,
  CASE WHEN json_valid(data) THEN
    CASE WHEN json_extract(data, '$.role') = 'assistant' AND json_type(data, '$.tokens.total') IN ('integer', 'real')
      THEN json_extract(data, '$.tokens.total') END
  END,
  CASE WHEN json_valid(data) THEN
    CASE WHEN json_extract(data, '$.role') = 'assistant' AND json_type(data, '$.cost') IN ('integer', 'real')
      THEN json_extract(data, '$.cost') END
  END
FROM message WHERE time_created >= ?
"""


def uso_desde(datos, desde, hasta, tramos):
    """Lo usado entre `desde` y `hasta` (segundos), de todas las carpetas: los tokens repartidos en
    `tramos` partes iguales (lo posterior a `hasta`, de un reloj adelantado, va al último), su suma y
    los dólares. None si no hay base o no se puede leer."""
    try:
        with _abrir(datos) as conexion:
            if conexion is None:
                return None
            filas = conexion.execute(_USO, (int(desde * 1000),)).fetchall()
    except _ILEGIBLE:
        return None
    ancho = (hasta - desde) / tramos
    reparto, coste = [0] * tramos, 0.0
    for creado, tokens, dolares in filas:
        if _numero(creado) is None:
            continue
        if tokens is not None:
            reparto[min(tramos - 1, int((creado / 1000 - desde) // ancho))] += round(tokens)
        if dolares is not None:
            coste += dolares
    return {"desde": desde, "tramo": ancho, "tramos": reparto, "tokens": sum(reparto), "coste": coste}


# ---------- Lo que necesita el agente autónomo ----------

_CARPETA_DE_SESION = "SELECT directory FROM session WHERE id = ?"

_ULTIMA_DE_LA_CARPETA = """
SELECT id FROM session WHERE directory IN (?, ?) AND parent_id IS NULL
ORDER BY time_created DESC LIMIT 1
"""

# Las partes del hilo principal, en orden, con el papel del mensaje al que pertenecen. Las de sus
# subagentes son de otra sesión (con madre) y no salen.
_PARTES = """
SELECT p.time_created, p.time_updated, p.data,
  CASE WHEN json_valid(m.data) THEN json_extract(m.data, '$.role') END
FROM part p LEFT JOIN message m ON m.id = p.message_id
WHERE p.session_id = ?
ORDER BY p.time_created, p.id
"""

_CARPETAS_BAJO = "SELECT DISTINCT directory FROM session WHERE substr(directory, 1, ?) = ?"


def _consultar(datos, que, *consultas):
    """Lo que dan las consultas, o None si no hay base; un esquema distinto se cuenta con el motivo."""
    try:
        with _abrir(datos) as conexion:
            if conexion is None:
                return None
            return [conexion.execute(sql, parametros).fetchall() for sql, parametros in consultas]
    except _ILEGIBLE as error:
        raise FalloDeHerramienta(t("No se pudo leer {que} de OpenCode: {error}", que=que, error=error)) from error


def carpeta_de_sesion(datos, sesion):
    """La carpeta en la que se abrió una sesión, o None si no está."""
    filas = _consultar(datos, t("la sesión"), (_CARPETA_DE_SESION, (sesion,)))
    return filas[0][0][0] if filas and filas[0] and isinstance(filas[0][0][0], str) else None


def ultima_de_la_carpeta(datos, carpeta):
    """La sesión de primer nivel más reciente abierta en `carpeta`, o None."""
    filas = _consultar(datos, t("la sesión"), (_ULTIMA_DE_LA_CARPETA, (str(carpeta), os.path.realpath(carpeta))))
    return filas[0][0][0] if filas and filas[0] else None


def partes_de(datos, sesion):
    """Lo que hizo una sesión: sus partes `(creada, actualizada, data, papel)`, en orden, con las horas
    en milisegundos; `data` es None si no es JSON. Lista vacía si no hay base o no está."""
    filas = _consultar(datos, t("lo que hizo la sesión"), (_PARTES, (sesion,)))
    partes = []
    for creada, actualizada, crudo, papel in filas[0] if filas else []:
        try:
            data = json.loads(crudo) if isinstance(crudo, str) else None
        except ValueError:
            data = None
        partes.append((_numero(creada), _numero(actualizada), data, papel if isinstance(papel, str) else None))
    return partes


def carpetas_bajo(datos, raiz):
    """Las carpetas, dentro de `raiz`, en las que se abrió alguna sesión (las de los worktrees)."""
    prefijo = os.path.join(os.path.realpath(raiz), "")
    filas = _consultar(datos, t("las sesiones"), (_CARPETAS_BAJO, (len(prefijo), prefijo)))
    return sorted(fila[0] for fila in filas[0]) if filas else []
