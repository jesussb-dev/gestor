"""`/api/cuota` y `/api/coste`: lo que la cabina enseña de la cuota y del coste acumulado."""

import json
import time

from gestor import sesiones, vivo
from tests.test_servidor import ID, ConServidor


class LaCuotaEnElPanel(ConServidor):
    def guardar(self, cinco, semana, t=None):
        fichero = vivo.fichero_de_cuota(self.configuracion.cache)
        fichero.parent.mkdir(parents=True, exist_ok=True)
        fichero.write_text(json.dumps({"t": t or time.time(), "five_hour": cinco, "seven_day": semana}), encoding="utf-8")

    def test_enseña_las_dos_ventanas_de_claude_code(self):
        futuro = time.time() + 3600
        self.guardar({"used_percentage": 62.5, "resets_at": futuro}, {"used_percentage": 19, "resets_at": futuro + 9999})
        estado, datos = self.pedir("GET", "/api/cuota")
        self.assertEqual(estado, 200)
        (claude,) = datos["herramientas"]
        self.assertEqual(claude["nombre"], "claude-code")
        self.assertEqual(claude["cuota"]["cinco_horas"]["porcentaje"], 62.5)
        self.assertEqual(claude["cuota"]["semanal"]["porcentaje"], 19)

    def test_una_ventana_ya_reiniciada_sale_sin_datos(self):
        pasado = time.time() - 10
        self.guardar({"used_percentage": 90, "resets_at": pasado}, {"used_percentage": 19, "resets_at": time.time() + 99})
        _, datos = self.pedir("GET", "/api/cuota")
        cuota = datos["herramientas"][0]["cuota"]
        self.assertIsNone(cuota["cinco_horas"])
        self.assertEqual(cuota["semanal"]["porcentaje"], 19)

    def test_sin_fichero_dice_por_que_no_hay_datos(self):
        _, datos = self.pedir("GET", "/api/cuota")
        cuota = datos["herramientas"][0]["cuota"]
        self.assertIsNone(cuota["cinco_horas"])
        self.assertIn("Pro o Max", cuota["nota"])

    def test_pide_el_token_como_el_resto(self):
        estado, _ = self.pedir("GET", "/api/cuota", token=None)
        self.assertEqual(estado, 403)


class ElCosteAcumuladoEnElPanel(ConServidor):
    def test_suma_por_proyecto_y_sobrevive_al_borrado(self):
        registro = sesiones.carpeta_de_sesiones(self.repo, self.configuracion.sesiones) / f"{ID}.jsonl"
        with registro.open("a", encoding="utf-8") as fichero:
            fichero.write(json.dumps({"type": "cost-state", "totalCostUSD": 3.25}) + "\n")
        self.pedir("GET", "/api/proyectos")
        registro.unlink()
        estado, datos = self.pedir("GET", "/api/coste")
        self.assertEqual(estado, 200)
        self.assertEqual(datos["proyectos"]["Demo"]["coste"], 3.25)

    def test_sin_nada_anotado_va_vacio(self):
        self.assertEqual(self.pedir("GET", "/api/coste"), (200, {"proyectos": {}}))
