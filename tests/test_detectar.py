import json
import subprocess
import unittest

from managents import config
from managents.herramientas import detectar
from managents.herramientas.detectar import SIN_MODELO, Detectada

MODELO = "anthropic/claude-sonnet-4-5"


def en_el_path(*encontrados):
    """Un `shutil.which` de mentira: encuentra solo esos nombres (o rutas) y apunta qué se buscó."""
    buscados = []

    def buscar(nombre):
        buscados.append(nombre)
        if nombre not in encontrados:
            return None
        return "/usr/bin/opencode" if nombre == "opencode" else nombre

    buscar.buscados = buscados
    return buscar


class OpenCodeDice:
    """Un `subprocess.run` de mentira para `opencode debug config`: responde lo que se le diga."""

    def __init__(self, salida="{}", codigo=0, error="", fallo=None):
        self.salida, self.codigo, self.error, self.fallo = salida, codigo, error, fallo
        self.llamadas = []

    def __call__(self, orden, **opciones):
        self.llamadas.append((orden, opciones))
        if self.fallo:
            raise self.fallo
        return subprocess.CompletedProcess(orden, self.codigo, self.salida, self.error)


class LaDeteccionDeOpenCode(unittest.TestCase):
    def test_sin_opencode_no_se_detecta_nada_ni_se_avisa(self):
        opencode = OpenCodeDice(json.dumps({"model": MODELO}))
        self.assertEqual(detectar.detectar(config.Configuracion(), buscar=en_el_path(), ejecutar=opencode), ([], []))
        self.assertEqual(opencode.llamadas, [])

    def test_en_el_path_sale_con_el_modelo_de_su_propia_configuracion(self):
        opencode = OpenCodeDice(json.dumps({"$schema": "https://opencode.ai/config.json", "model": MODELO}))
        detectadas, avisos = detectar.detectar(config.Configuracion(), buscar=en_el_path("opencode"), ejecutar=opencode)
        self.assertEqual(detectadas, [Detectada("opencode", "/usr/bin/opencode", MODELO)])
        self.assertTrue(detectadas[0].disponible)
        self.assertEqual(avisos, [])
        # Sus plugins no se cargan (`--pure`), y fuera de cualquier proyecto, para que no mande la ficha de uno.
        ((orden, opciones),) = opencode.llamadas
        self.assertEqual(orden, ["/usr/bin/opencode", "debug", "config", "--pure"])
        self.assertEqual(opciones["cwd"], "/")
        self.assertIn("timeout", opciones)

    def test_el_modelo_de_managents_gana_y_no_se_pregunta_a_opencode(self):
        opencode = OpenCodeDice(json.dumps({"model": "opencode/big-pickle"}))
        configuracion = config.Configuracion(herramientas={"opencode": {"modelo": MODELO}})
        detectadas, _ = detectar.detectar(configuracion, buscar=en_el_path("opencode"), ejecutar=opencode)
        self.assertEqual(detectadas, [Detectada("opencode", "/usr/bin/opencode", MODELO)])
        self.assertEqual(opencode.llamadas, [])

    def test_el_ejecutable_de_managents_gana_al_path(self):
        buscar = en_el_path("/o/oc", "opencode")
        configuracion = config.Configuracion(herramientas={"opencode": {"modelo": MODELO, "ejecutable": "/o/oc"}})
        detectadas, _ = detectar.detectar(configuracion, buscar=buscar, ejecutar=OpenCodeDice())
        self.assertEqual(detectadas, [Detectada("opencode", "/o/oc", MODELO)])
        self.assertEqual(buscar.buscados, ["/o/oc"])

    def test_configurada_pero_no_encontrada_no_se_ofrece_y_se_avisa(self):
        # El ejecutable de ManAgents no se cambia en silencio por el del PATH.
        for herramientas, buscar, buscado in (
            ({"opencode": {"modelo": MODELO, "ejecutable": "/o/oc"}}, en_el_path("opencode"), "/o/oc"),
            ({"opencode": {"modelo": MODELO}}, en_el_path(), "opencode"),
        ):
            with self.subTest(herramientas=herramientas):
                configuracion = config.Configuracion(herramientas=herramientas)
                detectadas, avisos = detectar.detectar(configuracion, buscar=buscar, ejecutar=OpenCodeDice())
                self.assertEqual(detectadas, [])
                (aviso,) = avisos
                self.assertIn(f"no se encuentra «{buscado}»", aviso)
                self.assertIn("herramientas.opencode", aviso)

    def test_sin_modelo_en_ninguna_parte_sale_sin_poder_usarse_y_dice_por_que(self):
        for salida in ("{}", json.dumps({"model": ""}), json.dumps({"model": 3})):
            with self.subTest(salida=salida):
                detectadas, _ = detectar.detectar(config.Configuracion(), buscar=en_el_path("opencode"), ejecutar=OpenCodeDice(salida))
                self.assertEqual(detectadas, [Detectada("opencode", "/usr/bin/opencode", None, SIN_MODELO)])
                self.assertFalse(detectadas[0].disponible)
        self.assertIn("gratuito que recibe el código del proyecto", SIN_MODELO)
        self.assertIn("~/.config/opencode/opencode.json", SIN_MODELO)

    def test_si_no_se_puede_leer_su_configuracion_lo_dice_con_el_detalle(self):
        for opencode, detalle in (
            (OpenCodeDice(codigo=1, error="Error: unknown option --pure\n"), "unknown option --pure"),
            (OpenCodeDice("esto no es JSON"), "no devolvió JSON"),
            (OpenCodeDice(json.dumps(["model"])), "no devolvió JSON"),
            (OpenCodeDice(fallo=subprocess.TimeoutExpired(["opencode"], 15)), "tardó más de 15 s"),
            (OpenCodeDice(fallo=PermissionError(13, "Permission denied")), "Permission denied"),
        ):
            with self.subTest(detalle=detalle):
                ((detectada,), _) = detectar.detectar(config.Configuracion(), buscar=en_el_path("opencode"), ejecutar=opencode)
                self.assertIsNone(detectada.modelo)
                self.assertTrue(detectada.motivo.startswith("No se pudo leer el modelo de la configuración de OpenCode"), detectada.motivo)
                self.assertIn(detalle, detectada.motivo)
                self.assertIn("herramientas.opencode.modelo", detectada.motivo)


if __name__ == "__main__":
    unittest.main()
