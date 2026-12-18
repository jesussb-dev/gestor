"""El adaptador de herramienta: lo que el panel pide a «la herramienta de agentes» pasa por él."""

import unittest
from pathlib import Path
from types import SimpleNamespace

from gestor import agentes, herramientas, sesiones
from gestor.herramientas import Capacidades, FalloDeHerramienta
from gestor.herramientas.claude_code import ClaudeCode
from tests.test_servidor import ID, OTRO_ID, ConServidor

PROYECTO = SimpleNamespace(nombre="Demo")
CONFIGURACION = SimpleNamespace(boveda=Path("/b"))


class AdaptadorDeClaudeCode(unittest.TestCase):
    def test_declara_lo_que_ofrece(self):
        herramienta = ClaudeCode()
        self.assertEqual(herramienta.nombre, "claude-code")
        self.assertEqual(
            herramienta.capacidades,
            Capacidades(reanudar=True, nombrar=True, listar_sesiones=True, uso=True, en_vivo=True, agente=True),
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
            id=ID, titulo="De mentira", fecha="2026-12-18", contexto=None, coste=None, rama="main", tamano=0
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
