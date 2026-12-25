"""El idioma: que a ninguno le falte un texto, y cómo se elige, se recuerda y se aplica."""

import ast
import json
import re
import string
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from managents import boveda, idioma

PAQUETE = Path(idioma.__file__).parent
ESCRITORIO = PAQUETE.parent / "escritorio" / "src"
FUNCIONES = {"t", "marca", "en_todos"}  # las que reciben un texto en español
LLAMADA_JS = re.compile(r"(?<![\w.])(?:t|enTrozos)\(\s*(?:'((?:[^'\\]|\\.)*)'|([^\s)]))")
LLAMADA_RUST = re.compile(r'(?<![\w.])t(?:_con)?\(\s*(?:"((?:[^"\\]|\\.)*)"|([^\s)]))')
HUECO_DE_PAGINA = re.compile(r"\{\{(.+?)\}\}", re.S)


def textos_de_python(fichero):
    for nodo in ast.walk(ast.parse(fichero.read_text(encoding="utf-8"))):
        if not isinstance(nodo, ast.Call) or not nodo.args:
            continue
        nombre = nodo.func.attr if isinstance(nodo.func, ast.Attribute) else getattr(nodo.func, "id", None)
        if nombre in FUNCIONES and isinstance(nodo.args[0], ast.Constant):
            yield nodo.args[0].value


def textos_de_la_pagina(fichero, llamada=LLAMADA_JS):
    """Los de `t('…')`. Con otra cosa que un texto entre comillas no se sabría qué hay que traducir: es un fallo."""
    for literal, otro in llamada.findall(fichero.read_text(encoding="utf-8")):
        if otro:
            raise AssertionError(f"{fichero.name}: t({otro}… no recibe un texto entre comillas")
        yield re.sub(r"\\(.)", lambda escape: {"n": "\n"}.get(escape[1], escape[1]), literal)


def textos_usados():
    """Texto → un fichero donde sale."""
    usados = {}
    for fichero in PAQUETE.rglob("*.py"):
        usados |= dict.fromkeys(textos_de_python(fichero), fichero.name)
    for fichero in (PAQUETE / "web").glob("*.js"):
        # `idioma.js` define `t` (y la llama con una variable); en `escena.js`, los sombreadores tienen su propia `t`.
        if fichero.name != "idioma.js":
            usados |= dict.fromkeys(textos_de_la_pagina(fichero), fichero.name)
    for fichero in ESCRITORIO.rglob("*.rs"):  # la aplicación de escritorio, con el mismo catálogo
        if fichero.name != "idioma.rs":
            usados |= dict.fromkeys(textos_de_la_pagina(fichero, LLAMADA_RUST), fichero.name)
    propio = (PAQUETE / "web" / "idioma.js").read_text(encoding="utf-8")
    usados |= dict.fromkeys((literal for literal, _ in LLAMADA_JS.findall(propio) if literal), "idioma.js")
    pagina = (PAQUETE / "web" / "index.html").read_text(encoding="utf-8")
    usados |= dict.fromkeys((texto for texto in HUECO_DE_PAGINA.findall(pagina) if texto != "idioma"), "index.html")
    return usados


def huecos(texto):
    try:
        return sorted({nombre for _, nombre, _, _ in string.Formatter().parse(texto) if nombre is not None})
    except ValueError:  # llaves sueltas: no es una plantilla
        return texto.count("{")


def ficheros(carpeta):
    return {str(ruta.relative_to(carpeta)) for ruta in carpeta.rglob("*") if ruta.is_file()}


class LosCatalogos(unittest.TestCase):
    OTROS = [codigo for codigo in idioma.IDIOMAS if codigo != idioma.ORIGEN]

    def test_no_falta_ni_sobra_ningun_texto(self):
        usados = textos_usados()
        self.assertGreater(len(usados), 400)  # si el extractor dejara de encontrarlos, no comprobaría nada
        for codigo in self.OTROS:
            with self.subTest(codigo):
                catalogo = idioma.catalogo(codigo)
                self.assertEqual({texto: donde for texto, donde in usados.items() if texto not in catalogo}, {}, "sin traducir")
                self.assertEqual([texto for texto in catalogo if texto not in usados], [], "ya no se usan")

    def test_cada_traduccion_tiene_los_mismos_huecos_y_no_esta_vacia(self):
        for codigo in self.OTROS:
            for texto, traducido in idioma.catalogo(codigo).items():
                with self.subTest(codigo, texto=texto):
                    self.assertTrue(traducido.strip())
                    self.assertEqual(huecos(traducido), huecos(texto))
                    self.assertEqual((traducido[0].isspace(), traducido[-1].isspace()), (texto[0].isspace(), texto[-1].isspace()))

    def test_los_textos_largos_estan_en_todos_con_los_mismos_huecos(self):
        origen = idioma.TEXTOS / idioma.ORIGEN
        for codigo in self.OTROS:
            self.assertEqual(ficheros(idioma.TEXTOS / codigo), ficheros(origen))
            for nombre in ficheros(origen):
                with self.subTest(codigo, nombre=nombre):
                    suyo, de_origen = ((idioma.TEXTOS / c / nombre).read_text(encoding="utf-8") for c in (codigo, idioma.ORIGEN))
                    self.assertEqual(huecos(suyo), huecos(de_origen))
                    self.assertEqual(suyo.endswith("\n"), de_origen.endswith("\n"))

    def test_la_demostracion_tiene_los_mismos_ficheros_en_todos(self):
        for codigo in self.OTROS:
            self.assertEqual(ficheros(PAQUETE / "ejemplo" / codigo), ficheros(PAQUETE / "ejemplo" / idioma.ORIGEN))


class ElTexto(unittest.TestCase):
    def test_en_espanol_es_el_mismo_y_en_ingles_su_traduccion(self):
        self.assertEqual(idioma.t("Sin título"), "Sin título")
        with mock.patch("managents.idioma._actual", "en"):
            self.assertEqual(idioma.t("Sin título"), "Untitled")

    def test_sin_huecos_no_toca_las_llaves(self):
        self.assertEqual(idioma.t('{"a": 1}'), '{"a": 1}')
        self.assertEqual(idioma.t("{n} de {total}", n=2, total="{x}"), "2 de {x}")

    def test_un_idioma_que_no_esta_no_se_pone(self):
        for mal in ("fr", "", "../en", None):
            with self.subTest(mal), self.assertRaises(ValueError):
                idioma.poner(mal)
        self.assertEqual(idioma.actual(), "es")


class ElDelSistema(unittest.TestCase):
    def test_sale_del_entorno_y_si_no_lo_hay_ingles(self):
        for entorno, esperado in (
            ({"LANG": "es_ES.UTF-8"}, "es"),
            ({"LANG": "es"}, "es"),
            ({"LANG": "en_US.UTF-8"}, "en"),
            ({"LANG": "fr_FR.UTF-8"}, "en"),
            ({}, "en"),
            ({"LANG": "C.UTF-8", "LANGUAGE": "es"}, "en"),
            ({"LANG": "en_US.UTF-8", "LANGUAGE": "es"}, "es"),
            ({"LANG": "es_ES.UTF-8", "LANGUAGE": "fr:en"}, "en"),
            ({"LANG": "en_US.UTF-8", "LC_MESSAGES": "es_MX.UTF-8"}, "es"),
            ({"LANG": "es_ES.UTF-8", "LC_ALL": "en_GB.UTF-8"}, "en"),
            ({"LANG": "es_ES.UTF-8", "LC_ALL": ""}, "es"),
        ):
            with self.subTest(entorno):
                self.assertEqual(idioma.del_sistema(entorno), esperado)


class ElRecordado(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.datos = Path(temporal.name) / "datos"
        parche = mock.patch("managents.idioma._actual", "es")
        parche.start()
        self.addCleanup(parche.stop)

    def test_se_recuerda_el_elegido_y_se_pone(self):
        self.assertIsNone(idioma.recordado(self.datos))
        idioma.elegir(self.datos, "en")
        self.assertEqual((idioma.recordado(self.datos), idioma.actual()), ("en", "en"))

    def test_uno_que_no_esta_no_se_guarda(self):
        with self.assertRaises(ValueError):
            idioma.elegir(self.datos, "fr")
        self.assertFalse((self.datos / "idioma").exists())

    def test_un_fichero_roto_o_de_un_idioma_que_ya_no_esta_no_cuenta(self):
        self.datos.mkdir()
        for contenido in (b"", b"fr\n", b"\xff\xfe"):
            with self.subTest(contenido):
                (self.datos / "idioma").write_bytes(contenido)
                self.assertIsNone(idioma.recordado(self.datos))


if __name__ == "__main__":
    unittest.main()
