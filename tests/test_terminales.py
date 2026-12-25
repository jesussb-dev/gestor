import base64
import os
import queue
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from managents import terminales

PY = sys.executable
ID = "11111111-1111-4111-8111-111111111111"
CLAVES = {"id", "proyecto", "sesion", "titulo", "herramienta", "viva", "codigo", "filas", "columnas"}


class Base(unittest.TestCase):
    def setUp(self):
        self.t = terminales.Terminales()
        self.addCleanup(self.t.cerrar_todas)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.carpeta = Path(tmp.name)

    def muere(self, pid, plazo=5):
        """Espera a que desaparezca /proc/<pid>; falla si sigue ahí al acabar el plazo."""
        fin = time.monotonic() + plazo
        while time.monotonic() < fin:
            if not Path(f"/proc/{pid}").exists():
                return
            time.sleep(0.02)
        self.fail(f"El proceso {pid} sigue vivo pasados {plazo} s")

    def abrir(self, orden, **mas):
        return self.t.abrir("Demo", "prueba", self.carpeta, orden, **mas)

    def hasta(self, cola, condicion, plazo=5):
        """Lee sucesos hasta que condicion(sucesos, salida) sea cierta. Devuelve (sucesos, salida)."""
        sucesos, salida, fin = [], b"", time.monotonic() + plazo
        while time.monotonic() < fin:
            try:
                suceso = cola.get(timeout=0.1)
            except queue.Empty:
                continue
            sucesos.append(suceso)
            if suceso["t"] == "salida":
                salida += base64.b64decode(suceso["d"])
            if condicion(sucesos, salida):
                return sucesos, salida
        self.fail(f"No llegó a tiempo: {salida!r} {[s['t'] for s in sucesos]}")

    def hasta_el_fin(self, cola, plazo=5):
        return self.hasta(cola, lambda sucesos, salida: sucesos[-1]["t"] == "fin", plazo)

    def pid_de(self, cola):
        """El pid que la orden escribe al empezar (`echo $$`)."""
        _, salida = self.hasta(cola, lambda sucesos, salida: re.search(rb"\d+\r?\n", salida))
        return int(re.search(rb"\d+", salida).group())

    def pendientes(self, cola):
        """Lo que ya hay en la cola, sin esperar a nada más."""
        sucesos = []
        while True:
            try:
                sucesos.append(cola.get_nowait())
            except queue.Empty:
                return sucesos


class AbrirYRepartir(Base):
    def test_abrir_devuelve_la_descripcion(self):
        descripcion = self.abrir(["cat"], sesion=ID, herramienta="opencode")
        self.assertEqual(set(descripcion), CLAVES)
        self.assertEqual(descripcion["herramienta"], "opencode")
        self.assertIsInstance(descripcion["id"], str)
        self.assertEqual(descripcion["proyecto"], "Demo")
        self.assertEqual(descripcion["titulo"], "prueba")
        self.assertEqual(descripcion["sesion"], ID)
        self.assertIs(descripcion["viva"], True)
        self.assertIsNone(descripcion["codigo"])
        self.assertEqual(self.t.lista(), [descripcion])

    def test_la_descripcion_dice_el_tamano_con_el_que_nace(self):
        descripcion = self.abrir(["cat"], filas=41, columnas=133)
        self.assertEqual((descripcion["filas"], descripcion["columnas"]), (41, 133))
        porDefecto = self.abrir(["cat"])
        self.assertEqual((porDefecto["filas"], porDefecto["columnas"]), (30, 120))

    def test_sin_tamano_pedido_nace_con_el_ultimo_que_se_recordo(self):
        self.t.recordar_tamano(41, 133)
        descripcion = self.abrir(["cat"])
        self.assertEqual((descripcion["filas"], descripcion["columnas"]), (41, 133))
        # Lo pedido a mano manda sobre lo recordado.
        otra = self.abrir(["cat"], filas=20, columnas=80)
        self.assertEqual((otra["filas"], otra["columnas"]), (20, 80))

    def test_cambiar_el_tamano_de_una_terminal_se_recuerda_para_la_siguiente(self):
        primera = self.abrir(["cat"])
        self.t.redimensionar(primera["id"], 44, 150)
        siguiente = self.abrir(["cat"])
        self.assertEqual((siguiente["filas"], siguiente["columnas"]), (44, 150))

    def test_un_tamano_recordado_absurdo_se_ignora(self):
        self.t.recordar_tamano(1, 5000)
        self.assertEqual(self.abrir(["cat"])["filas"], 30)

    def test_cada_terminal_tiene_su_identificador(self):
        self.assertNotEqual(self.abrir(["cat"])["id"], self.abrir(["cat"])["id"])

    def test_abrir_avisa_del_alta_a_quien_ya_escucha(self):
        cola = self.t.suscribir()
        descripcion = self.abrir(["cat"])
        self.assertEqual(
            self.pendientes(cola)[:2], [{"t": "al_dia"}, {"t": "alta", "terminal": descripcion}]
        )

    def test_la_salida_llega_a_quien_escucha(self):
        cola = self.t.suscribir()
        descripcion = self.abrir(["sh", "-c", "echo hola; read x"])
        sucesos, salida = self.hasta(cola, lambda sucesos, salida: b"hola" in salida)
        self.assertEqual(sucesos[-1]["id"], descripcion["id"])

    def test_corre_en_la_carpeta_pedida_con_terminal_de_colores(self):
        cola = self.t.suscribir()
        self.abrir(["sh", "-c", "pwd; echo $TERM $COLORTERM; read x"])
        _, salida = self.hasta(cola, lambda sucesos, salida: b"truecolor" in salida)
        self.assertIn(str(self.carpeta.resolve()).encode(), salida)
        self.assertIn(b"xterm-256color truecolor", salida)

    def test_con_un_entorno_pedido_no_se_hereda_el_de_managents(self):
        cola = self.t.suscribir()
        with mock.patch.dict(os.environ, {"MARCA": "heredada"}):
            self.abrir(
                ["sh", "-c", "echo [$MARCA] [$OTRA] [$TERM]; read x"],
                entorno={"PATH": os.environ["PATH"], "OTRA": "pedida"},
            )
        self.hasta(cola, lambda sucesos, salida: b"[] [pedida] [xterm-256color]" in salida)

    def test_sin_entorno_pedido_se_hereda_el_de_managents(self):
        cola = self.t.suscribir()
        with mock.patch.dict(os.environ, {"MARCA": "heredada"}):
            self.abrir(["sh", "-c", "echo [$MARCA]; read x"])
        self.hasta(cola, lambda sucesos, salida: b"[heredada]" in salida)

    def test_tiene_terminal_de_control_y_el_tamano_pedido(self):
        cola = self.t.suscribir()
        orden = [
            PY,
            "-c",
            "import os; os.close(os.open('/dev/tty', os.O_RDWR)); "
            "print(os.get_terminal_size()); input()",
        ]
        self.abrir(orden, filas=30, columnas=120)
        self.hasta(cola, lambda sucesos, salida: b"columns=120, lines=30" in salida)

    def test_quien_llega_tarde_recibe_lo_ya_pintado(self):
        primera = self.t.suscribir()
        descripcion = self.abrir(["sh", "-c", "echo antes; read x"])
        self.hasta(primera, lambda sucesos, salida: b"antes" in salida)

        sucesos = self.pendientes(self.t.suscribir())

        self.assertEqual([s["t"] for s in sucesos], ["alta", "salida", "al_dia"])
        self.assertEqual(sucesos[0]["terminal"], descripcion)
        self.assertEqual(sucesos[1]["id"], descripcion["id"])
        self.assertIn(b"antes", base64.b64decode(sucesos[1]["d"]))

    def test_sin_terminales_solo_llega_al_dia(self):
        self.assertEqual(self.pendientes(self.t.suscribir()), [{"t": "al_dia"}])

    def test_dos_que_escuchan_reciben_lo_mismo(self):
        una, otra = self.t.suscribir(), self.t.suscribir()
        self.abrir(["sh", "-c", "sleep 0.3; echo tarde"])
        for cola in (una, otra):
            self.hasta(cola, lambda sucesos, salida: b"tarde" in salida)

    def test_cerrar_todas_no_deja_ninguna_orden_viva(self):
        cola = self.t.suscribir()
        pids = []
        for _ in range(2):
            self.abrir(["sh", "-c", "echo $$; exec cat"])
            pids.append(self.pid_de(cola))

        self.t.cerrar_todas()

        for pid in pids:
            self.muere(pid)
        self.assertEqual(self.t.lista(), [])

    def test_al_terminar_avisa_con_su_codigo(self):
        cola = self.t.suscribir()
        descripcion = self.abrir(["sh", "-c", "exit 3"])
        sucesos, _ = self.hasta_el_fin(cola)
        self.assertEqual(sucesos[-1], {"t": "fin", "id": descripcion["id"], "codigo": 3})
        (terminada,) = self.t.lista()
        self.assertIs(terminada["viva"], False)
        self.assertEqual(terminada["codigo"], 3)

    def test_una_terminada_llega_como_tal_a_quien_llega_tarde(self):
        cola = self.t.suscribir()
        self.abrir(["sh", "-c", "exit 3"])
        self.hasta_el_fin(cola)

        alta = self.pendientes(self.t.suscribir())[0]

        self.assertEqual(alta["t"], "alta")
        self.assertIs(alta["terminal"]["viva"], False)
        self.assertEqual(alta["terminal"]["codigo"], 3)

    def test_una_orden_que_no_existe_lo_dice_y_termina(self):
        cola = self.t.suscribir()
        self.abrir(["no-existe-esta-orden"])
        sucesos, salida = self.hasta_el_fin(cola)
        self.assertIn(b"no se pudo ejecutar no-existe-esta-orden", salida)
        self.assertEqual(sucesos[-1]["codigo"], 1)

    def test_la_salida_no_parte_los_caracteres(self):
        cola = self.t.suscribir()
        self.abrir([PY, "-c", "print('ñ' * 5000)"])
        _, salida = self.hasta_el_fin(cola)
        self.assertIn("ñ" * 5000, salida.decode())

    def test_quien_deja_de_escuchar_no_estorba(self):
        testigo = self.t.suscribir()
        cola = self.t.suscribir()
        self.t.desuscribir(cola)
        self.t.desuscribir(testigo)
        self.assertEqual(self.t.escuchan, 0)
        testigo = self.t.suscribir()
        self.assertEqual(self.t.escuchan, 1)

        self.abrir(["sh", "-c", "sleep 0.2; echo x"])

        sucesos, salida = self.hasta_el_fin(testigo)
        self.assertEqual(sucesos[-1]["codigo"], 0)
        self.assertIn(b"x", salida)
        self.assertEqual(self.pendientes(cola), [{"t": "al_dia"}])

    def test_a_quien_se_atrasa_se_le_corta_y_los_demas_siguen(self):
        diez_lineas = "for i in 0 1 2 3 4 5 6 7 8 9; do echo linea $i; sleep 0.03; done"
        with mock.patch.object(terminales, "ATRASO", 4):
            atento, atrasado = self.t.suscribir(), self.t.suscribir()
            self.abrir(["sh", "-c", diez_lineas])
            _, salida = self.hasta_el_fin(atento)

        self.assertIn(b"linea 9", salida)
        self.assertEqual(self.pendientes(atrasado), [{"t": "corte"}])
        self.assertEqual(self.t.escuchan, 1)

    def test_la_foto_inicial_no_cuenta_como_atraso(self):
        for _ in range(3):
            self.abrir(["cat"])
        with mock.patch.object(terminales, "ATRASO", 2):
            cola = self.t.suscribir()
        self.assertEqual([s["t"] for s in self.pendientes(cola)], ["alta", "alta", "alta", "al_dia"])
        self.assertEqual(self.t.escuchan, 1)

    def test_desuscribir_dos_veces_no_falla(self):
        cola = self.t.suscribir()
        self.t.desuscribir(cola)
        self.t.desuscribir(cola)
        self.assertEqual(self.t.escuchan, 0)


RECIBE_UN_PEGADO = """\
import sys, tty
tty.setraw(0)
print('listo', flush=True)
n = 0
while n < 200000: n += len(sys.stdin.buffer.read1(65536))
print('total', n, flush=True)
"""

# `os.write` y no `print`: la señal puede llegar con el `print` de «listo» a medias, y otro `print`
# dentro del manejador acabaría en «reentrant call».
AVISA_DEL_TAMANO = """\
import os, signal, time
signal.signal(signal.SIGWINCH, lambda *a: os.write(1, f'{os.get_terminal_size()}\\n'.encode()))
print('listo', flush=True)
while True: time.sleep(0.05)
"""

IGNORA_LA_SENAL = 'trap "" HUP; echo $$; while :; do sleep 0.1; done'


class Anotaciones(Base):
    """Lo que se sabe de la sesión de una terminal («En vivo») viaja por el mismo flujo."""

    def test_anotar_reparte_la_anotacion_a_quien_escucha(self):
        descripcion = self.abrir(["cat"])
        cola = self.t.suscribir()
        self.pendientes(cola)

        self.t.anotar(descripcion["id"], {"contexto": 84_200})

        self.assertEqual(
            self.pendientes(cola), [{"t": "vivo", "id": descripcion["id"], "vivo": {"contexto": 84_200}}]
        )

    def test_quien_llega_tarde_recibe_la_ultima_anotacion_con_la_foto(self):
        descripcion = self.abrir(["cat"])
        self.t.anotar(descripcion["id"], {"contexto": 1})
        self.t.anotar(descripcion["id"], {"contexto": 2})

        sucesos = self.pendientes(self.t.suscribir())

        self.assertEqual([s["t"] for s in sucesos], ["alta", "vivo", "al_dia"])
        self.assertEqual(sucesos[1], {"t": "vivo", "id": descripcion["id"], "vivo": {"contexto": 2}})

    def test_una_terminal_sin_anotar_no_trae_nada_de_mas(self):
        self.abrir(["cat"])
        self.assertEqual([s["t"] for s in self.pendientes(self.t.suscribir())], ["alta", "al_dia"])

    def test_anotar_con_sesion_cambia_la_sesion_de_la_terminal(self):
        descripcion = self.abrir(["cat"], sesion="vieja")
        self.t.anotar(descripcion["id"], {"contexto": 1})
        self.assertEqual(self.t.de_sesion("vieja")["id"], descripcion["id"])

        self.t.anotar(descripcion["id"], {"contexto": 1}, sesion="nueva")

        self.assertIsNone(self.t.de_sesion("vieja"))
        self.assertEqual(self.t.de_sesion("nueva")["id"], descripcion["id"])
        self.assertEqual(self.t.lista()[0]["sesion"], "nueva")

    def test_no_se_anota_una_terminal_que_no_esta(self):
        descripcion = self.abrir(["cat"])
        self.t.cerrar(descripcion["id"])
        with self.assertRaises(terminales.NoExiste):
            self.t.anotar(descripcion["id"], {"contexto": 1})


class TeclasTamanoYCierre(Base):
    def listo(self, cola):
        self.hasta(cola, lambda sucesos, salida: b"listo" in salida)

    def test_lo_que_se_escribe_llega_a_la_orden(self):
        cola = self.t.suscribir()
        descripcion = self.abrir(["cat"])
        self.t.escribir(descripcion["id"], b"hola\n")
        # Una vez lo repite la terminal (el eco) y otra lo devuelve `cat`.
        self.hasta(cola, lambda sucesos, salida: salida.count(b"hola") == 2)

    def test_un_pegado_largo_llega_entero(self):
        cola = self.t.suscribir()
        descripcion = self.abrir([PY, "-c", RECIBE_UN_PEGADO])
        self.listo(cola)
        self.t.escribir(descripcion["id"], b"x" * 200000)
        self.hasta(cola, lambda sucesos, salida: b"total 200000" in salida)

    def test_cambiar_el_tamano_avisa_a_la_orden(self):
        cola = self.t.suscribir()
        descripcion = self.abrir([PY, "-c", AVISA_DEL_TAMANO])
        self.listo(cola)
        self.t.redimensionar(descripcion["id"], 40, 100)
        self.hasta(cola, lambda sucesos, salida: b"columns=100, lines=40" in salida)

    def test_quien_llega_tarde_sabe_el_tamano_que_tiene_ahora(self):
        descripcion = self.abrir(["cat"])
        self.t.redimensionar(descripcion["id"], 40, 100)
        alta = self.pendientes(self.t.suscribir())[0]["terminal"]
        self.assertEqual((alta["filas"], alta["columnas"]), (40, 100))
        self.assertEqual(self.t.lista()[0], alta)

    def test_lo_que_no_existe_se_dice(self):
        with self.assertRaises(terminales.NoExiste):
            self.t.escribir("nada", b"x")
        with self.assertRaises(terminales.NoExiste):
            self.t.redimensionar("nada", 30, 100)
        with self.assertRaises(terminales.NoExiste):
            self.t.cerrar("nada")

    def test_no_se_escribe_en_una_terminada(self):
        cola = self.t.suscribir()
        descripcion = self.abrir(["sh", "-c", "exit 0"])
        self.hasta_el_fin(cola)
        with self.assertRaises(terminales.Terminada):
            self.t.escribir(descripcion["id"], b"x")

    def test_cambiar_el_tamano_de_una_terminada_no_falla(self):
        cola = self.t.suscribir()
        descripcion = self.abrir(["sh", "-c", "exit 0"])
        self.hasta_el_fin(cola)
        self.t.redimensionar(descripcion["id"], 40, 100)

    def test_cerrar_mata_la_orden_y_la_da_de_baja(self):
        cola = self.t.suscribir()
        descripcion = self.abrir(["sh", "-c", "echo $$; exec cat"])
        pid = self.pid_de(cola)

        self.t.cerrar(descripcion["id"])

        self.assertIn({"t": "baja", "id": descripcion["id"]}, self.pendientes(cola))
        self.assertEqual(self.t.lista(), [])
        self.muere(pid)

    def test_tras_la_baja_no_llega_nada_mas_de_esa_terminal(self):
        cola = self.t.suscribir()
        descripcion = self.abrir(["sh", "-c", "echo $$; exec cat"])
        pid = self.pid_de(cola)

        self.t.cerrar(descripcion["id"])
        self.muere(pid)
        time.sleep(0.2)

        self.assertEqual(self.pendientes(cola)[-1], {"t": "baja", "id": descripcion["id"]})

    def test_una_orden_que_ignora_la_senal_muere_igual(self):
        cola = self.t.suscribir()
        descripcion = self.abrir(["sh", "-c", IGNORA_LA_SENAL])
        pid = self.pid_de(cola)
        with mock.patch.object(terminales, "ESPERA_AL_CERRAR", 0.2):
            self.t.cerrar(descripcion["id"])
            self.muere(pid)

    def test_cerrar_todas_mata_tambien_a_la_que_ignora_la_senal(self):
        cola = self.t.suscribir()
        self.abrir(["sh", "-c", IGNORA_LA_SENAL])
        pid = self.pid_de(cola)
        with mock.patch.object(terminales, "ESPERA_AL_CERRAR", 0.2):
            self.t.cerrar_todas()
        self.assertFalse(Path(f"/proc/{pid}").exists())

    def test_cerrar_una_terminada_solo_la_quita(self):
        cola = self.t.suscribir()
        descripcion = self.abrir(["sh", "-c", "exit 0"])
        self.hasta_el_fin(cola)
        self.t.cerrar(descripcion["id"])
        self.assertEqual(self.t.lista(), [])

    def test_la_memoria_guarda_lo_reciente_y_empieza_en_linea(self):
        orden = [PY, "-c", "for i in range(300): print(f'linea {i:03}')\ninput()"]
        with mock.patch.object(terminales, "MEMORIA", 2000):
            cola = self.t.suscribir()
            self.abrir(orden)
            self.hasta(cola, lambda sucesos, salida: b"linea 299" in salida)
            sucesos = self.pendientes(self.t.suscribir())

        self.assertEqual([s["t"] for s in sucesos], ["alta", "salida", "al_dia"])
        guardado = base64.b64decode(sucesos[1]["d"])
        self.assertLessEqual(len(guardado), 2000)
        self.assertGreater(len(guardado), 1900)
        self.assertTrue(guardado.startswith(b"linea "), guardado[:20])
        self.assertIn(b"linea 299", guardado)
        self.assertNotIn(b"linea 000", guardado)

    def test_la_memoria_sin_saltos_de_linea_guarda_el_final(self):
        orden = [PY, "-c", "print('a' * 5000 + 'fin', end='', flush=True); input()"]
        with mock.patch.object(terminales, "MEMORIA", 2000):
            cola = self.t.suscribir()
            self.abrir(orden)
            self.hasta(cola, lambda sucesos, salida: b"fin" in salida)
            sucesos = self.pendientes(self.t.suscribir())

        guardado = base64.b64decode(sucesos[1]["d"])
        self.assertEqual(guardado, b"a" * 1997 + b"fin")

    # Lo que hace un programa a pantalla completa, como Claude Code: activa sus modos una vez, al empezar, y
    # luego pinta sin un solo salto de línea.
    COMPLETA = (
        "import signal, os, sys, time\n"
        "def pinta(*_):\n"
        "    c, f = os.get_terminal_size(1); os.write(1, f'<{f}x{c}>'.encode())\n"
        "signal.signal(signal.SIGWINCH, pinta)\n"
        "os.write(1, b'\\x1b[?2004h\\x1b[?1049h\\x1b[?1002;1006h\\x1b[?1002l')\n"
        "os.write(1, b'\\x1b[38;2;10;20;30mAb' * int(sys.argv[1]) + b'FIN')\n"
        "while True: time.sleep(0.05)\n"
    )

    def foto_de(self, veces):
        """Lo primero que recibe quien llega cuando la orden ya ha pintado, y la cola en la que llega."""
        cola = self.t.suscribir()
        self.abrir([PY, "-c", self.COMPLETA, str(veces)], filas=20, columnas=60)
        self.hasta(cola, lambda _, salida: b"FIN" in salida)
        tarde = self.t.suscribir()
        sucesos, salida = self.hasta(tarde, lambda sucesos, _: sucesos[-1]["t"] == "al_dia")
        return salida, tarde

    def test_al_perder_el_principio_conserva_los_modos_de_la_terminal(self):
        with mock.patch.object(terminales, "MEMORIA", 2000):
            salida, _ = self.foto_de(1000)
        modos, _, _ = salida.partition(b"\x1b[38")
        self.assertTrue(modos.startswith(b"\x1b[?1049h"), modos)  # antes que nada: cambia de pantalla
        self.assertEqual(set(re.findall(rb"\x1b\[\?\d+[hl]", modos)), {b"\x1b[?1049h", b"\x1b[?2004h", b"\x1b[?1002l", b"\x1b[?1006h"})

    def test_sin_perder_nada_la_foto_es_lo_que_pinto(self):
        salida, _ = self.foto_de(3)
        self.assertTrue(salida.startswith(b"\x1b[?2004h\x1b[?1049h"), salida)

    def test_el_recorte_no_parte_una_secuencia(self):
        for tope in range(2000, 2018):  # la secuencia mide 17: alguno cae en medio seguro
            with self.subTest(tope=tope), mock.patch.object(terminales, "MEMORIA", tope):
                salida, _ = self.foto_de(300)
                resto = re.sub(rb"^(\x1b\[\?\d+[hl])+", b"", salida)
                self.assertRegex(resto, rb"^\x1b\[38;2;10;20;30mAb")
                self.t.cerrar_todas()

    def test_a_pantalla_completa_se_pide_que_repinte_si_falta_el_principio(self):
        with mock.patch.object(terminales, "MEMORIA", 2000):
            _, tarde = self.foto_de(1000)
        _, salida = self.hasta(tarde, lambda _, salida: b"<20x60>" in salida)
        self.assertIn(b"<20x60>", salida)  # acaba con el tamaño que tenía

    def test_con_la_foto_entera_no_se_pide_que_repinte(self):
        _, tarde = self.foto_de(3)
        time.sleep(terminales.REPINTADO * 3)
        self.assertEqual(self.pendientes(tarde), [])

    def test_de_sesion_da_la_terminal_viva(self):
        descripcion = self.abrir(["cat"], sesion=ID)
        self.assertEqual(self.t.de_sesion(ID)["id"], descripcion["id"])
        self.assertIsNone(self.t.de_sesion("22222222-2222-4222-8222-222222222222"))
        self.t.cerrar(descripcion["id"])
        self.assertIsNone(self.t.de_sesion(ID))

    def test_de_sesion_no_da_una_terminada(self):
        cola = self.t.suscribir()
        self.abrir(["sh", "-c", "exit 0"], sesion=ID)
        self.hasta_el_fin(cola)
        self.assertIsNone(self.t.de_sesion(ID))


if __name__ == "__main__":
    unittest.main()
