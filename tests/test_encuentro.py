"""El fichero con el que la aplicación de escritorio encuentra el ManAgents en marcha."""

import http.client
import json
import os
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from managents import encuentro

ARRANQUE = [sys.executable, str(Path(__file__).parents[1] / "bin" / "managents")]


class ConCarpeta(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name)
        self.fichero = self.raiz / "managents" / "panel.json"


class Publicar(ConCarpeta):
    def test_va_en_la_carpeta_de_la_sesion_y_sin_ella_no_hay_donde(self):
        self.assertEqual(encuentro.ruta({"XDG_RUNTIME_DIR": str(self.raiz)}), self.fichero)
        self.assertIsNone(encuentro.ruta({}))

    def test_solo_lo_lee_esta_cuenta_aunque_ya_estuviera_abierto_a_todos(self):
        self.fichero.parent.mkdir()
        self.fichero.write_text("lo de un arranque anterior, más largo que lo nuevo")
        self.fichero.chmod(0o644)
        retirar = encuentro.publicar(self.fichero, {"puerto": 1})
        self.addCleanup(retirar)
        self.assertEqual(stat.S_IMODE(self.fichero.stat().st_mode), 0o600)
        self.assertEqual(json.loads(self.fichero.read_text()), {"puerto": 1})

    def test_no_sigue_un_enlace(self):
        self.fichero.parent.mkdir()
        ajeno = self.raiz / "ajeno"
        ajeno.write_text("no tocar")
        self.fichero.symlink_to(ajeno)
        with self.assertRaises(OSError):
            encuentro.publicar(self.fichero, {})
        self.assertEqual(ajeno.read_text(), "no tocar")

    def test_el_segundo_no_pisa_al_primero_y_al_retirarse_deja_sitio(self):
        retirar = encuentro.publicar(self.fichero, {"puerto": 1})
        self.assertIsNone(encuentro.publicar(self.fichero, {"puerto": 2}))
        self.assertEqual(json.loads(self.fichero.read_text()), {"puerto": 1})
        retirar()
        self.assertEqual(self.fichero.read_text(), "")
        otro = encuentro.publicar(self.fichero, {"puerto": 2})
        self.assertEqual(json.loads(self.fichero.read_text()), {"puerto": 2})
        otro()


class Arranque(ConCarpeta):
    """El ManAgents de verdad."""

    def arrancar(self, *opciones):
        """Con otra carpeta personal: así su bóveda, su configuración y sus datos tampoco son los de nadie."""
        casa = self.raiz / "casa"
        for carpeta in ("Boveda/Proyectos", "Projects"):
            (casa / carpeta).mkdir(parents=True, exist_ok=True)
        entorno = {
            "HOME": str(casa), "PATH": "/usr/bin:/bin", "TMPDIR": str(self.raiz), "XDG_RUNTIME_DIR": str(self.raiz), "LC_ALL": "es_ES.UTF-8",
        }
        proceso = subprocess.Popen([*ARRANQUE, *opciones], env=entorno, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(proceso.communicate)
        self.addCleanup(proceso.kill)
        return proceso

    def esperar_datos(self, proceso):
        limite = time.monotonic() + 20
        while time.monotonic() < limite:
            self.assertIsNone(proceso.poll())
            try:
                return json.loads(self.fichero.read_text())
            except (OSError, ValueError):
                time.sleep(0.02)
        self.fail("no se ha apuntado")

    def test_lo_apuntado_vale_para_hablar_con_el_y_al_pararlo_se_retira(self):
        proceso = self.arrancar("--escritorio")
        datos = self.esperar_datos(proceso)
        self.assertEqual((datos["pid"], datos["escritorio"]), (proceso.pid, True))
        self.assertEqual(datos["contrato"], encuentro.CONTRATO)
        conexion = http.client.HTTPConnection("127.0.0.1", datos["puerto"], timeout=10)
        self.addCleanup(conexion.close)
        conexion.request("GET", "/api/proyectos", headers={"X-ManAgents-Token": datos["llave"]})
        self.assertEqual(conexion.getresponse().status, 200)

        segundo = self.arrancar("--escritorio")
        _, errores = segundo.communicate(timeout=20)
        self.assertEqual(segundo.returncode, 1)
        self.assertIn("ya hay uno en marcha", errores)
        self.assertEqual(json.loads(self.fichero.read_text()), datos)

        proceso.send_signal(signal.SIGTERM)
        self.assertEqual(proceso.wait(20), 0)
        self.assertEqual(self.fichero.read_text(), "")

    def test_la_aplicacion_habla_el_mismo_contrato(self):
        suyo = (Path(__file__).parent.parent / "escritorio" / "src" / "encuentro.rs").read_text(encoding="utf-8")
        self.assertIn(f"pub const CONTRATO: u32 = {encuentro.CONTRATO};", suyo)

    def test_la_demostracion_no_se_apunta_sola(self):
        proceso = self.arrancar("--demo", "--no-abrir")
        while "http://" not in proceso.stdout.readline():
            self.assertIsNone(proceso.poll())
        self.assertFalse(self.fichero.exists())

    def test_la_demostracion_se_apunta_donde_se_le_diga(self):
        self.fichero = self.raiz / "otro.json"
        proceso = self.arrancar("--demo", "--escritorio", "--encuentro", str(self.fichero))
        self.assertEqual(self.esperar_datos(proceso)["pid"], proceso.pid)


if __name__ == "__main__":
    unittest.main()
