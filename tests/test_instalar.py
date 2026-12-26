"""El instalador de la aplicación de escritorio, en una cuenta desechable y con un programa cualquiera en su lugar."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ESCRITORIO = Path(__file__).parent.parent / "escritorio"
NOMBRE = "io.github.jesussb_dev.ManAgents"


class Instalar(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name)
        self.casa = self.raiz / "una casa"
        self.casa.mkdir()
        # Como la descarga: el programa al lado del guion.
        self.paquete = self.raiz / "paquete"
        shutil.copytree(ESCRITORIO / "recursos", self.paquete / "recursos")
        shutil.copy(ESCRITORIO / "instalar.sh", self.paquete)
        shutil.copy(shutil.which("bash"), self.paquete / "managents-escritorio")
        self.programa = self.casa / ".local/bin/managents-escritorio"
        self.entrada = self.casa / f".local/share/applications/{NOMBRE}.desktop"
        self.icono = self.casa / f".local/share/icons/hicolor/scalable/apps/{NOMBRE}.svg"
        self.trucos = self.raiz / "trucos"
        self.trucos.mkdir()

    def truco(self, nombre, guion):
        fichero = self.trucos / nombre
        fichero.write_text(f"#!/bin/sh\n{guion}\n")
        fichero.chmod(0o755)

    def instalar(self, *argumentos, codigo=0, **entorno):
        entorno = {"HOME": str(self.casa), "PATH": f"{self.trucos}:/usr/bin:/bin", "LANG": "es_ES.UTF-8", **entorno}
        hecho = subprocess.run(
            ["bash", self.paquete / "instalar.sh", *argumentos], env=entorno, text=True, capture_output=True, timeout=30
        )
        self.assertEqual(hecho.returncode, codigo, hecho.stdout + hecho.stderr)
        return hecho.stdout + hecho.stderr

    def ficheros(self):
        return {fichero for fichero in self.casa.rglob("*") if fichero.is_file()}

    def test_pone_tres_ficheros_y_quitarla_no_toca_lo_demas(self):
        ajenos = [self.casa / ".local/bin/managents", self.casa / ".local/share/managents/escritorio.json"]
        for ajeno in ajenos:
            ajeno.parent.mkdir(parents=True, exist_ok=True)
            ajeno.write_text("")
            ajeno.chmod(0o755)
        self.assertNotIn("pipx", self.instalar())
        self.assertEqual(self.ficheros(), {*ajenos, self.programa, self.entrada, self.icono})
        self.assertTrue(os.access(self.programa, os.X_OK))
        self.instalar()  # otra vez, para actualizarla
        self.assertEqual(self.ficheros(), {*ajenos, self.programa, self.entrada, self.icono})
        self.instalar("--quitar")
        self.assertEqual(self.ficheros(), set(ajenos))
        self.instalar("--quitar")

    def test_respeta_donde_se_guardan_los_datos(self):
        self.instalar(XDG_DATA_HOME=str(self.raiz / "datos"))
        self.assertEqual(self.ficheros(), {self.programa})
        self.assertTrue((self.raiz / f"datos/applications/{NOMBRE}.desktop").is_file())

    def test_el_menu_lleva_la_ruta_entera_aunque_sea_rara(self):
        self.casa = self.raiz / 'casa de "Ana" $5 100% \\ `x`'
        self.casa.mkdir()
        self.instalar()
        entrada = (self.casa / f".local/share/applications/{NOMBRE}.desktop").read_text()
        linea = next(linea for linea in entrada.splitlines() if linea.startswith("Exec="))
        # Lo que hace quien la lee: primero los escapes del fichero, luego las comillas, luego los %.
        texto = linea.removeprefix("Exec=").replace("\\\\", "\\")
        self.assertEqual((texto[0], texto[-1]), ('"', '"'))
        leido, resto = "", iter(texto[1:-1])
        for letra in resto:
            leido += next(resto) if letra == "\\" else letra
        self.assertEqual(leido.replace("%%", "%"), str(self.casa / ".local/bin/managents-escritorio"))

    def test_se_actualiza_con_la_aplicacion_abierta(self):
        self.instalar()
        abierta = subprocess.Popen([self.programa, "-c", "read algo"], stdin=subprocess.PIPE)
        self.addCleanup(abierta.communicate)
        self.instalar()
        self.assertIsNone(abierta.poll())

    def test_avisa_a_kde_con_el_icono_ya_puesto(self):
        apunte = self.raiz / "avisos"
        self.truco("gdbus", f"[ -f '{self.icono}' ] && echo puesto \"$@\" >> '{apunte}' || echo quitado \"$@\" >> '{apunte}'; exit 1")
        self.instalar()  # aunque el aviso falle, queda instalada
        self.instalar("--quitar")
        aviso = "emit --session --object-path /KIconLoader --signal org.kde.KIconLoader.iconChanged 0"
        self.assertEqual(apunte.read_text().splitlines(), [f"puesto {aviso}", f"quitado {aviso}"])

    def test_si_faltan_bibliotecas_lo_dice_y_no_toca_nada(self):
        self.truco("ldd", "echo '	libadwaita-1.so.0 => not found'")
        for sistema, orden in [("ID=arch", "pacman"), ("ID=linuxmint\nID_LIKE='ubuntu debian'", "apt"), ("ID=otra", "GTK 4.14")]:
            fichero = self.raiz / "os-release"
            fichero.write_text(sistema)
            dicho = self.instalar(codigo=1, OS_RELEASE=str(fichero))
            self.assertIn("libadwaita-1.so.0", dicho)
            self.assertIn(orden, dicho)
        self.assertEqual(self.ficheros(), set())

    def test_en_un_sistema_mas_viejo_lo_dice(self):
        self.truco("ldd", "echo \"x: /lib/libc.so.6: version \\`GLIBC_2.39' not found (required by x)\" >&2; exit 1")
        self.assertIn("no vale para tu sistema", self.instalar(codigo=1))
        self.assertEqual(self.ficheros(), set())

    def test_sin_managents_dice_como_instalarlo(self):
        self.assertIn("pipx install", self.instalar())
        self.assertIn("The “managents” command", self.instalar(LANG="en_US.UTF-8"))

    def test_un_argumento_que_no_conoce_no_instala(self):
        self.instalar("--otra", codigo=1)
        self.assertEqual(self.ficheros(), set())


if __name__ == "__main__":
    unittest.main()
