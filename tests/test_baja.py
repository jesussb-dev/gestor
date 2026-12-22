import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import unquote

from managents import alta, baja, boveda, config, servicios
from tests.test_alta import IDENTIDAD, INICIO


class Base(unittest.TestCase):
    NOMBRE = "Mareógrafo"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name).resolve()
        rutas = {clave: self.raiz / clave for clave in config._RUTAS}
        self.configuracion = config.Configuracion(**rutas)
        (self.configuracion.boveda / "Proyectos").mkdir(parents=True)
        self.inicio = self.configuracion.boveda / "Inicio.md"
        self.inicio.write_text(INICIO, encoding="utf-8")
        entorno = mock.patch.dict(os.environ, IDENTIDAD)
        entorno.start()
        self.addCleanup(entorno.stop)
        alta.crear(self.configuracion, self.NOMBRE, "Avisa de la marea", "", hoy="2026-12-22")
        self.repo = self.configuracion.proyectos / self.NOMBRE
        self.notas = self.configuracion.boveda / "Proyectos" / self.NOMBRE
        self.ficheros, self.fichas = self.configuracion.papelera / "files", self.configuracion.papelera / "info"

    def proyecto(self, nombre=None):
        (suyo,) = [p for p in config.descubrir(self.configuracion) if p.nombre == (nombre or self.NOMBRE)]
        return suyo

    def con_ruta(self, ruta, nombre=None):
        """La ficha de ese proyecto (se crea si no está) apunta a `ruta`."""
        ficha = self.configuracion.boveda / "Proyectos" / (nombre or self.NOMBRE) / "Ficha.md"
        ficha.parent.mkdir(exist_ok=True)
        ficha.write_text(f"---\nruta: {ruta}\n---\n", encoding="utf-8")

    def borrar(self, nombre=None, confirmacion=None):
        return baja.borrar(self.configuracion, self.proyecto(nombre), confirmacion or nombre or self.NOMBRE)

    def git(self, *orden, en=None):
        subprocess.run(["git", *orden], cwd=en or self.repo, capture_output=True, check=True)

    def se_niega(self, motivo, nombre=None, codigo=409):
        with self.assertRaises(baja.NoSePuede) as caso:
            self.borrar(nombre)
        self.assertEqual(caso.exception.codigo, codigo)
        self.assertIn(motivo, str(caso.exception))
        self.assertFalse(self.ficheros.exists() and list(self.ficheros.iterdir()))


class Borrar(Base):
    def test_la_carpeta_y_las_notas_van_enteras_a_la_papelera(self):
        en_la_papelera = self.borrar()
        self.assertFalse(self.repo.exists() or self.notas.exists())
        self.assertEqual([p.nombre for p in config.descubrir(self.configuracion)], [])
        carpeta, notas = map(Path, en_la_papelera)
        self.assertTrue((carpeta / ".git").is_dir())
        self.assertIn("Avisa de la marea", boveda.leer(notas / "Ficha.md"))

    def test_cada_cosa_dice_de_donde_salio_para_poder_restaurarla(self):
        for ruta, origen in zip(self.borrar(), (self.repo, self.notas), strict=True):
            lineas = (self.fichas / f"{Path(ruta).name}.trashinfo").read_text(encoding="ascii").splitlines()
            self.assertEqual(lineas[0], "[Trash Info]")
            self.assertEqual(unquote(lineas[1].removeprefix("Path=")), str(origen))
            self.assertRegex(lineas[2], r"^DeletionDate=\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d$")

    def test_de_inicio_solo_se_quita_su_linea(self):
        self.assertIn(f"[[Proyectos/{self.NOMBRE}/", self.inicio.read_text(encoding="utf-8"))
        self.borrar()
        self.assertEqual(self.inicio.read_text(encoding="utf-8"), INICIO)

    def test_lo_que_ya_hay_en_la_papelera_con_ese_nombre_no_se_pisa(self):
        # Uno sin su ficha y vacío, que `rename` sustituiría sin avisar, y una ficha sin su carpeta.
        (self.ficheros / self.NOMBRE).mkdir(parents=True)
        self.fichas.mkdir()
        ajena = self.fichas / f"{self.NOMBRE}.2.trashinfo"
        ajena.write_text("de otro", encoding="utf-8")
        carpeta, notas = self.borrar()
        self.assertEqual([Path(carpeta).name, Path(notas).name], [f"{self.NOMBRE}.3", f"{self.NOMBRE}.4"])
        self.assertEqual(list((self.ficheros / self.NOMBRE).iterdir()), [])
        self.assertEqual(ajena.read_text(encoding="utf-8"), "de otro")

    def test_sin_ficha_va_solo_la_carpeta_y_sin_carpeta_solo_las_notas(self):
        (self.configuracion.proyectos / "Suelta").mkdir()
        self.assertEqual(self.borrar("Suelta"), [str(self.ficheros / "Suelta")])
        self.con_ruta(self.configuracion.proyectos / "ya-no-esta", "Vieja")
        self.assertEqual(self.borrar("Vieja"), [str(self.ficheros / "Vieja")])
        self.assertTrue((self.ficheros / "Vieja" / "Ficha.md").is_file())
        self.assertTrue(self.repo.exists() and self.notas.exists())

    def test_con_otro_nombre_no_se_borra(self):
        for escrito in ("mareógrafo", "Mareografo", "Mareógrafo2", " "):
            with self.subTest(escrito), self.assertRaises(baja.NoSePuede) as caso:
                self.borrar(confirmacion=escrito)
            self.assertEqual(caso.exception.codigo, 400)
            self.assertIn("no es el nombre", str(caso.exception))
        self.assertTrue(self.repo.exists() and self.notas.exists())

    def test_la_tilde_vale_escrita_de_las_dos_formas(self):
        self.borrar(confirmacion="Mareo\u0301grafo")
        self.assertFalse(self.repo.exists())


class SiFalla(Base):
    def todo_en_su_sitio(self):
        self.assertTrue((self.repo / ".git").is_dir() and (self.notas / "Ficha.md").is_file())
        self.assertEqual([*self.ficheros.iterdir(), *self.fichas.iterdir()], [])
        self.assertIn(f"[[Proyectos/{self.NOMBRE}/", self.inicio.read_text(encoding="utf-8", errors="replace"))

    def test_si_no_se_pueden_mover_las_notas_vuelve_la_carpeta(self):
        mover = os.rename

        def rename(origen, destino):
            if Path(origen) == self.notas:
                raise PermissionError(13, "Permission denied")
            mover(origen, destino)

        with mock.patch.object(baja.os, "rename", rename), self.assertRaises(baja.NoSePuede) as caso:
            self.borrar()
        self.assertEqual(caso.exception.codigo, 500)
        self.assertIn("todo sigue en su sitio", str(caso.exception))
        self.todo_en_su_sitio()

    def test_si_inicio_no_se_puede_leer_vuelve_todo(self):
        with self.inicio.open("ab") as fichero:
            fichero.write(b"\xff\n")
        with self.assertRaises(baja.NoSePuede) as caso:
            self.borrar()
        self.assertIn("todo sigue en su sitio", str(caso.exception))
        self.todo_en_su_sitio()

    def test_si_tampoco_se_puede_devolver_dice_donde_ha_quedado(self):
        mover = os.rename

        def rename(origen, destino):
            if Path(origen) != self.repo:
                raise PermissionError(13, "Permission denied")
            mover(origen, destino)

        with mock.patch.object(baja.os, "rename", rename), self.assertRaises(baja.NoSePuede) as caso:
            self.borrar()
        self.assertIn(str(self.ficheros / self.NOMBRE), str(caso.exception))
        self.assertTrue((self.fichas / f"{self.NOMBRE}.trashinfo").is_file())


class LoQueNoSeBorra(Base):
    def test_una_carpeta_de_fuera_de_la_de_proyectos(self):
        fuera = self.raiz / "personal"
        fuera.mkdir()
        for ruta in (fuera, self.raiz, self.configuracion.proyectos, self.repo / ".." / ".." / "personal"):
            with self.subTest(ruta):
                self.con_ruta(ruta)
                self.se_niega("no está dentro de")
        self.assertTrue(fuera.is_dir())

    def test_un_enlace(self):
        enlace = self.configuracion.proyectos / "Enlace"
        enlace.symlink_to(self.repo)
        self.con_ruta(enlace, "Enlace")
        self.se_niega("es un enlace", "Enlace")

    def test_la_carpeta_que_comparte_o_contiene_otro_proyecto(self):
        for ruta in (self.repo, self.repo / "dentro"):
            with self.subTest(ruta):
                self.con_ruta(ruta, "Otro")
                self.se_niega("la de «Otro»")

    def test_la_que_guarda_algo_que_managents_necesita(self):
        for clave in ("boveda", "papelera", "datos"):
            with self.subTest(clave):
                suya = config.Configuracion(**{**vars(self.configuracion), clave: self.repo / clave})
                self.assertIn(str(self.repo / clave), " ".join(baja.impedimentos(suya, self.proyecto())))

    def test_managents_que_esta_en_marcha(self):
        with mock.patch.object(baja, "__file__", str(self.repo / "managents" / "baja.py")):
            self.se_niega("no se puede borrar a sí mismo")

    def test_con_la_papelera_en_otro_disco(self):
        with mock.patch.object(baja, "_disco", return_value=-1):
            self.se_niega("está en otro disco")

    def test_uno_normal_no_tiene_impedimentos(self):
        self.assertEqual(baja.impedimentos(self.configuracion, self.proyecto()), [])


class Avisos(Base):
    def avisos(self, **mas):
        return baja.avisos(self.proyecto(), **mas)

    def test_sin_remoto_y_limpio_solo_avisa_del_remoto(self):
        self.assertEqual(self.avisos(), ["El repo no tiene remoto: no hay otra copia de él."])

    def test_cambios_commits_sin_subir_y_worktrees(self):
        remoto = self.raiz / "remoto.git"
        self.git("init", "-q", "--bare", str(remoto))
        self.git("remote", "add", "origin", str(remoto))
        self.git("push", "-q", "origin", "main")
        self.assertEqual(self.avisos(), [])
        self.git("commit", "-q", "--allow-empty", "-m", "otro")
        self.git("worktree", "add", "-q", str(self.raiz / "aparte"))
        (self.repo / "nuevo.txt").write_text("x", encoding="utf-8")
        cambios, commits, worktrees = self.avisos()
        self.assertEqual((cambios, commits), ("Ficheros con cambios sin commit: 1.", "Commits sin subir: 1."))
        self.assertIn("worktrees del repo: 1.", worktrees)

    def test_sin_git_o_si_git_no_contesta_se_dice(self):
        self.assertIn("Git no ha contestado", self.avisos(ejecutar=lambda *_: servicios.Resultado(None, "", ""))[0])
        self.assertIn("Git no ha contestado", self.avisos(ejecutar=mock.Mock(side_effect=FileNotFoundError))[0])
        (self.repo / ".git").rename(self.raiz / "aparte.git")
        self.assertIn("no tiene git", self.avisos()[0])


if __name__ == "__main__":
    unittest.main()
