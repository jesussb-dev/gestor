"""OpenCode como segunda herramienta: su orden, su configuración y su paso por el panel."""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from gestor import config, servidor
from gestor.herramientas import Capacidades
from gestor.herramientas.opencode import OpenCode
from tests.test_config import CarpetaTemporal
from tests.test_servidor import ID, ConServidor

PROYECTO = SimpleNamespace(nombre="Demo")
MODELO = "opencode/deepseek-v4.1-flash-free"


class Adaptador(unittest.TestCase):
    def test_declara_lo_poco_que_ofrece(self):
        self.assertEqual(
            OpenCode(MODELO).capacidades,
            Capacidades(
                reanudar=False, nombrar=False, listar_sesiones=False, uso=False, en_vivo=False, agente=False,
                continuar_ultima=True,
            ),
        )

    def test_la_orden_fija_el_modelo_y_pasa_el_resumen_por_la_configuracion_de_la_sesion(self):
        orden = OpenCode(MODELO, ejecutable="/opt/opencode").orden_de_sesion(PROYECTO, None, Path("/c/r ä.md"), "hoy")
        self.assertEqual(orden[0], "env")
        variable, *resto = orden[1:]
        self.assertEqual(resto, ["/opt/opencode", "-m", MODELO])
        nombre, contenido = variable.split("=", 1)
        self.assertEqual(nombre, "OPENCODE_CONFIG_CONTENT")
        self.assertEqual(json.loads(contenido), {"instructions": ["/c/r ä.md"]})

    def test_continuar_retoma_la_ultima_de_la_carpeta(self):
        orden = OpenCode(MODELO).orden_de_sesion(PROYECTO, None, Path("/r.md"), "hoy", continuar=True)
        self.assertEqual(orden[-1], "--continue")
        self.assertNotIn("--continue", OpenCode(MODELO).orden_de_sesion(PROYECTO, None, Path("/r.md"), "hoy"))


class Configuracion(CarpetaTemporal):
    def cargar(self, contenido):
        ruta = self.raiz / "config.json"
        ruta.write_text(json.dumps(contenido), encoding="utf-8")
        return config.cargar(ruta)

    def test_por_defecto_solo_esta_claude_code(self):
        c = config.cargar(self.raiz / "no-existe.json")
        self.assertEqual((c.herramientas, c.herramienta), ({}, "claude-code"))

    def test_se_define_opencode_con_su_modelo(self):
        c = self.cargar({"herramientas": {"opencode": {"modelo": MODELO}}, "herramienta": "opencode"})
        self.assertEqual(c.herramientas, {"opencode": {"modelo": MODELO}})
        self.assertEqual(c.herramienta, "opencode")

    def test_sin_modelo_se_rechaza_y_dice_por_que(self):
        with self.assertRaisesRegex(config.ConfiguracionInvalida, "gratuito"):
            self.cargar({"herramientas": {"opencode": {}}})

    def test_se_rechaza_lo_que_no_se_conoce(self):
        for malo, motivo in (
            ({"herramientas": {"codex": {"modelo": "x"}}}, "desconocida «codex»"),
            ({"herramientas": {"opencode": {"modelo": "x", "otra": 1}}}, "solo admite"),
            ({"herramientas": {"opencode": {"modelo": ""}}}, "opencode.modelo"),
            ({"herramientas": []}, "debe ser un objeto"),
            ({"herramienta": "opencode"}, "no está en «herramientas»"),
            ({"herramienta": 3}, "nombre de una herramienta"),
        ):
            with self.subTest(malo=malo), self.assertRaisesRegex(config.ConfiguracionInvalida, motivo):
                self.cargar(malo)


class ElPanelLasMontaDeLaConfiguracion(ConServidor):
    def test_las_otras_herramientas_salen_de_la_configuracion(self):
        configuracion = config.Configuracion(herramientas={"opencode": {"modelo": MODELO, "ejecutable": "/o/oc"}})
        panel = servidor.Panel(configuracion)
        self.addCleanup(panel.vigia.parar)
        self.assertEqual((panel.otras["opencode"].modelo, panel.otras["opencode"].ejecutable), (MODELO, "/o/oc"))
        self.assertEqual(servidor.Panel(config.Configuracion()).otras, {})


class ConOpenCode(ConServidor):
    def setUp(self):
        super().setUp()
        self.configuracion.herramientas = {"opencode": {"modelo": MODELO}}
        self.panel.otras = {"opencode": OpenCode(MODELO)}

    def test_el_detalle_dice_con_que_se_puede_abrir_y_la_de_claude_por_defecto(self):
        _, datos = self.pedir("GET", "/api/proyecto?nombre=Demo")
        self.assertEqual(
            datos["herramientas"],
            [{"nombre": "claude-code", "continuar_ultima": False}, {"nombre": "opencode", "continuar_ultima": True}],
        )
        self.assertEqual(datos["herramienta"], "claude-code")

    def test_la_ficha_del_proyecto_elige_su_herramienta(self):
        ficha = self.notas / "Ficha.md"
        ficha.write_text(ficha.read_text(encoding="utf-8").replace("estado: activo", "estado: activo\nherramienta: opencode"), encoding="utf-8")
        self.assertEqual(self.pedir("GET", "/api/proyecto?nombre=Demo")[1]["herramienta"], "opencode")
        ficha.write_text(ficha.read_text(encoding="utf-8").replace("herramienta: opencode", "herramienta: codex"), encoding="utf-8")
        self.assertEqual(self.pedir("GET", "/api/proyecto?nombre=Demo")[1]["herramienta"], "claude-code")

    def test_la_sesion_nueva_con_opencode_se_abre_dentro_sin_ganchos(self):
        estado, datos = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "herramienta": "opencode"})
        self.assertEqual(estado, 200)
        (pedida,) = self.abiertas.pedidas
        orden = pedida["orden"]
        self.assertEqual(orden[0], "env")
        self.assertEqual(orden[2:4], ["opencode", "-m"])
        instrucciones = json.loads(orden[1].split("=", 1)[1])["instructions"]
        self.assertIn("Una cosa de prueba.", Path(instrucciones[0]).read_text(encoding="utf-8"))
        self.assertEqual(pedida["directorio"], self.repo)
        self.assertEqual(pedida["titulo"], "Demo · 2026-11-12 · opencode")
        self.assertIsNone(pedida["sesion"])
        self.assertNotIn("--settings", orden)
        self.assertEqual(self.lanzamientos, [])
        self.assertEqual(self.panel.vigia._seguidas, {})

    def test_continuar_y_abrir_fuera(self):
        estado, _ = self.pedir(
            "POST", "/api/sesion", {"proyecto": "Demo", "herramienta": "opencode", "continuar": True, "fuera": True}
        )
        self.assertEqual(estado, 200)
        ((directorio, orden),) = self.lanzamientos
        self.assertEqual((directorio, orden[-1]), (self.repo, "--continue"))
        self.assertEqual(self.abiertas.pedidas, [])

    def test_sin_herramienta_se_usa_la_del_proyecto(self):
        self.configuracion.herramienta = "opencode"
        self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "fuera": True})
        self.assertEqual(self.lanzamientos[0][1][2], "opencode")

    def test_lo_que_opencode_no_hace_se_rechaza_con_su_motivo(self):
        for cuerpo, estado_esperado, motivo in (
            ({"herramienta": "codex"}, 404, "codex"),
            ({"herramienta": "opencode", "reanudar": ID}, 409, "continuar"),
            ({"herramienta": "claude-code", "continuar": True}, 409, "no sabe continuar"),
        ):
            with self.subTest(cuerpo=cuerpo):
                estado, datos = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "fuera": True, **cuerpo})
                self.assertEqual(estado, estado_esperado)
                self.assertIn(motivo, str(datos))
        self.assertEqual(self.lanzamientos, [])

    def test_sin_ficha_no_se_abre(self):
        estado, _ = self.pedir("POST", "/api/sesion", {"proyecto": "SinFicha", "herramienta": "opencode"})
        self.assertEqual(estado, 409)


if __name__ == "__main__":
    unittest.main()
