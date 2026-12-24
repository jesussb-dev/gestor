"""El tamaño de letra de la página no baja del suelo (docs/diseno.md, «Tamaño de letra»)."""

import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
WEB = RAIZ / "managents" / "web"
ENTRADA = RAIZ / "estilos" / "entrada.css"
SUELO = 14  # px, con la letra del navegador en 16
SUELO_DE_LA_ORBITA = 12  # sus rótulos, si el hueco es estrecho
MEDIDA = re.compile(r"([\d.]+)(rem|px)")


def en_pixeles(texto):
    return [float(n) * (16 if unidad == "rem" else 1) for n, unidad in MEDIDA.findall(texto)]


class ElTamanoDeLetra(unittest.TestCase):
    def setUp(self):
        self.css = re.sub(r"/\*.*?\*/", "", ENTRADA.read_text("utf-8"), flags=re.S)

    def test_la_raiz_es_la_del_navegador(self):
        # En píxeles, quien se ponga la letra más grande en el navegador no la vería aquí.
        self.assertRegex(self.css, r"html \{ font-size: 100%;")

    def test_la_escala_no_baja_del_suelo(self):
        tamanos = dict(re.findall(r"--text-(\w+): ([^;]+);", self.css))
        self.assertEqual(set(tamanos), {"xs", "sm"})
        for nombre, valor in tamanos.items():
            with self.subTest(nombre):
                self.assertGreaterEqual(min(en_pixeles(valor)), SUELO)

    def test_ninguna_regla_baja_del_suelo(self):
        reglas = re.findall(r"font-size: ([^;]+);", self.css)
        self.assertGreater(len(reglas), 10)
        for valor in reglas:
            with self.subTest(valor):
                suelo = SUELO_DE_LA_ORBITA if "cqw" in valor else SUELO
                self.assertGreaterEqual(min(en_pixeles(valor), default=SUELO), suelo)

    def test_ninguna_clase_suelta_baja_del_suelo(self):
        ficheros = [*WEB.glob("*.js"), WEB / "index.html"]
        self.assertGreater(len(ficheros), 5)
        for fichero in ficheros:
            for valor in re.findall(r"text-\[([\d.]+(?:rem|px))\]", fichero.read_text("utf-8")):
                with self.subTest(fichero=fichero.name, valor=valor):
                    self.assertGreaterEqual(en_pixeles(valor)[0], SUELO)

    def test_la_escena_hace_la_misma_cuenta_que_la_hoja(self):
        minimo, crece, maximo = re.search(r"\.orbita-viva \.capa \{\s*font-size: clamp\(([\d.]+)px, ([\d.]+)cqw, ([\d.]+)px\)", self.css).groups()
        cuenta = re.search(r"const letra = Math\.max\(([\d.]+), Math\.min\(([\d.]+), ancho \* ([\d.]+)\)\)", (WEB / "escena.js").read_text("utf-8"))
        self.assertEqual((float(minimo), float(maximo), float(crece)), (float(cuenta[1]), float(cuenta[2]), float(cuenta[3]) * 100))


if __name__ == "__main__":
    unittest.main()
