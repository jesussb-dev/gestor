import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from managents import linea_de_estado

SCRIPT = Path(linea_de_estado.__file__)
AVISO = {
    "session_id": "x",
    "rate_limits": {
        "five_hour": {"used_percentage": 62.5, "resets_at": 1900000000},
        "seven_day": {"used_percentage": 19, "resets_at": 1900500000},
    },
}


def ejecutar(aviso, fichero):
    entrada = io.StringIO(aviso if isinstance(aviso, str) else json.dumps(aviso))
    salida = io.StringIO()
    with contextlib.redirect_stdout(salida):
        codigo = linea_de_estado.main([str(fichero), "5 h {uso} % usado"], entrada)
    return codigo, salida.getvalue()


class LaLineaDeEstado(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.fichero = Path(carpeta.name) / "cuota" / "claude-code.json"

    def test_guarda_las_dos_ventanas_y_la_enseña(self):
        codigo, texto = ejecutar(AVISO, self.fichero)
        self.assertEqual(codigo, 0)
        datos = json.loads(self.fichero.read_text(encoding="utf-8"))
        self.assertEqual(datos["five_hour"], {"used_percentage": 62.5, "resets_at": 1900000000})
        self.assertEqual(datos["seven_day"], {"used_percentage": 19, "resets_at": 1900500000})
        self.assertIsInstance(datos["t"], float)
        self.assertEqual(texto.strip(), "5 h 62 % usado")

    def test_solo_una_ventana(self):
        aviso = {"rate_limits": {"seven_day": AVISO["rate_limits"]["seven_day"]}}
        ejecutar(aviso, self.fichero)
        datos = json.loads(self.fichero.read_text(encoding="utf-8"))
        self.assertIsNone(datos["five_hour"])
        self.assertEqual(datos["seven_day"]["used_percentage"], 19)

    def test_sin_rate_limits_no_escribe_ni_falla(self):
        codigo, texto = ejecutar({"session_id": "x"}, self.fichero)
        self.assertEqual((codigo, texto), (0, ""))
        self.assertFalse(self.fichero.exists())

    def test_sin_rate_limits_deja_lo_que_habia(self):
        ejecutar(AVISO, self.fichero)
        antes = self.fichero.read_text(encoding="utf-8")
        ejecutar({"session_id": "y"}, self.fichero)
        self.assertEqual(self.fichero.read_text(encoding="utf-8"), antes)

    def test_una_sesion_parada_no_pisa_el_dato_mas_alto_de_la_misma_ventana(self):
        ejecutar({"rate_limits": {"five_hour": {"used_percentage": 60, "resets_at": 1900000000}}}, self.fichero)
        ejecutar({"rate_limits": {"five_hour": {"used_percentage": 40, "resets_at": 1900000000}}}, self.fichero)
        self.assertEqual(json.loads(self.fichero.read_text(encoding="utf-8"))["five_hour"]["used_percentage"], 60)

    def test_una_ventana_posterior_sustituye_a_la_anterior_aunque_baje(self):
        ejecutar({"rate_limits": {"five_hour": {"used_percentage": 90, "resets_at": 1900000000}}}, self.fichero)
        ejecutar({"rate_limits": {"five_hour": {"used_percentage": 3, "resets_at": 1900018000}}}, self.fichero)
        datos = json.loads(self.fichero.read_text(encoding="utf-8"))["five_hour"]
        self.assertEqual((datos["used_percentage"], datos["resets_at"]), (3, 1900018000))

    def test_un_dato_de_una_ventana_anterior_no_sustituye_al_actual(self):
        ejecutar({"rate_limits": {"five_hour": {"used_percentage": 3, "resets_at": 1900018000}}}, self.fichero)
        ejecutar({"rate_limits": {"five_hour": {"used_percentage": 90, "resets_at": 1900000000}}}, self.fichero)
        self.assertEqual(json.loads(self.fichero.read_text(encoding="utf-8"))["five_hour"]["used_percentage"], 3)

    def test_la_hora_guardada_no_cambia_si_el_dato_no_aporta_nada_nuevo(self):
        ejecutar(AVISO, self.fichero)
        antes = json.loads(self.fichero.read_text(encoding="utf-8"))["t"]
        import time as tiempo
        tiempo.sleep(0.01)
        ejecutar(AVISO, self.fichero)
        self.assertEqual(json.loads(self.fichero.read_text(encoding="utf-8"))["t"], antes)

    def test_si_una_ventana_falta_en_el_aviso_se_conserva_la_que_habia(self):
        ejecutar(AVISO, self.fichero)
        ejecutar({"rate_limits": {"seven_day": {"used_percentage": 25, "resets_at": 1900500000}}}, self.fichero)
        datos = json.loads(self.fichero.read_text(encoding="utf-8"))
        self.assertEqual(datos["five_hour"]["used_percentage"], 62.5)
        self.assertEqual(datos["seven_day"]["used_percentage"], 25)

    def test_json_roto_sale_con_cero(self):
        self.assertEqual(ejecutar("{no es json", self.fichero), (0, ""))

    def test_valores_que_no_son_numeros_no_se_guardan(self):
        ejecutar({"rate_limits": {"five_hour": {"used_percentage": "mucho", "resets_at": None}}}, self.fichero)
        self.assertFalse(self.fichero.exists())

    def test_suelto_con_python_aislado_funciona_de_verdad(self):
        proceso = subprocess.run(
            [sys.executable, "-I", "-S", str(SCRIPT), str(self.fichero), "5 h {uso} % usado"],
            input=json.dumps(AVISO), text=True, capture_output=True, timeout=20,
        )
        self.assertEqual((proceso.returncode, proceso.stdout.strip()), (0, "5 h 62 % usado"))
        self.assertTrue(self.fichero.exists())


if __name__ == "__main__":
    unittest.main()
