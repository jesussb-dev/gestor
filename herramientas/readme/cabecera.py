#!/usr/bin/env python3
"""Dibuja la cabecera de los README y las píldoras de sus idiomas, con la letra y los colores del panel.

    python3 -m venv /tmp/cabecera && /tmp/cabecera/bin/pip install fonttools brotli
    /tmp/cabecera/bin/python herramientas/readme/cabecera.py

Deja `cabecera.svg` e `idiomas/<código>.svg` (y `<código>-actual.svg`, la del idioma que se está leyendo) en
`docs/imagenes/`. Los textos van como trazos: GitHub no deja que un SVG cargue su propia letra.

Para añadir un idioma al README: su línea en `IDIOMAS`, volver a ejecutar esto, su `README.<código>.md` y su
píldora en la fila de todos los demás.
"""

import math
import random
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

RAIZ = Path(__file__).resolve().parents[2]
LETRA = RAIZ / "managents/web/vendor/fuentes/outfit.woff2"
DESTINO = RAIZ / "docs/imagenes"

IDIOMAS = {"en": "English", "es": "Español", "fr": "Français", "de": "Deutsch", "pt": "Português"}

# Los de `estilos/entrada.css`.
NOCHE, ABISMO, PANEL = "#050816", "#030511", "#0b1026"
NIEBLA, TINTA = "#a8b8ff", "#eef1ff"
ORO, ORO_CLARO, ORO_TINTA = "#f2c14e", "#ffd873", "#1d1602"
VERDE, CORAL, VIOLETA = "#5cc8b8", "#ff6b4a", "#9b8cff"

# La estrella de la cabecera del panel (`managents/web/index.html`), en una caja de 24 × 24.
ESTRELLA = "M12 1.500c.9 6.2 4.3 9.6 10.500 10.500C16.300 12.900 12.900 16.300 12 22.500 11.100 16.300 7.700 12.900 1.500 12 7.700 11.100 11.100 7.700 12 1.500z"


def trazos(texto, tamano, peso, espaciado=0):
    """El texto como un trazo con su base en y = 0, y su ancho. `espaciado`, en píxeles entre letras."""
    fuente = instantiateVariableFont(TTFont(LETRA), {"wght": peso})
    glifos, nombres = fuente.getGlyphSet(), fuente.getBestCmap()
    escala = tamano / fuente["head"].unitsPerEm
    trazo, x = SVGPathPen(glifos, ntos=lambda n: f"{n:.2f}".rstrip("0").rstrip(".")), 0
    for letra in texto:
        glifo = glifos[nombres[ord(letra)]]
        glifo.draw(TransformPen(trazo, (escala, 0, 0, -escala, x, 0)))
        x += glifo.width * escala + espaciado
    return trazo.getCommands(), x - espaciado


def cabecera():
    ancho, alto, cx, cy = 1200, 300, 600, 150
    azar = random.Random(7)  # siempre el mismo cielo
    cielo = "".join(
        f'<circle cx="{azar.uniform(12, ancho - 12):.0f}" cy="{azar.uniform(12, alto - 12):.0f}" '
        f'r="{azar.choice((0.7, 0.9, 1.2, 1.6))}" opacity="{azar.uniform(0.25, 0.85):.2f}"/>'
        for _ in range(110)
    )

    def planeta(rx, ry, grados, radio, color):
        x, y = rx * math.cos(math.radians(grados)), ry * math.sin(math.radians(grados))
        return (
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radio * 3:.1f}" fill="url(#p{color[1:]})"/>'
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radio}" fill="{color}"/>'
        )

    halos = "".join(
        f'<radialGradient id="p{color[1:]}"><stop stop-color="{color}" stop-opacity=".6"/>'
        f'<stop offset="1" stop-color="{color}" stop-opacity="0"/></radialGradient>\n'
        for color in (VERDE, VIOLETA, CORAL)
    )
    nombre, ancho_nombre = trazos("ManAgents", 104, 500, 1.5)
    lado, hueco = 74, 20
    inicio = cx - (lado + hueco + ancho_nombre) / 2
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {ancho} {alto}" role="img" aria-label="ManAgents">
<defs>
<linearGradient id="noche" x1="0" y1="0" x2="1" y2="1"><stop stop-color="{PANEL}"/><stop offset=".5" stop-color="{NOCHE}"/><stop offset="1" stop-color="{ABISMO}"/></linearGradient>
<radialGradient id="nebulosa"><stop stop-color="#3a47b8" stop-opacity=".6"/><stop offset="1" stop-color="#3a47b8" stop-opacity="0"/></radialGradient>
<radialGradient id="halo"><stop stop-color="{ORO}" stop-opacity=".45"/><stop offset="1" stop-color="{ORO}" stop-opacity="0"/></radialGradient>
<linearGradient id="oro" x1="0" y1="0" x2="0" y2="1"><stop stop-color="{ORO_CLARO}"/><stop offset="1" stop-color="{ORO}"/></linearGradient>
{halos}<clipPath id="marco"><rect width="{ancho}" height="{alto}" rx="24"/></clipPath>
</defs>
<g clip-path="url(#marco)">
<rect width="{ancho}" height="{alto}" fill="url(#noche)"/>
<ellipse cx="{cx}" cy="{cy}" rx="620" ry="230" fill="url(#nebulosa)"/>
<g fill="{TINTA}">{cielo}</g>
<g transform="translate({cx} {cy}) rotate(-5)" fill="none">
<ellipse rx="345" ry="96" stroke="{NIEBLA}" stroke-opacity=".28" stroke-width="1.5"/>
<ellipse rx="445" ry="124" stroke="{ORO}" stroke-opacity=".7" stroke-width="1.5" stroke-dasharray="2 7" stroke-linecap="round"/>
<ellipse rx="555" ry="154" stroke="{NIEBLA}" stroke-opacity=".18" stroke-width="1.5"/>
{planeta(345, 96, 245, 7, VERDE)}
{planeta(445, 124, 24, 9, VIOLETA)}
{planeta(555, 154, 334, 12, CORAL)}
{planeta(555, 154, 158, 6, VERDE)}
</g>
</g>
<circle cx="{inicio + lado / 2:.1f}" cy="{cy}" r="80" fill="url(#halo)"/>
<path transform="translate({inicio:.1f} {cy - lado / 2}) scale({lado / 24:.4f})" fill="url(#oro)" d="{ESTRELLA}"/>
<path transform="translate({inicio + lado + hueco:.1f} {cy + 36})" fill="{TINTA}" d="{nombre}"/>
<rect x=".75" y=".75" width="{ancho - 1.5}" height="{alto - 1.5}" rx="23.25" fill="none" stroke="{NIEBLA}" stroke-opacity=".22" stroke-width="1.5"/>
</svg>
"""


def pildora(nombre, actual):
    trazo, ancho_texto = trazos(nombre, 15, 600 if actual else 500, 0.2)
    ancho, alto = round(ancho_texto + 32), 32
    fondo, borde, tinta = (ORO, ORO_CLARO, ORO_TINTA) if actual else (PANEL, "#3b4675", TINTA)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{ancho}" height="{alto}" viewBox="0 0 {ancho} {alto}" '
        f'role="img" aria-label="{nombre}">'
        f'<rect x=".75" y=".75" width="{ancho - 1.5}" height="{alto - 1.5}" rx="{alto / 2 - 0.75}" '
        f'fill="{fondo}" stroke="{borde}" stroke-width="1.5"/>'
        f'<path transform="translate({(ancho - ancho_texto) / 2:.2f} 21.3)" fill="{tinta}" d="{trazo}"/></svg>\n'
    )


if __name__ == "__main__":
    (DESTINO / "idiomas").mkdir(exist_ok=True)
    (DESTINO / "cabecera.svg").write_text(cabecera(), encoding="utf-8")
    for codigo, nombre in IDIOMAS.items():
        for actual in (False, True):
            fichero = DESTINO / "idiomas" / f"{codigo}{'-actual' if actual else ''}.svg"
            fichero.write_text(pildora(nombre, actual), encoding="utf-8")
