"""Lo que se instala con `pipx` tiene que llevarlo todo: la web, la demostración y los plugins."""
import tomllib
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


class Paquete(unittest.TestCase):
    def setUp(self):
        self.ajustes = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))

    def test_estan_todos_los_paquetes(self):
        hay = {".".join(r.parent.relative_to(RAIZ).parts) for r in (RAIZ / "managents").rglob("__init__.py")}
        self.assertEqual(set(self.ajustes["tool"]["setuptools"]["packages"]), hay)

    def test_van_todos_los_ficheros_que_no_son_codigo(self):
        van = set()
        for paquete, patrones in self.ajustes["tool"]["setuptools"]["package-data"].items():
            carpeta = RAIZ.joinpath(*paquete.split("."))
            van.update(ruta for patron in patrones for ruta in carpeta.glob(patron) if ruta.is_file())
            van.update(carpeta.glob("*.py"))
        hay = {r for r in (RAIZ / "managents").rglob("*") if r.is_file() and "__pycache__" not in r.parts}
        self.assertEqual({str(r.relative_to(RAIZ)) for r in hay - van}, set())

    def test_la_orden_instalada_es_la_de_bin(self):
        self.assertEqual(self.ajustes["project"]["scripts"], {"managents": "managents.servidor:main"})
        self.assertIn("from managents.servidor import main", (RAIZ / "bin" / "managents").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
