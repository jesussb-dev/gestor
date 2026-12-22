import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from managents import agentes, boveda, config, demo, servidor, sesiones, vivo
from managents.herramientas.claude_code import ClaudeCode

AHORA = datetime(2026, 12, 22, 12, 0).astimezone()


class ConDemo(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name)
        self.configuracion, self.claude = demo.preparar(self.raiz, AHORA)

    def panel(self):
        return servidor.Panel(self.configuracion, claude=self.claude, operador=mock.Mock())


class Ejemplo(ConDemo):
    def test_el_config_de_ejemplo_es_valido_y_usa_las_rutas_de_siempre(self):
        ejemplo = config.cargar(demo.EJEMPLO / "es" / "config.json")
        self.assertEqual(ejemplo.boveda, Path.home() / "Boveda")
        self.assertIn("Faro", ejemplo.servicios)

    def test_ninguna_ruta_sale_de_la_carpeta_de_la_demostracion(self):
        for clave in config._RUTAS:
            self.assertTrue(getattr(self.configuracion, clave).is_relative_to(self.raiz), clave)

    def test_no_queda_ningun_hueco_sin_rellenar(self):
        notas = list(self.configuracion.boveda.rglob("*.md"))
        self.assertGreater(len(notas), 10)
        for nota in notas:
            self.assertNotRegex(nota.read_text(encoding="utf-8"), r"\{\{", str(nota))

    def test_en_ingles_las_notas_y_las_sesiones_estan_en_ingles(self):
        with tempfile.TemporaryDirectory() as raiz, mock.patch("managents.idioma._actual", "en"):
            configuracion, claude = demo.preparar(Path(raiz), AHORA)
            faro = servidor.Panel(configuracion, claude=claude, operador=mock.Mock()).proyecto("Faro")
            self.assertEqual(faro["seguir_por"]["texto"], "store each harbour's threshold in `faro/avisos.py`")
            self.assertIn("Email alerts", [sesion["titulo"] for sesion in faro["sesiones"]])
            self.assertEqual([servicio.nombre for servicio in configuracion.servicios["Faro"]], ["Faro website"])

    def test_las_fechas_son_recientes(self):
        bitacora = boveda.leer(self.configuracion.boveda / "Proyectos" / "Faro" / "Bitacora.md")
        self.assertEqual(re.findall(r"^## (\S+)", bitacora, re.M)[0], "2026-12-21")

    def test_el_resumen_de_arranque_cabe_sin_recortar_la_ficha(self):
        for proyecto in config.descubrir(self.configuracion):
            if proyecto.notas:
                resumen = self.panel().proyecto(proyecto.nombre)["arranque"]
                self.assertIsNotNone(resumen)
                reglas = boveda.leer(self.configuracion.boveda / "Agente" / "Reglas.md")
                texto = boveda.construir_resumen(proyecto.nombre, proyecto.notas, reglas, self.configuracion.tope_resumen)
                self.assertNotIn("Ficha recortada", texto)


class LoQueEnsena(ConDemo):
    def test_proyectos_con_ficha_y_uno_sin_ella(self):
        lista = self.panel().proyectos()["proyectos"]
        self.assertEqual([(p["nombre"], p["tiene_ficha"], p["existe"]) for p in lista],
                         [("Faro", True, True), ("Imprenta", True, True), ("Marea", True, True), ("Prototipo", False, True)])

    def test_las_sesiones_se_leen_y_una_pasa_del_aviso_de_contexto(self):
        las_sesiones = self.panel().proyecto("Faro")["sesiones"]
        self.assertGreaterEqual(len(las_sesiones), 3)
        self.assertTrue(all(s["titulo"] and s["contexto"] and s["coste"] for s in las_sesiones))
        self.assertTrue(any(s["contexto"] > self.configuracion.aviso_contexto for s in las_sesiones))

    def test_el_libro_tiene_coste_de_meses_anteriores(self):
        panel = self.panel()
        panel.volcar_todo()
        self.assertGreaterEqual(len(panel.costes()["proyectos"]["Faro"]["por_mes"]), 2)


class ClaudeDeMentira(ConDemo):
    def test_no_hay_agentes_y_lanzar_uno_se_explica(self):
        proyecto = next(p for p in config.descubrir(self.configuracion) if p.nombre == "Faro")
        herramienta = ClaudeCode(claude=self.claude)
        self.assertEqual(herramienta.listar_agentes(proyecto), [])
        tarea = next(t for t in boveda.leer_tareas(boveda.leer(proyecto.notas / "Tareas.md")) if t.auto)
        with self.assertRaisesRegex(agentes.Fallo, "demostración"):
            herramienta.lanzar_agente(proyecto, self.configuracion, tarea)

    def test_la_sesion_ensena_el_resumen_y_se_cierra_con_exit(self):
        resumen = self.raiz / "resumen.md"
        resumen.write_text("Resumen de arranque de Faro\n", encoding="utf-8")
        hecho = subprocess.run([self.claude, "--append-system-prompt-file", str(resumen)],
                               input="hola\n/exit\nno llega\n", capture_output=True, text=True, timeout=20,
                               env={**os.environ, "MANAGENTS_DEMO_RITMO": "0"}, cwd=self.raiz)
        self.assertEqual(hecho.returncode, 0, hecho.stderr)
        self.assertIn("Resumen de arranque de Faro", hecho.stdout)
        self.assertEqual(hecho.stdout.count("no hay ningún modelo"), 1)

    def test_un_turno_simulado_alimenta_en_vivo_y_no_toca_los_ficheros(self):
        proyecto = next(p for p in config.descubrir(self.configuracion) if p.nombre == "Faro")
        antes = {r: r.read_bytes() for r in proyecto.ruta.rglob("*") if r.is_file()}
        ajustes, avisos = vivo.preparar(self.configuracion.cache)
        nueva = "11111111-1111-4111-8111-111111111111"
        subprocess.run([self.claude, "--settings", str(ajustes), "--session-id", nueva], input="hola\n/exit\n",
                       capture_output=True, text=True, timeout=30, check=True, cwd=proyecto.ruta,
                       env={**os.environ, "MANAGENTS_DEMO_RITMO": "0"})
        seguimiento = vivo.Seguimiento(proyecto.ruta)
        for linea in avisos.read_text(encoding="utf-8").splitlines():
            seguimiento.apuntar(json.loads(linea))
        archivos = {a["ruta"]: a["estado"] for a in seguimiento.archivos(0)}
        self.assertEqual(archivos["faro/avisos.py"], "editado")
        self.assertEqual(archivos["faro/umbrales.py"], "creado")
        self.assertEqual([s["nombre"] for s in seguimiento.skills()], ["escribir-y-verificar-codigo"])
        self.assertFalse(seguimiento.trabajando)
        self.assertEqual({r: r.read_bytes() for r in proyecto.ruta.rglob("*") if r.is_file()}, antes)
        guardada = sesiones.leer_sesion(sesiones.carpeta_de_sesiones(proyecto.ruta, self.configuracion.sesiones) / f"{nueva}.jsonl")
        self.assertEqual((guardada.titulo, guardada.contexto), ("Un umbral para cada puerto", 37_500))


class Arranque(unittest.TestCase):
    def arrancar(self):
        vistas = {}

        def panel(configuracion, claude, detectadas):
            vistas.update(configuracion=configuracion, claude=claude, detectadas=detectadas, existia=configuracion.boveda.is_dir())
            vistas["panel"] = mock.Mock()
            return vistas["panel"]

        with (
            mock.patch("managents.idioma._actual", "es"),  # `main` pone el del sistema: que no se quede para otras pruebas
            mock.patch.dict(servidor.os.environ, {"LC_ALL": "es_ES.UTF-8"}),
            mock.patch.object(servidor.config, "cargar", wraps=config.cargar) as cargar,
            mock.patch.object(servidor.detectar, "detectar") as detectar,
            mock.patch.object(servidor.signal, "signal"),
            mock.patch.object(servidor, "Panel", side_effect=panel),
            mock.patch.object(servidor.ThreadingHTTPServer, "serve_forever", side_effect=KeyboardInterrupt),
            mock.patch("builtins.print"),
        ):
            servidor.main(["--no-abrir", "--demo"])
        return vistas, cargar, detectar

    def test_no_lee_la_configuracion_de_nadie_ni_detecta_herramientas(self):
        vistas, cargar, detectar = self.arrancar()
        self.assertEqual([llamada.args for llamada in cargar.call_args_list], [(demo.EJEMPLO / "es" / "config.json",)])
        detectar.assert_not_called()
        self.assertEqual(vistas["detectadas"], [])

    def test_al_salir_para_sus_servicios_y_borra_su_carpeta(self):
        vistas, _, _ = self.arrancar()
        self.assertTrue(vistas["existia"])
        self.assertFalse(vistas["configuracion"].boveda.exists())
        vistas["panel"].parar_servicios.assert_called_once_with()


class Senales(unittest.TestCase):
    def test_un_kill_o_cerrar_la_terminal_tambien_borran_la_carpeta(self):
        for senal in (signal.SIGTERM, signal.SIGHUP):
            with self.subTest(senal=senal), tempfile.TemporaryDirectory() as tmp:
                proceso = subprocess.Popen(
                    [sys.executable, str(Path(__file__).parents[1] / "bin" / "managents"), "--demo", "--no-abrir"],
                    env={**os.environ, "TMPDIR": tmp, "LC_ALL": "es_ES.UTF-8"}, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                )
                try:
                    while "http://" not in proceso.stdout.readline():
                        self.assertIsNone(proceso.poll())
                    self.assertEqual(len(list(Path(tmp).glob("managents-demo-*"))), 1)
                    proceso.send_signal(senal)
                    proceso.communicate(timeout=20)
                finally:
                    proceso.kill()
                self.assertEqual(list(Path(tmp).glob("managents-demo-*")), [])


class PararServicios(ConDemo):
    def test_para_los_de_todos_los_proyectos_aunque_uno_falle(self):
        panel = self.panel()
        panel.operador.parar.side_effect = servidor.servicios.Fallo("sin systemd")
        panel.parar_servicios()
        self.assertEqual([llamada.args[1].id for llamada in panel.operador.parar.call_args_list], ["web"])


if __name__ == "__main__":
    unittest.main()
