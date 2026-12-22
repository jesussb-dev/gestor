import json
import re
import socket
import sys
import tempfile
import time
import unittest
from pathlib import Path

from managents import config, servicios

CAMINO = "/usr/local/bin:/usr/bin"


def contenedor(servicio, estado="running", salud="", codigo=0):
    return json.dumps({"Service": servicio, "State": estado, "Health": salud, "ExitCode": codigo})


class Maquina:
    """Hace de docker y de systemd: apunta cada orden y responde lo que se le haya dicho."""

    def __init__(self):
        self.ordenes = []
        self.respuestas = []
        self.abiertos = set()

    def responder(self, principio, respuesta):
        self.respuestas.insert(0, (list(principio), respuesta))

    def ejecutar(self, orden, directorio=None, espera=None, soltar=False):
        self.ordenes.append({"orden": list(orden), "directorio": directorio, "soltar": soltar})
        for principio, respuesta in self.respuestas:
            if list(orden[: len(principio)]) == principio:
                if isinstance(respuesta, list):  # una respuesta por vez; la última se repite
                    respuesta = respuesta.pop(0) if len(respuesta) > 1 else respuesta[0]
                if isinstance(respuesta, Exception):
                    raise respuesta
                return respuesta
        return servicios.Resultado(0, "", "")

    def puerto_abierto(self, puerto):
        return puerto in self.abiertos

    def lanzadas(self, principio):
        return [paso for paso in self.ordenes if paso["orden"][: len(principio)] == list(principio)]


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name) / "Demo"
        (self.repo / "backend").mkdir(parents=True)
        self.proyecto = config.Proyecto("Demo", self.repo, None, {}, True)
        definidos = servicios.definir(
            {
                "Demo": [
                    {"id": "infra", "tipo": "compose", "nombre": "Infraestructura"},
                    {
                        "id": "backend",
                        "tipo": "proceso",
                        "nombre": "Backend",
                        "directorio": "backend",
                        "orden": ["./mvnw", "spring-boot:run"],
                        "entorno": {"PERFIL": "local"},
                        "puerto": 8080,
                    },
                    {"id": "cola", "tipo": "proceso", "orden": ["python3", "cola.py"]},
                ]
            }
        )
        self.infra, self.backend, self.cola = definidos["Demo"]
        self.maquina = Maquina()
        self.operador = servicios.Operador(
            ejecutar=self.maquina.ejecutar, puerto_abierto=self.maquina.puerto_abierto, camino=CAMINO
        )

    def activo(self, palabra, unidad="managents-Demo-backend.service"):
        codigo = 0 if palabra == "active" else 3
        self.maquina.responder(
            ["systemctl", "--user", "is-active", unidad], servicios.Resultado(codigo, palabra + "\n", "")
        )


class Definir(unittest.TestCase):
    def test_un_compose_solo_necesita_identificador_y_tipo(self):
        (servicio,) = servicios.definir({"Demo": [{"id": "infra", "tipo": "compose"}]})["Demo"]
        self.assertEqual(
            (servicio.id, servicio.tipo, servicio.nombre, servicio.directorio, servicio.puerto),
            ("infra", "compose", "infra", "", None),
        )

    def test_un_proceso_lleva_orden_directorio_entorno_y_puerto(self):
        (servicio,) = servicios.definir(
            {
                "Demo": [
                    {
                        "id": "backend",
                        "tipo": "proceso",
                        "nombre": "Backend",
                        "directorio": "backend",
                        "orden": ["./mvnw", "spring-boot:run"],
                        "entorno": {"PERFIL": "local"},
                        "puerto": 8080,
                    }
                ]
            }
        )["Demo"]
        self.assertEqual(servicio.nombre, "Backend")
        self.assertEqual(servicio.directorio, "backend")
        self.assertEqual(list(servicio.orden), ["./mvnw", "spring-boot:run"])
        self.assertEqual(dict(servicio.entorno), {"PERFIL": "local"})
        self.assertEqual(servicio.puerto, 8080)

    def test_rechaza_lo_que_no_se_puede_arrancar_y_dice_donde_esta(self):
        proceso = {"id": "api", "tipo": "proceso", "orden": ["x"]}
        casos = [
            ("no es un objeto", ["Demo"], "servicios"),
            ("servicios que no son lista", {"Demo": {"id": "a"}}, "Demo"),
            ("sin identificador", {"Demo": [{"tipo": "compose"}]}, "id"),
            ("identificador con espacios", {"Demo": [{"id": "mi api", "tipo": "compose"}]}, "id"),
            ("tipo desconocido", {"Demo": [{"id": "a", "tipo": "kubernetes"}]}, "tipo"),
            ("proceso sin orden", {"Demo": [{"id": "a", "tipo": "proceso"}]}, "orden"),
            ("orden vacía", {"Demo": [{**proceso, "orden": []}]}, "orden"),
            ("orden en una sola cadena", {"Demo": [{**proceso, "orden": "npm start"}]}, "orden"),
            ("compose con orden", {"Demo": [{"id": "a", "tipo": "compose", "orden": ["x"]}]}, "orden"),
            ("clave desconocida", {"Demo": [{**proceso, "comando": "x"}]}, "comando"),
            ("puerto imposible", {"Demo": [{**proceso, "puerto": 70000}]}, "puerto"),
            ("puerto que no es número", {"Demo": [{**proceso, "puerto": True}]}, "puerto"),
            ("entorno que no es de textos", {"Demo": [{**proceso, "entorno": {"A": 1}}]}, "entorno"),
            ("variable de entorno mal escrita", {"Demo": [{**proceso, "entorno": {"A B": "1"}}]}, "entorno"),
            ("directorio que no es texto", {"Demo": [{**proceso, "directorio": 3}]}, "directorio"),
            ("identificador repetido", {"Demo": [proceso, {"id": "api", "tipo": "compose"}]}, "api"),
        ]
        for caso, crudo, pista in casos:
            with self.subTest(caso):
                with self.assertRaises(servicios.DefinicionInvalida) as error:
                    servicios.definir(crudo)
                self.assertIn(pista, str(error.exception))


class Unidad(unittest.TestCase):
    def test_lleva_el_proyecto_y_el_servicio(self):
        self.assertEqual(servicios.unidad("MiProyecto", "backend"), "managents-MiProyecto-backend.service")

    def test_un_nombre_con_espacios_o_acentos_da_una_unidad_que_systemd_acepta(self):
        unidad = servicios.unidad("Mi diseño nº 2", "api")
        self.assertRegex(unidad, r"^managents-[A-Za-z0-9-]+-api\.service$")

    def test_dos_proyectos_parecidos_no_comparten_unidad(self):
        self.assertNotEqual(servicios.unidad("Mi proyecto", "api"), servicios.unidad("Mi-proyecto", "api"))
        self.assertNotEqual(servicios.unidad("Mi-proyecto", "api"), servicios.unidad("Mi", "proyecto-api"))


class Ordenes(Base):
    def test_compose_se_arranca_en_segundo_plano(self):
        self.assertEqual(
            servicios.orden_de_arranque(self.proyecto, self.infra, CAMINO), ["docker", "compose", "up", "-d"]
        )

    def test_un_proceso_se_arranca_como_unidad_de_usuario_con_su_directorio_y_su_entorno(self):
        orden = servicios.orden_de_arranque(self.proyecto, self.backend, CAMINO)
        corte = orden.index("--")
        opciones, lanzada = orden[:corte], orden[corte + 1 :]
        self.assertEqual(opciones[:2], ["systemd-run", "--user"])
        self.assertIn("--unit=managents-Demo-backend.service", opciones)
        self.assertIn(f"--working-directory={self.repo / 'backend'}", opciones)
        self.assertIn(f"--setenv=PATH={CAMINO}", opciones)
        self.assertIn("--setenv=PERFIL=local", opciones)
        self.assertEqual(lanzada, [str(self.repo / "backend" / "mvnw"), "spring-boot:run"])

    def test_un_ejecutable_sin_ruta_se_deja_para_que_se_busque_en_el_camino(self):
        orden = servicios.orden_de_arranque(self.proyecto, self.cola, CAMINO)
        self.assertEqual(orden[orden.index("--") + 1 :], ["python3", "cola.py"])
        self.assertIn(f"--working-directory={self.repo}", orden)

    def test_el_entorno_del_servicio_manda_sobre_el_camino_heredado(self):
        (servicio,) = servicios.definir(
            {"Demo": [{"id": "a", "tipo": "proceso", "orden": ["x"], "entorno": {"PATH": "/opt/bin"}}]}
        )["Demo"]
        orden = servicios.orden_de_arranque(self.proyecto, servicio, CAMINO)
        self.assertEqual([parte for parte in orden if parte.startswith("--setenv=PATH=")], ["--setenv=PATH=/opt/bin"])


    def test_sin_camino_heredado_no_se_pasa_un_camino_vacio(self):
        orden = servicios.orden_de_arranque(self.proyecto, self.backend, "")
        self.assertEqual([parte for parte in orden if parte.startswith("--setenv=PATH")], [])
        self.assertIn("--setenv=PERFIL=local", orden)

    def test_una_variable_vacia_de_la_configuracion_se_respeta(self):
        (servicio,) = servicios.definir(
            {"Demo": [{"id": "a", "tipo": "proceso", "orden": ["x"], "entorno": {"NO_COLOR": ""}}]}
        )["Demo"]
        self.assertIn("--setenv=NO_COLOR=", servicios.orden_de_arranque(self.proyecto, servicio, CAMINO))


class EstadoDeCompose(unittest.TestCase):
    def estado(self, *lineas):
        return servicios.estado_de_compose("\n".join(lineas))

    def test_con_todos_los_contenedores_arriba_esta_en_marcha(self):
        estado = self.estado(contenedor("bd", salud="healthy"), contenedor("correo"))
        self.assertEqual(estado["estado"], "en_marcha")
        self.assertEqual(
            estado["contenedores"],
            [
                {"servicio": "bd", "estado": "running", "salud": "healthy"},
                {"servicio": "correo", "estado": "running", "salud": ""},
            ],
        )

    def test_los_que_terminaron_bien_su_trabajo_no_cuentan_como_caidos(self):
        estado = self.estado(contenedor("bd"), contenedor("crear-buckets", "exited", codigo=0))
        self.assertEqual(estado["estado"], "en_marcha")
        self.assertIn("1 de 2", estado["detalle"])

    def test_sin_contenedores_o_con_todos_detenidos_esta_parado(self):
        self.assertEqual(self.estado()["estado"], "parado")
        detenidos = self.estado(contenedor("bd", "exited", codigo=0), contenedor("antivirus", "exited", codigo=143))
        self.assertEqual(detenidos["estado"], "parado")

    def test_mientras_alguno_no_esta_sano_esta_arrancando(self):
        estado = self.estado(contenedor("bd", salud="healthy"), contenedor("antivirus", salud="starting"))
        self.assertEqual(estado["estado"], "arrancando")

    def test_uno_caido_con_los_demas_arriba_es_incompleto(self):
        for caido in (
            contenedor("antivirus", "exited", codigo=137),
            contenedor("antivirus", "restarting"),
            contenedor("antivirus", salud="unhealthy"),
        ):
            with self.subTest(caido):
                self.assertEqual(self.estado(contenedor("bd"), caido)["estado"], "incompleto")

    def test_acepta_la_salida_de_las_versiones_que_dan_una_sola_lista(self):
        salida = "[" + contenedor("bd") + "," + contenedor("correo") + "]"
        self.assertEqual(servicios.estado_de_compose(salida)["estado"], "en_marcha")
        self.assertEqual(len(servicios.estado_de_compose(salida)["contenedores"]), 2)


class Estado(Base):
    def test_el_de_compose_se_pregunta_en_la_carpeta_del_servicio_e_incluye_los_parados(self):
        self.maquina.responder(["docker", "compose", "ps"], servicios.Resultado(0, contenedor("bd"), ""))
        estado = self.operador.estado(self.proyecto, self.infra)
        self.assertEqual(
            (estado["id"], estado["nombre"], estado["tipo"], estado["estado"]),
            ("infra", "Infraestructura", "compose", "en_marcha"),
        )
        (paso,) = self.maquina.ordenes
        self.assertEqual(paso["orden"], ["docker", "compose", "ps", "--all", "--format", "json"])
        self.assertEqual(Path(paso["directorio"]), self.repo)
        self.assertFalse(paso["soltar"])

    def test_el_de_un_proceso_sale_de_su_unidad_y_de_su_puerto(self):
        casos = [
            ("active", True, "en_marcha"),
            ("active", False, "arrancando"),
            ("activating", False, "arrancando"),
            ("deactivating", True, "parando"),
            ("failed", False, "fallido"),
            ("inactive", False, "parado"),
            ("inactive", True, "externo"),
        ]
        for palabra, abierto, esperado in casos:
            with self.subTest(palabra=palabra, abierto=abierto):
                self.activo(palabra)
                self.maquina.abiertos = {8080} if abierto else set()
                estado = self.operador.estado(self.proyecto, self.backend)
                self.assertEqual(estado["estado"], esperado)
                self.assertEqual(estado["puerto"], 8080)

    def test_un_proceso_sin_puerto_esta_en_marcha_en_cuanto_su_unidad_esta_activa(self):
        self.activo("active", "managents-Demo-cola.service")
        self.assertEqual(self.operador.estado(self.proyecto, self.cola)["estado"], "en_marcha")

    def test_si_falta_docker_no_se_sabe_y_se_dice_por_que(self):
        self.maquina.responder(["docker"], FileNotFoundError(2, "No such file or directory", "docker"))
        estado = self.operador.estado(self.proyecto, self.infra)
        self.assertEqual(estado["estado"], "desconocido")
        self.assertIn("docker", estado["detalle"])

    def test_si_docker_contesta_con_error_se_ensena_su_motivo(self):
        self.maquina.responder(
            ["docker"], servicios.Resultado(1, "", "aviso\npermission denied while trying to connect\n")
        )
        estado = self.operador.estado(self.proyecto, self.infra)
        self.assertEqual(estado["estado"], "desconocido")
        self.assertIn("permission denied", estado["detalle"])

    def test_si_no_contesta_a_tiempo_no_se_sabe(self):
        self.maquina.responder(["docker"], servicios.Resultado(None, "", ""))
        self.assertEqual(self.operador.estado(self.proyecto, self.infra)["estado"], "desconocido")

    def test_si_la_carpeta_del_servicio_no_existe_se_dice(self):
        (self.repo / "backend").rmdir()
        estado = self.operador.estado(self.proyecto, self.backend)
        self.assertEqual(estado["estado"], "desconocido")
        self.assertIn(str(self.repo / "backend"), estado["detalle"])
        self.assertEqual(self.maquina.ordenes, [])


class Arrancar(Base):
    def test_un_proceso_parado_limpia_el_fallo_anterior_y_lanza_su_unidad(self):
        self.activo("failed")
        resultado = self.operador.arrancar(self.proyecto, self.backend)
        self.assertEqual(resultado, {"pendiente": False})
        ordenes = [paso["orden"] for paso in self.maquina.ordenes]
        limpiar = ordenes.index(["systemctl", "--user", "reset-failed", "managents-Demo-backend.service"])
        (lanzar,) = self.maquina.lanzadas(["systemd-run"])
        self.assertLess(limpiar, ordenes.index(lanzar["orden"]))
        self.assertEqual(lanzar["orden"], servicios.orden_de_arranque(self.proyecto, self.backend, CAMINO))

    def test_no_se_lanza_otra_vez_un_proceso_que_ya_esta_en_marcha(self):
        self.activo("active")
        self.operador.arrancar(self.proyecto, self.backend)
        self.assertEqual(self.maquina.lanzadas(["systemd-run"]), [])

    def test_no_se_lanza_si_el_puerto_lo_ocupa_otro_proceso(self):
        self.activo("inactive")
        self.maquina.abiertos = {8080}
        with self.assertRaises(servicios.Fallo) as error:
            self.operador.arrancar(self.proyecto, self.backend)
        self.assertIn("8080", str(error.exception))
        self.assertEqual(self.maquina.lanzadas(["systemd-run"]), [])

    def test_si_la_orden_falla_se_cuenta_el_motivo(self):
        self.activo("inactive")
        self.maquina.responder(
            ["systemd-run"], servicios.Resultado(1, "", "Failed to find executable mvnw: No such file\n")
        )
        with self.assertRaises(servicios.Fallo) as error:
            self.operador.arrancar(self.proyecto, self.backend)
        self.assertIn("Failed to find executable", str(error.exception))

    def test_si_falta_la_herramienta_se_dice_cual(self):
        self.maquina.responder(["docker"], FileNotFoundError(2, "No such file or directory", "docker"))
        with self.assertRaises(servicios.Fallo) as error:
            self.operador.arrancar(self.proyecto, self.infra)
        self.assertIn("docker", str(error.exception))

    def test_si_la_carpeta_no_existe_no_se_lanza_nada(self):
        (self.repo / "backend").rmdir()
        with self.assertRaises(servicios.Fallo):
            self.operador.arrancar(self.proyecto, self.backend)
        self.assertEqual(self.maquina.ordenes, [])

    def test_compose_se_levanta_en_su_carpeta_y_sigue_solo_si_tarda(self):
        self.maquina.responder(["docker", "compose", "up"], servicios.Resultado(None, "", ""))
        resultado = self.operador.arrancar(self.proyecto, self.infra)
        self.assertEqual(resultado, {"pendiente": True})
        (paso,) = self.maquina.ordenes
        self.assertEqual(paso["orden"], ["docker", "compose", "up", "-d"])
        self.assertEqual(Path(paso["directorio"]), self.repo)
        self.assertTrue(paso["soltar"])


class Parar(Base):
    def test_un_proceso_se_para_sin_esperar_y_se_limpia_su_fallo(self):
        self.operador.parar(self.proyecto, self.backend)
        self.assertEqual(
            [paso["orden"] for paso in self.maquina.ordenes],
            [
                ["systemctl", "--user", "stop", "--no-block", "managents-Demo-backend.service"],
                ["systemctl", "--user", "reset-failed", "managents-Demo-backend.service"],
            ],
        )

    def test_que_no_hubiera_fallo_que_limpiar_no_es_un_error(self):
        self.maquina.responder(["systemctl", "--user", "reset-failed"], servicios.Resultado(1, "", "not loaded"))
        self.assertEqual(self.operador.parar(self.proyecto, self.backend), {"pendiente": False})

    def test_compose_detiene_los_contenedores_sin_borrarlos(self):
        self.operador.parar(self.proyecto, self.infra)
        (paso,) = self.maquina.ordenes
        self.assertEqual(paso["orden"], ["docker", "compose", "stop"])
        self.assertEqual(Path(paso["directorio"]), self.repo)

    def test_si_parar_falla_se_cuenta_el_motivo(self):
        self.maquina.responder(["docker", "compose", "stop"], servicios.Resultado(1, "", "no configuration file\n"))
        with self.assertRaises(servicios.Fallo) as error:
            self.operador.parar(self.proyecto, self.infra)
        self.assertIn("no configuration file", str(error.exception))


class Registro(Base):
    def test_el_de_un_proceso_sale_del_diario_de_su_unidad_sin_codigos_de_color(self):
        self.maquina.responder(
            ["journalctl"], servicios.Resultado(0, "\x1b[32mINFO\x1b[0m arrancado\r\nlisto\x07\n", "")
        )
        texto = self.operador.registro(self.proyecto, self.backend)
        self.assertEqual(texto, "INFO arrancado\nlisto\n")
        (paso,) = self.maquina.ordenes
        self.assertEqual(paso["orden"][:3], ["journalctl", "--user", "--unit=managents-Demo-backend.service"])
        self.assertIn("--no-pager", paso["orden"])

    def test_el_de_compose_son_las_ultimas_lineas_de_sus_contenedores(self):
        self.maquina.responder(["docker", "compose", "logs"], servicios.Resultado(0, "bd  | listo\n", ""))
        self.assertEqual(self.operador.registro(self.proyecto, self.infra), "bd  | listo\n")
        (paso,) = self.maquina.ordenes
        self.assertEqual(paso["orden"][:3], ["docker", "compose", "logs"])
        self.assertIn("--no-color", paso["orden"])
        self.assertTrue(any(re.fullmatch(r"--tail=\d+", parte) for parte in paso["orden"]))

    def test_de_un_registro_largo_se_queda_el_final_en_lineas_enteras(self):
        lineas = "".join(f"línea {numero:05d}\n" for numero in range(20_000))
        self.maquina.responder(["journalctl"], servicios.Resultado(0, lineas, ""))
        texto = self.operador.registro(self.proyecto, self.backend)
        self.assertLessEqual(len(texto), servicios.TOPE_DE_REGISTRO)
        self.assertTrue(texto.startswith("línea "))
        self.assertTrue(texto.endswith("línea 19999\n"))

    def test_si_no_se_puede_leer_se_cuenta_el_motivo(self):
        self.maquina.responder(["journalctl"], servicios.Resultado(1, "", "No journal files were found.\n"))
        with self.assertRaises(servicios.Fallo) as error:
            self.operador.registro(self.proyecto, self.backend)
        self.assertIn("No journal files", str(error.exception))


class Ejecutar(unittest.TestCase):
    def python(self, codigo):
        return [sys.executable, "-c", codigo]

    def test_devuelve_el_codigo_la_salida_y_el_error(self):
        resultado = servicios.ejecutar(
            self.python("import sys; print('salida'); print('error', file=sys.stderr); sys.exit(3)")
        )
        self.assertEqual((resultado.codigo, resultado.salida, resultado.error), (3, "salida\n", "error\n"))

    def test_se_ejecuta_en_el_directorio_que_se_le_da(self):
        with tempfile.TemporaryDirectory() as carpeta:
            resultado = servicios.ejecutar(self.python("import os; print(os.getcwd())"), directorio=carpeta)
            self.assertEqual(Path(resultado.salida.strip()).resolve(), Path(carpeta).resolve())

    def test_una_consulta_que_tarda_demasiado_se_corta(self):
        antes = time.monotonic()
        resultado = servicios.ejecutar(self.python("import time; time.sleep(30)"), espera=0.2)
        self.assertIsNone(resultado.codigo)
        self.assertLess(time.monotonic() - antes, 5)

    def test_una_accion_que_tarda_sigue_en_marcha_aunque_no_se_la_espere(self):
        with tempfile.TemporaryDirectory() as carpeta:
            marca = Path(carpeta) / "hecho"
            codigo = f"import time, pathlib; time.sleep(0.6); pathlib.Path({str(marca)!r}).write_text('si')"
            resultado = servicios.ejecutar(self.python(codigo), espera=0.1, soltar=True)
            self.assertIsNone(resultado.codigo)
            limite = time.monotonic() + 10
            while not marca.exists() and time.monotonic() < limite:
                time.sleep(0.05)
            self.assertTrue(marca.exists())

    def test_una_orden_que_no_existe_es_un_error_del_sistema(self):
        with self.assertRaises(OSError):
            servicios.ejecutar(["/no/existe/managents-prueba"])


class PuertoAbierto(unittest.TestCase):
    def escuchar(self, familia, direccion):
        try:
            oyente = socket.socket(familia, socket.SOCK_STREAM)
            oyente.bind((direccion, 0))
        except OSError:
            self.skipTest(f"No se puede escuchar en {direccion}")
        oyente.listen(1)
        self.addCleanup(oyente.close)
        return oyente.getsockname()[1]

    def test_ve_un_servicio_que_escucha_en_ipv4(self):
        self.assertTrue(servicios.puerto_abierto(self.escuchar(socket.AF_INET, "127.0.0.1")))

    def test_ve_un_servicio_que_solo_escucha_en_ipv6(self):
        self.assertTrue(servicios.puerto_abierto(self.escuchar(socket.AF_INET6, "::1")))

    def test_un_puerto_en_el_que_no_escucha_nadie_esta_cerrado(self):
        puerto = self.escuchar(socket.AF_INET, "127.0.0.1")
        self.doCleanups()
        self.assertFalse(servicios.puerto_abierto(puerto))


if __name__ == "__main__":
    unittest.main()
