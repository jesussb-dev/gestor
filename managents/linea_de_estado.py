"""La línea de estado de una sesión de Claude Code abierta desde el panel.

Claude Code le pasa por la entrada estándar un JSON que, en suscripciones Pro y Max y tras la
primera respuesta, trae `rate_limits` con la ventana de 5 horas (`five_hour`) y la semanal
(`seven_day`). Se guarda lo último visto en el fichero que se le pasa, de una vez, y se pinta
«5 h 62 % usado». Sin datos no se escribe nada: no se pisa lo anterior con vacío.

Se ejecuta suelto (`python -I -S linea_de_estado.py <fichero> [<rótulo>]`), sin el paquete: por eso el
rótulo, con su `{uso}`, le llega ya traducido. Nunca estorba a
la sesión: pase lo que pase, sale con 0.
"""

import json
import os
import sys
import time


def _ventana(dato):
    if not isinstance(dato, dict):
        return None
    uso, reinicio = dato.get("used_percentage"), dato.get("resets_at")
    for valor in (uso, reinicio):
        if isinstance(valor, bool) or not isinstance(valor, (int, float)):
            return None
    return {"used_percentage": uso, "resets_at": reinicio}


def _ventana_vigente(nueva, vieja):
    """Cuál de las dos lecturas de una ventana vale. Varias sesiones escriben el mismo fichero y una
    parada puede repintar con un dato viejo: dentro de la misma ventana vale el uso mayor (solo
    sube), y una ventana posterior sustituye a la anterior."""
    if nueva is None:
        return vieja
    if vieja is None or nueva["resets_at"] > vieja["resets_at"]:
        return nueva
    if nueva["resets_at"] < vieja["resets_at"]:
        return vieja
    return nueva if nueva["used_percentage"] >= vieja["used_percentage"] else vieja


def _lo_guardado(destino):
    try:
        with open(destino, encoding="utf-8") as fichero:
            datos = json.load(fichero)
        return {"t": datos["t"], "five_hour": _ventana(datos.get("five_hour")), "seven_day": _ventana(datos.get("seven_day"))}
    except Exception:
        return {"t": None, "five_hour": None, "seven_day": None}


def main(argumentos, entrada=None):
    try:
        limites = json.load(entrada or sys.stdin).get("rate_limits")
        if not isinstance(limites, dict):
            return 0
        cinco, semana = _ventana(limites.get("five_hour")), _ventana(limites.get("seven_day"))
        if cinco is None and semana is None:
            return 0
        destino = argumentos[0]
        guardado = _lo_guardado(destino)
        cinco, semana = _ventana_vigente(cinco, guardado["five_hour"]), _ventana_vigente(semana, guardado["seven_day"])
        if (cinco, semana) != (guardado["five_hour"], guardado["seven_day"]) or guardado["t"] is None:
            os.makedirs(os.path.dirname(destino), exist_ok=True)
            provisional = f"{destino}.{os.getpid()}.tmp"
            with open(provisional, "w", encoding="utf-8") as fichero:
                json.dump({"t": time.time(), "five_hour": cinco, "seven_day": semana}, fichero)
            os.replace(provisional, destino)
        if cinco is not None:
            rotulo = argumentos[1] if len(argumentos) > 1 else "5 h {uso} %"
            print(rotulo.replace("{uso}", f"{cinco['used_percentage']:.0f}"))
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
