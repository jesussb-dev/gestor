import base64
import queue
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path

from gestor import terminales

PY = sys.executable
ID = "11111111-1111-4111-8111-111111111111"
CLAVES = {"id", "proyecto", "sesion", "titulo", "viva", "codigo"}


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
        descripcion = self.abrir(["cat"], sesion=ID)
        self.assertEqual(set(descripcion), CLAVES)
        self.assertIsInstance(descripcion["id"], str)
        self.assertEqual(descripcion["proyecto"], "Demo")
        self.assertEqual(descripcion["titulo"], "prueba")
        self.assertEqual(descripcion["sesion"], ID)
        self.assertIs(descripcion["viva"], True)
        self.assertIsNone(descripcion["codigo"])
        self.assertEqual(self.t.lista(), [descripcion])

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

    def test_desuscribir_dos_veces_no_falla(self):
        cola = self.t.suscribir()
        self.t.desuscribir(cola)
        self.t.desuscribir(cola)
        self.assertEqual(self.t.escuchan, 0)


if __name__ == "__main__":
    unittest.main()
