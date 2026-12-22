import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from managents import config, lanzador

ID = "11111111-1111-4111-8111-111111111111"


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name)
        self.notas = self.raiz / "Boveda" / "Proyectos" / "Demo"
        self.notas.mkdir(parents=True)
        (self.raiz / "Boveda" / "Agente").mkdir()
        self.configuracion = config.Configuracion(
            boveda=self.raiz / "Boveda", proyectos=self.raiz / "Projects", cache=self.raiz / "cache"
        )
        self.proyecto = config.Proyecto("Demo", Path("/tmp/demo"), self.notas, {}, True)


class OrdenDeSesion(Base):
    def test_una_sesion_nueva_lleva_nombre_boveda_y_resumen(self):
        orden = lanzador.orden_de_sesion(self.proyecto, self.configuracion, Path("/c/Demo.md"), hoy="2026-11-12")
        self.assertEqual(
            orden,
            [
                "claude",
                "--add-dir",
                str(self.raiz / "Boveda"),
                "--append-system-prompt-file",
                "/c/Demo.md",
                "-n",
                "Demo · 2026-11-12",
            ],
        )

    def test_al_reanudar_se_pasa_el_identificador_y_no_se_cambia_el_nombre(self):
        orden = lanzador.orden_de_sesion(
            self.proyecto, self.configuracion, Path("/c/Demo.md"), hoy="2026-11-12", reanudar=ID
        )
        self.assertEqual(orden[-2:], ["--resume", ID])
        self.assertNotIn("-n", orden)
        self.assertIn("--append-system-prompt-file", orden)

    def test_no_reanuda_algo_que_no_sea_un_identificador_de_sesion(self):
        with self.assertRaises(ValueError):
            lanzador.orden_de_sesion(
                self.proyecto, self.configuracion, Path("/c/Demo.md"), hoy="2026-11-12", reanudar="--dangerously"
            )

    def test_una_sesion_nueva_puede_nacer_con_su_identificador(self):
        orden = lanzador.orden_de_sesion(
            self.proyecto, self.configuracion, Path("/c/Demo.md"), hoy="2026-11-12", nueva=ID
        )
        self.assertEqual(orden[-4:], ["--session-id", ID, "-n", "Demo · 2026-11-12"])

    def test_con_ajustes_la_sesion_lleva_los_suyos_propios(self):
        nueva = lanzador.orden_de_sesion(
            self.proyecto, self.configuracion, Path("/c/Demo.md"), hoy="2026-11-12", nueva=ID, ajustes=Path("/c/vivo/a.json")
        )
        self.assertEqual(nueva[nueva.index("--settings") + 1], "/c/vivo/a.json")
        self.assertEqual(nueva[-4:], ["--session-id", ID, "-n", "Demo · 2026-11-12"])
        reanudada = lanzador.orden_de_sesion(
            self.proyecto, self.configuracion, Path("/c/Demo.md"), hoy="2026-11-12", reanudar=ID, ajustes=Path("/c/vivo/a.json")
        )
        self.assertEqual(reanudada[reanudada.index("--settings") + 1], "/c/vivo/a.json")
        self.assertEqual(reanudada[-2:], ["--resume", ID])

    def test_el_identificador_nuevo_tiene_que_serlo(self):
        for mal in ("--bare", "", "123"):
            with self.subTest(mal=mal), self.assertRaises(ValueError):
                lanzador.orden_de_sesion(
                    self.proyecto, self.configuracion, Path("/c/Demo.md"), hoy="2026-11-12", nueva=mal
                )

    def test_no_se_reanuda_y_se_estrena_a_la_vez(self):
        with self.assertRaises(ValueError):
            lanzador.orden_de_sesion(
                self.proyecto, self.configuracion, Path("/c/Demo.md"), hoy="2026-11-12", reanudar=ID, nueva=ID
            )


class EntornoDeSesion(unittest.TestCase):
    def test_no_hereda_las_marcas_de_la_sesion_de_claude_desde_la_que_se_arranco_managents(self):
        heredado = {
            "PATH": "/usr/bin",
            "HOME": "/home/alguien",
            "CLAUDECODE": "1",
            "CLAUDE_CODE_CHILD_SESSION": "1",
            "CLAUDE_CODE_ENTRYPOINT": "cli",
            "CLAUDE_CODE_EXECPATH": "/x/claude",
            "CLAUDE_CODE_MESSAGING_SOCKET": "/run/x.sock",
            "CLAUDE_CODE_MESSAGING_TOKEN": "secreto",
            "CLAUDE_CODE_SESSION_ATTENDED": "1",
            "CLAUDE_CODE_SESSION_ID": ID,
            "CLAUDE_PID": "1989",
            "AI_AGENT": "claude-code",
        }
        self.assertEqual(lanzador.entorno_de_sesion(heredado), {"PATH": "/usr/bin", "HOME": "/home/alguien"})

    def test_conserva_lo_que_la_persona_haya_configurado_para_claude(self):
        suyo = {
            "PATH": "/usr/bin",
            "ANTHROPIC_API_KEY": "clave",
            "CLAUDE_CONFIG_DIR": "/c",
            "CLAUDE_CODE_USE_BEDROCK": "1",
            "CLAUDE_EFFORT": "high",
        }
        self.assertEqual(lanzador.entorno_de_sesion(suyo), suyo)

    def test_sin_argumento_parte_del_entorno_de_managents(self):
        with mock.patch.dict("os.environ", {"CLAUDE_CODE_CHILD_SESSION": "1", "MANAGENTS_DE_PRUEBA": "si"}):
            entorno = lanzador.entorno_de_sesion()
        self.assertEqual(entorno.get("MANAGENTS_DE_PRUEBA"), "si")
        self.assertNotIn("CLAUDE_CODE_CHILD_SESSION", entorno)


class OrdenDeFicha(Base):
    def test_abre_una_sesion_con_la_boveda_y_el_encargo_de_redactar_la_ficha(self):
        nuevo = config.Proyecto("Nuevo", Path("/tmp/nuevo"), None, {}, True)
        orden = lanzador.orden_de_ficha(nuevo, self.configuracion)
        self.assertEqual(orden[:5], ["claude", "--add-dir", str(self.raiz / "Boveda"), "-n", "Ficha · Nuevo"])
        encargo = orden[5]
        self.assertEqual(len(orden), 6)
        self.assertIn(str(self.raiz / "Boveda" / "Proyectos" / "Nuevo"), encargo)
        self.assertIn("ruta: /tmp/nuevo", encargo)
        self.assertIn(str(self.raiz / "Boveda" / "Plantillas"), encargo)

    def test_con_ajustes_la_sesion_de_la_ficha_lleva_los_suyos(self):
        nuevo = config.Proyecto("Nuevo", Path("/tmp/nuevo"), None, {}, True)
        sin = lanzador.orden_de_ficha(nuevo, self.configuracion)
        con = lanzador.orden_de_ficha(nuevo, self.configuracion, ajustes=Path("/c/vivo/a.json"))
        self.assertEqual(con[con.index("--settings") + 1], "/c/vivo/a.json")
        self.assertEqual([parte for parte in con if parte not in ("--settings", "/c/vivo/a.json")], sin)
        self.assertEqual(con[-1], sin[-1])  # el encargo sigue siendo lo último


class OrdenDeDefinir(Base):
    def test_es_una_sesion_nueva_que_acaba_en_el_encargo(self):
        notas = self.raiz / "Boveda" / "Proyectos" / "Nuevo"
        nuevo = config.Proyecto("Nuevo", Path("/tmp/nuevo"), notas, {}, True)
        identificador = "11111111-1111-4111-8111-111111111111"
        argumentos = (nuevo, self.configuracion, Path("/c/resumen.md"), "2026-12-22")
        orden = lanzador.orden_de_definir(*argumentos, nueva=identificador, ajustes=Path("/c/a.json"))
        self.assertEqual(
            orden[:-1], lanzador.orden_de_sesion(*argumentos, nueva=identificador, ajustes=Path("/c/a.json"))
        )
        self.assertIn(str(notas), orden[-1])
        self.assertIn("No escribas código todavía", orden[-1])


class OrdenDeTerminal(Base):
    def test_pone_la_carpeta_del_proyecto_y_la_orden_detras(self):
        self.assertEqual(
            lanzador.orden_de_terminal(self.configuracion, Path("/tmp/demo"), ["claude", "-n", "x"]),
            ["konsole", "--separate", "--workdir", "/tmp/demo", "-e", "claude", "-n", "x"],
        )


class GuardarResumen(Base):
    def test_escribe_el_resumen_del_proyecto_con_las_reglas_de_la_boveda(self):
        (self.notas / "Ficha.md").write_text("# Demo\n\nUna cosa de prueba.\n", encoding="utf-8")
        (self.raiz / "Boveda" / "Agente" / "Reglas.md").write_text("Busca primero en la bóveda.\n", encoding="utf-8")
        ruta = lanzador.guardar_resumen(self.proyecto, self.configuracion)
        self.assertEqual(ruta, self.raiz / "cache" / "resumen" / "Demo.md")
        texto = ruta.read_text(encoding="utf-8")
        self.assertIn("Una cosa de prueba.", texto)
        self.assertIn("Busca primero en la bóveda.", texto)


class Lanzar(Base):
    def test_abre_la_terminal_en_la_carpeta_del_proyecto_sin_esperar(self):
        llamadas = []

        class Proceso:
            def wait(self):
                return 0

        def abrir(orden, **opciones):
            llamadas.append((orden, opciones))
            return Proceso()

        lanzador.lanzar(self.configuracion, Path("/tmp/demo"), ["claude", "-n", "x"], abrir=abrir)
        ((orden, opciones),) = llamadas
        self.assertEqual(orden, ["konsole", "--separate", "--workdir", "/tmp/demo", "-e", "claude", "-n", "x"])
        self.assertEqual(opciones["cwd"], "/tmp/demo")
        self.assertTrue(opciones["start_new_session"])

    def test_recoge_el_proceso_cuando_termina_para_no_dejar_zombis(self):
        self.configuracion.terminal = [sys.executable, "-c", "pass"]
        proceso = lanzador.lanzar(self.configuracion, self.raiz, ["sin-uso"])
        limite = time.monotonic() + 5
        while proceso.returncode is None and time.monotonic() < limite:
            time.sleep(0.01)
        self.assertEqual(proceso.returncode, 0)


if __name__ == "__main__":
    unittest.main()
