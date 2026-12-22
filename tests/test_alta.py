import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from managents import alta, boveda, config, servicios

INICIO = """# Inicio

## Proyectos

- [[Proyectos/Demo/Ficha|Demo]] — la de antes

## Cómo se usa

Texto que sigue igual.
"""
IDENTIDAD = {
    "GIT_AUTHOR_NAME": "Prueba", "GIT_AUTHOR_EMAIL": "prueba@example.com",
    "GIT_COMMITTER_NAME": "Prueba", "GIT_COMMITTER_EMAIL": "prueba@example.com",
    "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null",
}  # fmt: skip


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        raiz = Path(tmp.name)
        self.repos, self.boveda = raiz / "Projects", raiz / "Boveda"
        self.repos.mkdir()
        (self.boveda / "Proyectos").mkdir(parents=True)
        self.inicio = self.boveda / "Inicio.md"
        self.inicio.write_text(INICIO, encoding="utf-8")
        self.configuracion = config.Configuracion(boveda=self.boveda, proyectos=self.repos)
        entorno = mock.patch.dict(os.environ, IDENTIDAD)
        entorno.start()
        self.addCleanup(entorno.stop)

    def crear(self, nombre="Mareógrafo", resumen="Avisa de la marea", tarea="", **mas):
        return alta.crear(self.configuracion, nombre, resumen, tarea, hoy="2026-12-22", **mas)

    def git(self, *orden):
        return subprocess.run(
            ["git", *orden], cwd=self.repos / "Mareógrafo", capture_output=True, text=True, check=True
        ).stdout.strip()

    def nada_nuevo(self):
        self.assertEqual(list(self.repos.iterdir()), [])
        self.assertEqual(list((self.boveda / "Proyectos").iterdir()), [])
        self.assertEqual(self.inicio.read_text(encoding="utf-8"), INICIO)


class Crear(Base):
    def test_managents_lo_descubre_con_su_ficha(self):
        self.assertEqual(self.crear(), "Mareógrafo")
        (proyecto,) = config.descubrir(self.configuracion)
        self.assertEqual(proyecto.nombre, "Mareógrafo")
        self.assertEqual(proyecto.ruta, self.repos / "Mareógrafo")
        self.assertTrue(proyecto.existe)
        self.assertEqual(proyecto.cabecera["resumen"], "Avisa de la marea")
        self.assertEqual(proyecto.cabecera["estado"], "activo")
        for nota in ("Tareas.md", "Tareas-hechas.md", "Bitacora.md", "Mapa.md"):
            self.assertTrue((proyecto.notas / nota).is_file(), nota)

    def test_el_repo_nace_con_un_commit_y_limpio(self):
        self.crear()
        self.assertEqual(self.git("rev-list", "--count", "HEAD"), "1")
        self.assertEqual(self.git("branch", "--show-current"), "main")
        self.assertEqual(self.git("ls-files"), "README.md")
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual((self.repos / "Mareógrafo/README.md").read_text(encoding="utf-8"), "# Mareógrafo\n\nAvisa de la marea\n")

    def test_la_primera_tarea_queda_abierta_y_es_por_donde_seguir(self):
        self.crear(tarea="Leer la tabla de mareas")
        notas = self.boveda / "Proyectos/Mareógrafo"
        (tarea,) = boveda.leer_tareas(boveda.leer(notas / "Tareas.md"))
        self.assertEqual((tarea.texto, tarea.hecha, tarea.ambito), ("Leer la tabla de mareas", False, "Desarrollo"))
        self.assertIn("- Seguir por: Leer la tabla de mareas", boveda.leer(notas / "Bitacora.md"))

    def test_sin_tarea_no_hay_ninguna(self):
        self.crear()
        self.assertEqual(boveda.leer_tareas(boveda.leer(self.boveda / "Proyectos/Mareógrafo/Tareas.md")), [])

    def test_se_enlaza_detras_del_ultimo_proyecto_de_inicio(self):
        self.crear()
        antes = "- [[Proyectos/Demo/Ficha|Demo]] — la de antes\n"
        self.assertEqual(
            self.inicio.read_text(encoding="utf-8"),
            INICIO.replace(antes, antes + "- [[Proyectos/Mareógrafo/Ficha|Mareógrafo]] — Avisa de la marea\n"),
        )

    def test_sin_inicio_se_crea_igual_y_no_se_inventa(self):
        self.inicio.unlink()
        self.crear()
        self.assertFalse(self.inicio.exists())
        self.assertEqual(len(config.descubrir(self.configuracion)), 1)

    def test_los_saltos_de_linea_no_meten_claves_en_la_cabecera_ni_abren_comentarios(self):
        self.crear(resumen="Una cosa\nruta: /etc", tarea="Una <!-- cosa\n- [ ] otra")
        (proyecto,) = config.descubrir(self.configuracion)
        self.assertEqual(proyecto.ruta, self.repos / "Mareógrafo")
        self.assertEqual(proyecto.cabecera["resumen"], "Una cosa ruta: /etc")
        self.assertEqual(len(boveda.leer_tareas(boveda.leer(proyecto.notas / "Tareas.md"))), 1)


class NoCrear(Base):
    def test_un_nombre_que_no_vale_no_crea_nada(self):
        for nombre in ("", "  ", ".oculto", "../fuera", "a/b", "-rf", "a\nb", "a]]b", "a" * 61):
            with self.subTest(nombre=nombre), self.assertRaises(alta.NoSePuede) as fallo:
                self.crear(nombre)
            self.assertEqual(fallo.exception.codigo, 400)
        self.nada_nuevo()

    def test_hay_que_decir_que_es(self):
        with self.assertRaisesRegex(alta.NoSePuede, "qué es"):
            self.crear(resumen=" \n ")
        self.nada_nuevo()

    def test_si_ya_hay_carpeta_o_notas_no_se_toca_nada(self):
        for donde in (self.repos, self.boveda / "Proyectos"):
            with self.subTest(donde=donde.name):
                existente = donde / "MAREÓGRAFO"
                existente.mkdir()
                (existente / "mio.txt").write_text("mío", encoding="utf-8")
                with self.assertRaisesRegex(alta.NoSePuede, "Ya hay") as fallo:
                    self.crear()
                self.assertEqual(fallo.exception.codigo, 409)
                self.assertEqual((existente / "mio.txt").read_text(encoding="utf-8"), "mío")
                (existente / "mio.txt").unlink()
                existente.rmdir()
                self.nada_nuevo()

    def test_si_git_falla_se_deshace_todo_y_se_dice_por_que(self):
        def ejecutar(orden, *resto, **mas):
            if "commit" in orden:
                return servicios.Resultado(1, "", "un gancho lo ha rechazado")
            return servicios.ejecutar(orden, *resto, **mas)

        with self.assertRaisesRegex(alta.NoSePuede, "un gancho lo ha rechazado") as fallo:
            self.crear(ejecutar=ejecutar)
        self.assertEqual(fallo.exception.codigo, 500)
        self.nada_nuevo()

    def test_sin_identidad_en_git_se_dice_como_ponerla(self):
        for variable in IDENTIDAD:
            if "CONFIG" not in variable:
                del os.environ[variable]
        sin_adivinar = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "user.useConfigOnly", "GIT_CONFIG_VALUE_0": "true"}
        with mock.patch.dict(os.environ, sin_adivinar):
            with self.assertRaisesRegex(alta.NoSePuede, "Git no sabe quién firma"):
                self.crear()
        self.nada_nuevo()

    def test_sin_git_instalado_se_deshace_todo(self):
        def ejecutar(*_, **__):
            raise FileNotFoundError("git")

        with self.assertRaisesRegex(alta.NoSePuede, "git"):
            self.crear(ejecutar=ejecutar)
        self.nada_nuevo()

    def test_si_falla_inicio_tambien_se_deshace(self):
        with mock.patch.object(alta, "_enlazar", side_effect=PermissionError("Inicio.md")):
            with self.assertRaisesRegex(alta.NoSePuede, "Inicio.md"):
                self.crear()
        self.nada_nuevo()
