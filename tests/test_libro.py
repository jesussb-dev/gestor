import json
import tempfile
import threading
import time
import unittest
from pathlib import Path

from managents.libro import Libro

ENERO = time.mktime((2026, 1, 15, 12, 0, 0, 0, 0, -1))
FEBRERO = time.mktime((2026, 2, 15, 12, 0, 0, 0, 0, -1))


class ElLibro(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.ruta = Path(carpeta.name) / "datos" / "libro.jsonl"
        self.libro = Libro(self.ruta)

    def lineas(self):
        return self.ruta.read_text(encoding="utf-8").splitlines()

    def test_anota_y_suma_por_proyecto_y_mes(self):
        self.libro.anotar("A", "claude-code", "s1", 1.5, None, ENERO)
        self.libro.anotar("A", "claude-code", "s2", 2.0, None, FEBRERO)
        self.libro.anotar("B", "claude-code", "s3", 4.0, None, ENERO)
        total = self.libro.totales()
        self.assertEqual(total["A"]["coste"], 3.5)
        self.assertEqual(total["A"]["por_mes"]["2026-01"]["coste"], 1.5)
        self.assertEqual(total["A"]["por_mes"]["2026-02"]["coste"], 2.0)
        self.assertEqual(total["B"]["coste"], 4.0)

    def test_la_misma_sesion_cuenta_una_vez_con_su_maximo(self):
        self.assertTrue(self.libro.anotar("A", "claude-code", "s1", 1.0, None, ENERO))
        self.assertTrue(self.libro.anotar("A", "claude-code", "s1", 3.0, None, ENERO))
        self.assertFalse(self.libro.anotar("A", "claude-code", "s1", 2.0, None, ENERO))
        self.assertEqual(self.libro.totales()["A"]["coste"], 3.0)
        self.assertEqual(len(self.lineas()), 2)

    def test_no_anota_si_no_sube(self):
        self.libro.anotar("A", "claude-code", "s1", 1.0, None, ENERO)
        self.assertFalse(self.libro.anotar("A", "claude-code", "s1", 1.0, None, ENERO))

    def test_lo_anotado_sobrevive_a_otro_libro_sobre_el_mismo_fichero(self):
        self.libro.anotar("A", "claude-code", "s1", 1.0, None, ENERO)
        otro = Libro(self.ruta)
        self.assertFalse(otro.anotar("A", "claude-code", "s1", 1.0, None, ENERO))
        self.assertEqual(otro.totales()["A"]["coste"], 1.0)

    def test_salta_las_lineas_rotas(self):
        self.libro.anotar("A", "claude-code", "s1", 1.0, None, ENERO)
        with self.ruta.open("a", encoding="utf-8") as fichero:
            fichero.write('{"p":\n')
        self.libro.anotar("A", "claude-code", "s2", 2.0, None, ENERO)
        self.assertEqual(Libro(self.ruta).totales()["A"]["coste"], 3.0)

    def test_dos_hilos_no_mezclan_lineas(self):
        def anotar(hilo):
            libro = Libro(self.ruta)
            for i in range(50):
                libro.anotar("A", "claude-code", f"{hilo}-{i}", 1.0, None, ENERO)

        hilos = [threading.Thread(target=anotar, args=(n,)) for n in range(20)]
        for hilo in hilos:
            hilo.start()
        for hilo in hilos:
            hilo.join()
        lineas = self.lineas()
        self.assertEqual(len(lineas), 1000)
        for linea in lineas:
            json.loads(linea)

    def test_tokens_sin_coste_marcan_sin_precio(self):
        self.libro.anotar("A", "codex", "c1", None, 1200, ENERO)
        self.libro.anotar("A", "claude-code", "s1", 2.0, None, ENERO)
        total = self.libro.totales()["A"]
        self.assertTrue(total["sin_precio"])
        self.assertEqual(total["tokens"], 1200)
        self.assertEqual(total["coste"], 2.0)

    def test_sin_tokens_sin_coste_no_marca_sin_precio(self):
        self.libro.anotar("A", "claude-code", "s1", 2.0, None, ENERO)
        self.assertFalse(self.libro.totales()["A"]["sin_precio"])


if __name__ == "__main__":
    unittest.main()
