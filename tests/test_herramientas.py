"""El adaptador de herramienta: lo que el panel pide a «la herramienta de agentes» pasa por él."""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from managents import agentes, herramientas, sesiones
from managents.cuota import Cuota, Ventana
from managents.herramientas import Capacidades, FalloDeHerramienta
from managents.herramientas.claude_code import ClaudeCode
from tests.test_servidor import ID, OTRO_ID, ConServidor

PROYECTO = SimpleNamespace(nombre="Demo")
CONFIGURACION = SimpleNamespace(boveda=Path("/b"))


class AdaptadorDeClaudeCode(unittest.TestCase):
    def test_declara_lo_que_ofrece(self):
        herramienta = ClaudeCode()
        self.assertEqual(herramienta.nombre, "claude-code")
        self.assertEqual(
            herramienta.capacidades,
            Capacidades(
                reanudar=True, nombrar=True, listar_sesiones=True, uso=True, en_vivo=True, agente=True, cuota=True,
                borrar=True,
            ),
        )

    def test_la_orden_de_sesion_lleva_el_ejecutable_que_se_le_dio(self):
        orden = ClaudeCode(claude="/opt/claude").orden_de_sesion(PROYECTO, CONFIGURACION, Path("/r.md"), "2026-12-18")
        self.assertEqual(
            orden,
            ["/opt/claude", "--add-dir", "/b", "--append-system-prompt-file", "/r.md", "-n", "Demo · 2026-12-18"],
        )

    def test_reanudar_y_estrenar_con_identificador(self):
        herramienta = ClaudeCode()
        reanudada = herramienta.orden_de_sesion(PROYECTO, CONFIGURACION, Path("/r.md"), "hoy", reanudar=ID)
        self.assertEqual(reanudada[-2:], ["--resume", ID])
        estrenada = herramienta.orden_de_sesion(PROYECTO, CONFIGURACION, Path("/r.md"), "hoy", nueva=OTRO_ID)
        self.assertIn(OTRO_ID, estrenada)
        with self.assertRaises(ValueError):
            herramienta.orden_de_sesion(PROYECTO, CONFIGURACION, Path("/r.md"), "hoy", reanudar="no-es-un-id")

    def test_adjuntar_a_un_agente_lleva_el_ejecutable_y_el_identificador(self):
        self.assertEqual(ClaudeCode(claude="/opt/claude").orden_de_adjuntar("cb35fa6e"), ["/opt/claude", "attach", "cb35fa6e"])

    def test_la_orden_de_ficha_lleva_el_ejecutable_y_el_encargo(self):
        proyecto = SimpleNamespace(nombre="Demo", ruta=Path("/p/Demo"))
        orden = ClaudeCode(claude="/opt/claude").orden_de_ficha(proyecto, CONFIGURACION)
        self.assertEqual(orden[:4], ["/opt/claude", "--add-dir", "/b", "-n"])
        self.assertEqual(orden[4], "Ficha · Demo")
        self.assertIn("/p/Demo", orden[-1])

    def test_el_fallo_de_los_agentes_es_el_de_cualquier_herramienta(self):
        self.assertTrue(issubclass(agentes.Fallo, FalloDeHerramienta))
        self.assertIs(herramientas.FalloDeHerramienta, FalloDeHerramienta)

    def test_los_modelos_del_agente_son_los_de_agentes(self):
        self.assertEqual(set(ClaudeCode().modelos), set(agentes.MODELOS))


class CuotaDeClaudeCode(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.cache = Path(carpeta.name)
        self.configuracion = SimpleNamespace(cache=self.cache)
        self.fichero = self.cache / "cuota" / "claude-code.json"

    def test_lee_el_fichero_de_la_linea_de_estado(self):
        self.fichero.parent.mkdir()
        self.fichero.write_text(
            json.dumps(
                {
                    "t": 50.0,
                    "five_hour": {"used_percentage": 62.5, "resets_at": 1000},
                    "seven_day": {"used_percentage": 19, "resets_at": 5000},
                }
            ),
            encoding="utf-8",
        )
        cuota = ClaudeCode().cuota(self.configuracion, 100.0)
        self.assertEqual(cuota, Cuota(Ventana(62.5, 1000), Ventana(19, 5000), 50.0, None))

    def test_sin_fichero_es_sin_datos_y_dice_que_hace_falta_una_sesion_del_panel(self):
        cuota = ClaudeCode().cuota(self.configuracion, 100.0)
        self.assertEqual((cuota.cinco_horas, cuota.semanal, cuota.actualizada), (None, None, None))
        self.assertIn("Pro o Max", cuota.nota)
        self.assertIn("panel", cuota.nota)

    def test_fichero_roto_es_sin_datos(self):
        self.fichero.parent.mkdir()
        self.fichero.write_text("{roto", encoding="utf-8")
        self.assertIsNone(ClaudeCode().cuota(self.configuracion, 100.0).cinco_horas)


class Falsa:
    """Una herramienta de mentira: si el panel no pasa por ella, sus órdenes no aparecen."""

    nombre = "falsa"
    capacidades = Capacidades(
        reanudar=True, nombrar=True, listar_sesiones=True, uso=False, en_vivo=False, agente=True
    )
    modelos = ("uno",)

    def __init__(self, sesiones_de_mentira=()):
        self.sesiones_de_mentira = list(sesiones_de_mentira)

    def entorno_de_sesion(self):
        return {"FALSA": "1"}

    def listar_sesiones(self, proyecto, configuracion):
        return self.sesiones_de_mentira

    def orden_de_sesion(self, proyecto, configuracion, resumen, hoy, reanudar=None, nueva=None, ajustes=None):
        return ["falsa", "sesion", proyecto.nombre, f"reanudar={reanudar}"]

    def listar_agentes(self, proyecto):
        raise FalloDeHerramienta("la falsa no puede")


class ElPanelPasaPorElAdaptador(ConServidor):
    def setUp(self):
        super().setUp()
        sesion = sesiones.Sesion(
            id=ID, titulo="De mentira", fecha="2026-12-18", contexto=None, coste=None, rama="main", tamano=0,
            herramienta="falsa",
        )
        self.panel.herramienta = Falsa([sesion])

    def test_la_orden_de_la_sesion_la_da_la_herramienta(self):
        estado, _ = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "fuera": True})
        self.assertEqual(estado, 200)
        ((_, orden),) = self.lanzamientos
        self.assertEqual(orden, ["falsa", "sesion", "Demo", "reanudar=None"])

    def test_las_sesiones_que_se_pueden_reanudar_las_lista_la_herramienta(self):
        # ID no existe en disco: solo la herramienta de mentira la conoce.
        estado, _ = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "reanudar": ID, "fuera": True})
        self.assertEqual(estado, 200)
        self.assertEqual(self.lanzamientos[0][1], ["falsa", "sesion", "Demo", f"reanudar={ID}"])
        estado, _ = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "reanudar": OTRO_ID, "fuera": True})
        self.assertEqual(estado, 404)

    def test_un_fallo_de_la_herramienta_llega_como_error_del_panel(self):
        estado, datos = self.pedir("GET", "/api/agentes?nombre=Demo")
        self.assertEqual(estado, 500)
        self.assertIn("la falsa no puede", str(datos))


if __name__ == "__main__":
    unittest.main()
