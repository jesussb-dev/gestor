"""El libro de coste: un fichero que solo se añade, con lo gastado en cada sesión de cada proyecto.

Las herramientas borran sus registros (Claude Code, a los 30 días) y la persona borra
conversaciones; el libro conserva lo que el panel llegó a ver. Una línea por anotación, escrita de
una sola vez: dos procesos a la vez no se mezclan. De cada sesión vale el máximo anotado.
"""

import json
import os
import threading
import time
from pathlib import Path


def _numero(valor):
    return valor if isinstance(valor, (int, float)) and not isinstance(valor, bool) else None


class Libro:
    def __init__(self, ruta):
        self.ruta = Path(ruta)
        self._cierre = threading.Lock()
        self._vistas = {}  # (herramienta, sesión) → (coste, tokens) máximos ya anotados
        for linea in self._lineas():
            clave = (linea["h"], linea["s"])
            antes = self._vistas.get(clave, (None, None))
            self._vistas[clave] = (_mayor(antes[0], linea.get("c")), _mayor(antes[1], linea.get("k")))

    def _lineas(self):
        try:
            texto = self.ruta.read_text(encoding="utf-8", errors="replace")
        except OSError:  # no existe o no se puede leer: es como un libro vacío; escribir ya dirá si no se puede
            return
        for crudo in texto.splitlines():
            try:
                linea = json.loads(crudo)
            except ValueError:
                continue
            if isinstance(linea, dict) and all(isinstance(linea.get(c), str) for c in ("p", "h", "s")):
                yield linea

    def anotar(self, proyecto, herramienta, sesion, coste, tokens, instante):
        """Añade una línea si la sesión ha subido de coste o de tokens. Devuelve si añadió."""
        coste, tokens = _numero(coste), _numero(tokens)
        clave = (herramienta, sesion)
        with self._cierre:
            antes = self._vistas.get(clave, (None, None))
            sube_coste = coste is not None and (antes[0] is None or coste > antes[0])
            sube_tokens = tokens is not None and (antes[1] is None or tokens > antes[1])
            if not (sube_coste or sube_tokens):
                return False
            linea = {"p": proyecto, "h": herramienta, "s": sesion, "c": coste, "k": tokens, "t": round(instante, 3)}
            self.ruta.parent.mkdir(parents=True, exist_ok=True)
            descriptor = os.open(self.ruta, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
            try:
                os.write(descriptor, (json.dumps(linea, ensure_ascii=False) + "\n").encode("utf-8"))
            finally:
                os.close(descriptor)
            self._vistas[clave] = (_mayor(antes[0], coste), _mayor(antes[1], tokens))
            return True

    def totales(self):
        """`{proyecto: {coste, tokens, por_mes: {AAAA-MM: {coste, tokens}}, sin_precio}}`."""
        sesiones = {}
        for linea in self._lineas():
            clave = (linea["p"], linea["h"], linea["s"])
            hallada = sesiones.setdefault(clave, {"c": None, "k": None, "t": _numero(linea.get("t")) or 0})
            hallada["c"] = _mayor(hallada["c"], _numero(linea.get("c")))
            hallada["k"] = _mayor(hallada["k"], _numero(linea.get("k")))
        resultado = {}
        for (proyecto, _, _), datos in sesiones.items():
            fila = resultado.setdefault(proyecto, {"coste": 0.0, "tokens": 0, "por_mes": {}, "sin_precio": False})
            mes = fila["por_mes"].setdefault(time.strftime("%Y-%m", time.localtime(datos["t"])), {"coste": 0.0, "tokens": 0})
            for destino in (fila, mes):
                destino["coste"] += datos["c"] or 0.0
                destino["tokens"] += datos["k"] or 0
            if datos["c"] is None and datos["k"]:
                fila["sin_precio"] = True
        return resultado


def _mayor(a, b):
    if a is None:
        return b
    return a if b is None or a >= b else b
