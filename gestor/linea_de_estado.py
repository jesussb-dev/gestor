"""La línea de estado de una sesión de Claude Code abierta desde el panel.

Claude Code le pasa por la entrada estándar un JSON que, en suscripciones Pro y Max y tras la
primera respuesta, trae `rate_limits` con la ventana de 5 horas (`five_hour`) y la semanal
(`seven_day`). Se guarda lo último visto en el fichero que se le pasa, de una vez, y se pinta
«5 h 62 %». Sin datos no se escribe nada: no se pisa lo anterior con vacío.

Se ejecuta suelto (`python -I -S linea_de_estado.py <fichero>`), sin el paquete. Nunca estorba a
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


def main(argumentos, entrada=None):
    try:
        limites = json.load(entrada or sys.stdin).get("rate_limits")
        if not isinstance(limites, dict):
            return 0
        cinco, semana = _ventana(limites.get("five_hour")), _ventana(limites.get("seven_day"))
        if cinco is None and semana is None:
            return 0
        destino = argumentos[0]
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        provisional = f"{destino}.{os.getpid()}.tmp"
        with open(provisional, "w", encoding="utf-8") as fichero:
            json.dump({"t": time.time(), "five_hour": cinco, "seven_day": semana}, fichero)
        os.replace(provisional, destino)
        if cinco is not None:
            print(f"5 h {cinco['used_percentage']:.0f} %")
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
