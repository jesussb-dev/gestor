"""Precalentar una herramienta: una orden en segundo plano y saber si sigue en ello."""

import subprocess
import threading
import unittest

from managents.precalentar import TOPE, Precalentado


class Lenta:
    """Un `subprocess.run` de mentira que no acaba hasta que se le suelta."""

    def __init__(self, fallo=None):
        self.soltar = threading.Event()
        self.ordenes = []
        self.fallo = fallo

    def __call__(self, orden, **opciones):
        self.ordenes.append((orden, opciones))
        if self.fallo:
            raise self.fallo
        self.soltar.wait(5)


class ElPrecalentado(unittest.TestCase):
    def test_antes_de_empezar_no_carga(self):
        self.assertIsNone(Precalentado(["x"], ejecutar=Lenta()).cargando())

    def test_mientras_corre_dice_cuanto_lleva_y_al_acabar_ya_no(self):
        ahora = [100.0]
        lenta = Lenta()
        precalentado = Precalentado(["x"], ejecutar=lenta, reloj=lambda: ahora[0])
        precalentado.empezar()
        ahora[0] = 142.5
        self.assertEqual(precalentado.cargando(), 42.5)
        lenta.soltar.set()
        self.assertTrue(precalentado.esperar(5))
        self.assertIsNone(precalentado.cargando())

    def test_corre_la_orden_sin_terminal_y_con_tope(self):
        lenta = Lenta()
        lenta.soltar.set()
        precalentado = Precalentado(["opencode", "debug", "config"], ejecutar=lenta)
        precalentado.empezar()
        precalentado.esperar(5)
        ((orden, opciones),) = lenta.ordenes
        self.assertEqual(orden, ["opencode", "debug", "config"])
        self.assertEqual(opciones["timeout"], TOPE)
        for flujo in ("stdin", "stdout", "stderr"):
            self.assertIs(opciones[flujo], subprocess.DEVNULL)

    def test_si_no_se_puede_ejecutar_no_se_queda_cargando(self):
        for fallo in (FileNotFoundError("no está"), subprocess.TimeoutExpired(["x"], TOPE)):
            precalentado = Precalentado(["x"], ejecutar=Lenta(fallo))
            precalentado.empezar()
            self.assertTrue(precalentado.esperar(5))
            self.assertIsNone(precalentado.cargando())

    def test_con_una_orden_de_verdad(self):
        precalentado = Precalentado(["true"])
        precalentado.empezar()
        self.assertTrue(precalentado.esperar(5))
        self.assertIsNone(precalentado.cargando())
