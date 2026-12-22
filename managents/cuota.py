"""Lo que queda de la cuota de una herramienta: la ventana de 5 horas y la semanal.

Cada herramienta la lee a su manera y entrega esto. Sin dato fiable no se inventa nada: una
ventana cuyo reinicio ya pasó no vale, porque el porcentaje que guardaba ya no es el de ahora.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Ventana:
    porcentaje: float  # 0 a 100 de lo ya gastado
    reinicia: float  # segundos desde la época


@dataclass(frozen=True)
class Cuota:
    cinco_horas: Ventana | None
    semanal: Ventana | None
    actualizada: float | None  # cuándo se vio por última vez
    nota: str | None  # por qué falta, si falta


def vigente(ventana, ahora):
    """La ventana si aún no se ha reiniciado; si no, None."""
    return ventana if ventana is not None and ventana.reinicia > ahora else None


def _ventana_json(ventana):
    return None if ventana is None else {"porcentaje": ventana.porcentaje, "reinicia": ventana.reinicia}


def a_json(cuota, ahora):
    return {
        "cinco_horas": _ventana_json(vigente(cuota.cinco_horas, ahora)),
        "semanal": _ventana_json(vigente(cuota.semanal, ahora)),
        "actualizada": cuota.actualizada,
        "nota": cuota.nota,
    }
