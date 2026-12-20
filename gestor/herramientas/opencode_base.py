"""La base de OpenCode (SQLite), leída en solo lectura: las sesiones de una carpeta y lo gastado.

Comprobado con 1.19.6 (`docs/herramientas/opencode.md` · «Fase 3»). `session list` solo da las del
proyecto de la carpeta desde la que se lanza y arranca Node en cada llamada; la base tiene lo mismo
para todas las carpetas y se lee en milisegundos. Solo se consultan las tablas `session` y `message`:
la base guarda también cuentas y credenciales, que el Gestor no mira.
"""

import contextlib
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from gestor.herramientas.base import FalloDeHerramienta
from gestor.sesiones import Sesion

BASE = "opencode.db"
# Lo que puede salir de una base con otro esquema o con valores de otro tipo: nunca debe tumbar el panel.
_ILEGIBLE = (sqlite3.Error, TypeError, ValueError, OverflowError, OSError)

# Las de primer nivel (las de subagentes tienen madre) y sin archivar.
_SESIONES = """
SELECT id, title, cost, time_updated FROM session
WHERE directory IN (?, ?) AND parent_id IS NULL AND time_archived IS NULL
ORDER BY time_updated DESC
"""

# El contexto de cada respuesta acabada del asistente. El CASE evita leer un `data` que no es JSON:
# un mensaje roto no debe tumbar la consulta de los demás.
_CONTEXTOS = """
SELECT session_id, total FROM (
  SELECT m.session_id, m.time_created,
    CASE WHEN json_valid(m.data) THEN
      CASE WHEN json_extract(m.data, '$.role') = 'assistant' AND json_extract(m.data, '$.time.completed') IS NOT NULL
        THEN json_extract(m.data, '$.tokens.total') END
    END AS total
  FROM message m JOIN session s ON s.id = m.session_id
  WHERE s.directory IN (?, ?)
) WHERE total IS NOT NULL
ORDER BY time_created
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
            contextos = {}
            for sesion, total in conexion.execute(_CONTEXTOS, carpetas):
                if _numero(total) and total > 0:
                    contextos[sesion] = int(total)
        return [
            Sesion(
                id=identificador,
                titulo=" ".join(str(titulo or "").split()),
                fecha=_fecha(actualizada),
                contexto=contextos.get(identificador),
                coste=_numero(coste),
                rama="",
                tamano=0,
                herramienta="opencode",
            )
            for identificador, titulo, coste, actualizada in filas
        ]
    except _ILEGIBLE as error:
        raise FalloDeHerramienta(f"No se pudieron leer las sesiones de OpenCode: {error}") from error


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
