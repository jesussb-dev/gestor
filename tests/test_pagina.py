"""Lo de la página que se puede probar sin navegador: partir los textos que luego se pintan."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

from managents import agentes, idioma

MD = Path(idioma.__file__).with_name("web") / "md.js"


@unittest.skipUnless(shutil.which("node"), "hace falta node")
class ConNode(unittest.TestCase):
    def llamar(self, funcion, *argumentos):
        guion = "const m = await import(process.argv[1]); console.log(JSON.stringify(m[process.argv[2]](...JSON.parse(process.argv[3]))));"
        resultado = subprocess.run(
            [shutil.which("node"), "--input-type=module", "-e", guion, MD.as_uri(), funcion, json.dumps(argumentos)],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        return json.loads(resultado.stdout)


class ElTituloDeUnaTarea(ConNode):
    def comprobar(self, texto, titulo, detalle):
        with self.subTest(texto):
            self.assertEqual(self.llamar("separarTitulo", texto), [titulo, detalle])

    def test_acaba_donde_empieza_el_detalle(self):
        self.comprobar("Visto el borrado con el real: parado el servicio, va", "Visto el borrado con el real", "parado el servicio, va")
        self.comprobar("Descripción en inglés; PR `#20`, fusionada", "Descripción en inglés", "PR `#20`, fusionada")
        self.comprobar("Ver la letra a 15 px (el usuario)", "Ver la letra a 15 px", "(el usuario)")
        self.comprobar("Cambiar la cabecera. Después, probarla", "Cambiar la cabecera", "Después, probarla")

    def test_un_parentesis_a_media_frase_sigue_en_el_titulo(self):
        self.comprobar("Grabado el panel (`--demo`) con vídeo: 3 min", "Grabado el panel (`--demo`) con vídeo", "3 min")
        self.comprobar("Cambiar la cabecera (la (vieja) de antes); PR", "Cambiar la cabecera", "(la (vieja) de antes); PR")

    def test_no_se_corta_dentro_de_codigo_comillas_o_parentesis(self):
        self.comprobar("Quitar de la lista `a: b; c` y «esto: aquello» ya", "Quitar de la lista `a: b; c` y «esto: aquello» ya", "")
        self.comprobar("Leer con calma **lo de aquí: todo** entero", "Leer con calma **lo de aquí: todo** entero", "")

    def test_ni_tras_una_palabra_suelta_ni_en_una_abreviatura(self):
        self.comprobar("Informe: un `git grep` sin nada ya no engaña", "Informe: un `git grep` sin nada ya no engaña", "")
        self.comprobar("Probar en otro sitio, p. ej. en un portátil", "Probar en otro sitio, p. ej. en un portátil", "")


class LasEntradasDeUnRegistro(ConNode):
    def entradas(self, texto):
        return [tuple(e.get(c, "") for c in ("clase", "hora", "nombre", "texto")) for e in self.llamar("entradasDeRegistro", texto, idioma.en_todos("Encargo:"))]

    def test_reconoce_lo_que_escribe_agentes(self):
        def linea(tipo, bloque):
            return "\n".join(agentes._lineas({"type": tipo, "message": {"content": [bloque]}, "timestamp": "2026-12-24T10:00:00Z"}))

        texto = "\n".join([
            linea("user", {"type": "text", "text": "Haz la tarea"}),
            linea("assistant", {"type": "text", "text": "Miro esto:\n\n- uno\n- dos"}),
            linea("assistant", {"type": "tool_use", "name": "Bash", "input": {"command": "ls: aquí"}}),
            linea("user", {"type": "tool_result", "is_error": True, "content": "Exit code 1"}),
        ])
        hora = texto[1:9]
        self.assertEqual(self.entradas(texto), [
            ("encargo", hora, "Encargo", "Haz la tarea"),
            ("texto", hora, "", "Miro esto:\n\n- uno\n- dos"),
            ("herramienta", hora, "Bash", "ls: aquí"),
            ("error", hora, "", "Exit code 1"),
        ])

    def test_uno_conservado_en_el_otro_idioma(self):
        self.assertEqual(self.entradas("[10:00:00] Request: do it"), [("encargo", "10:00:00", "Request", "do it")])

    def test_sin_horas_cada_linea_es_una_entrada(self):
        self.assertEqual(self.entradas("Hola\n▸ Read: a.py\n"), [("texto", "", "", "Hola"), ("herramienta", "", "Read", "a.py")])

    def test_uno_recortado_que_empieza_a_media_frase(self):
        self.assertEqual(self.entradas("resto de algo\n[10:00:00] Sigo"), [("texto", "", "", "resto de algo"), ("texto", "10:00:00", "", "Sigo")])
