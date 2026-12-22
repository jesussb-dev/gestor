"""`/api/cuota` y `/api/coste`: lo que la cabina enseña de la cuota y del coste acumulado."""

import json
import time

from managents import sesiones, vivo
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


class CodexEnElPanel(ConServidor):
    def registro(self, eventos, dia="2026/12/18"):
        ruta = self.configuracion.codex / "sessions" / dia / "rollout-x.jsonl"
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text("".join(json.dumps(e) + "\n" for e in eventos), encoding="utf-8")

    def test_sin_carpeta_de_codex_no_sale(self):
        _, datos = self.pedir("GET", "/api/cuota")
        self.assertEqual([h["nombre"] for h in datos["herramientas"]], ["claude-code"])

    def test_con_registros_de_codex_sale_su_cuota(self):
        futuro = time.time() + 3600
        limites = {"primary": {"used_percent": 33.0, "resets_at": futuro}, "secondary": {"used_percent": 4.0, "resets_at": futuro + 9}}
        self.registro([
            {"type": "session_meta", "payload": {"id": "c1", "cwd": str(self.repo)}},
            {"type": "event_msg", "payload": {"type": "token_count", "info": {"total_token_usage": {"total_tokens": 900}}, "rate_limits": limites}},
        ])
        _, datos = self.pedir("GET", "/api/cuota")
        codex = datos["herramientas"][1]
        self.assertEqual(codex["nombre"], "codex")
        self.assertEqual(codex["cuota"]["cinco_horas"]["porcentaje"], 33.0)

    def test_los_tokens_de_codex_van_al_libro_del_proyecto_cuya_ruta_coincide(self):
        self.registro([
            {"type": "session_meta", "payload": {"id": "c1", "cwd": str(self.repo)}},
            {"type": "event_msg", "payload": {"type": "token_count", "info": {"total_token_usage": {"total_tokens": 900}}, "rate_limits": None}},
        ])
        self.registro([{"type": "session_meta", "payload": {"id": "c2", "cwd": "/otro/sitio"}}], dia="2026/12/17")
        self.panel.volcar_todo()
        total = self.panel.libro.totales()["Demo"]
        self.assertEqual((total["tokens"], total["sin_precio"]), (900, True))

    def test_pedir_el_coste_tambien_vuelca_lo_nuevo_de_codex(self):
        self.registro([
            {"type": "session_meta", "payload": {"id": "c9", "cwd": str(self.repo)}},
            {"type": "event_msg", "payload": {"type": "token_count", "info": {"total_token_usage": {"total_tokens": 70}}, "rate_limits": None}},
        ])
        _, datos = self.pedir("GET", "/api/coste")
        self.assertEqual(datos["proyectos"]["Demo"]["tokens"], 70)


class OpenCodeEnElPanel(ConServidor):
    def con_uso(self, valores):
        from managents.herramientas.opencode import OpenCode

        llamadas = []

        class Falso(OpenCode):
            def uso_5h(self, ahora):
                llamadas.append(ahora)
                return valores[min(len(llamadas), len(valores)) - 1]

        self.panel.otras = {"opencode": Falso("m/x")}
        return llamadas

    def test_enseña_el_uso_de_5_horas_sin_cuota(self):
        uso = {"desde": 0, "tramo": 1800, "tramos": [0, 3], "tokens": 3, "coste": 1.2}
        self.con_uso([uso])
        _, datos = self.pedir("GET", "/api/cuota")
        opencode = datos["herramientas"][1]
        self.assertEqual((opencode["nombre"], opencode["cuota"], opencode["uso_5h"]), ("opencode", None, uso))
        self.assertIsNone(datos["herramientas"][0]["uso_5h"])

    def test_si_no_se_puede_saber_no_sale(self):
        self.con_uso([None])
        _, datos = self.pedir("GET", "/api/cuota")
        self.assertEqual([h["nombre"] for h in datos["herramientas"]], ["claude-code"])

    def test_no_lee_la_base_en_cada_peticion(self):
        llamadas = self.con_uso([{"tokens": 1}, {"tokens": 2}])
        self.pedir("GET", "/api/cuota")
        _, datos = self.pedir("GET", "/api/cuota")
        self.assertEqual(len(llamadas), 1)
        self.assertEqual(datos["herramientas"][1]["uso_5h"], {"tokens": 1})
