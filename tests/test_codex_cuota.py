import json
import os
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from managents.herramientas import codex_cuota
from managents.herramientas.codex_cuota import UsoCodex, leer_cuota, uso_de_sesiones

AHORA = 1_000_000.0


def meta(sesion="c1", cwd="/p/Demo"):
    return {"timestamp": "2026-12-18T10:00:00Z", "type": "session_meta", "payload": {"id": sesion, "cwd": cwd}}


def conteo(total, ultimo, limites):
    return {
        "timestamp": "2026-12-18T10:01:00Z",
        "type": "event_msg",
        "payload": {
            "type": "token_count",
            "info": {"total_token_usage": {"total_tokens": total}, "last_token_usage": {"total_tokens": ultimo}},
            "rate_limits": limites,
        },
    }


def limites(cinco=9.0, semana=19.0, r5=AHORA + 3600, rs=AHORA + 90000):
    return {
        "primary": {"used_percent": cinco, "window_minutes": 300, "resets_at": r5},
        "secondary": {"used_percent": semana, "window_minutes": 10080, "resets_at": rs},
    }


class ConCarpeta(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.home = Path(carpeta.name)

    def rollout(self, nombre, eventos, mtime=None, dia="2026/12/18"):
        ruta = self.home / "sessions" / dia / f"rollout-{nombre}.jsonl"
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text("".join(json.dumps(e) + "\n" for e in eventos), encoding="utf-8")
        if mtime is not None:
            os.utime(ruta, (mtime, mtime))
        return ruta


class LaCuotaDeCodex(ConCarpeta):
    def test_lee_las_dos_ventanas_del_ultimo_evento(self):
        self.rollout("a", [meta(), conteo(10, 10, limites(cinco=5.0)), conteo(30, 20, limites(cinco=9.0, semana=19.0))])
        cuota = leer_cuota(self.home, AHORA)
        self.assertEqual(cuota.cinco_horas.porcentaje, 9.0)
        self.assertEqual(cuota.cinco_horas.reinicia, AHORA + 3600)
        self.assertEqual(cuota.semanal.porcentaje, 19.0)
        self.assertIsNone(cuota.nota)

    def test_ultima_cuota_no_nula(self):
        self.rollout("a", [meta(), conteo(10, 10, limites(cinco=7.0)), conteo(30, 20, None)])
        self.assertEqual(leer_cuota(self.home, AHORA).cinco_horas.porcentaje, 7.0)

    def test_si_el_mas_reciente_no_tiene_cuota_mira_el_anterior(self):
        self.rollout("a", [meta(), conteo(10, 10, limites(cinco=7.0))], mtime=AHORA - 500)
        self.rollout("b", [meta("c2"), conteo(5, 5, None)], mtime=AHORA - 10)
        self.assertEqual(leer_cuota(self.home, AHORA).cinco_horas.porcentaje, 7.0)

    def test_ventana_pasada_es_sin_datos_pero_no_borra_la_otra(self):
        self.rollout("a", [meta(), conteo(10, 10, limites(r5=AHORA - 1))])
        cuota = leer_cuota(self.home, AHORA)
        self.assertEqual(cuota.cinco_horas.reinicia, AHORA - 1)  # el filtrado es de `cuota.a_json`
        self.assertIsNotNone(cuota.semanal)

    def test_sin_carpeta_dice_por_que(self):
        cuota = leer_cuota(self.home / "no-existe", AHORA)
        self.assertEqual((cuota.cinco_horas, cuota.semanal), (None, None))
        self.assertIn("no-existe", cuota.nota)

    def test_sin_ninguna_cuota_en_los_registros_lo_dice(self):
        self.rollout("a", [meta(), conteo(10, 10, None)])
        self.assertIn("rate_limits", leer_cuota(self.home, AHORA).nota)

    def test_campo_desconocido_da_nota_y_no_falla(self):
        self.rollout("a", [meta(), conteo(10, 10, {"primary": {"used_percent": "casi", "resets_at": "mañana"}})])
        cuota = leer_cuota(self.home, AHORA)
        self.assertIsNone(cuota.cinco_horas)
        self.assertIsNotNone(cuota.nota)

    def test_fichero_grande_solo_lee_la_cola(self):
        eventos = [meta()] + [{"type": "response_item", "payload": {"x": "y" * 1000}}] * 3000
        eventos.append(conteo(10, 10, limites(cinco=11.0)))
        ruta = self.rollout("a", eventos)
        self.assertGreater(ruta.stat().st_size, 2 * codex_cuota.COLA)
        self.assertEqual(leer_cuota(self.home, AHORA).cinco_horas.porcentaje, 11.0)

    def test_linea_rota_en_la_cola_no_tumba_la_lectura(self):
        ruta = self.rollout("a", [meta(), conteo(10, 10, limites(cinco=4.0))])
        with ruta.open("a", encoding="utf-8") as fichero:
            fichero.write('{"type":"event_msg","payl')
        self.assertEqual(leer_cuota(self.home, AHORA).cinco_horas.porcentaje, 4.0)


class ElUsoDeCodex(ConCarpeta):
    def test_tokens_son_el_acumulado_y_no_la_suma(self):
        self.rollout("a", [meta(), conteo(100, 100, None), conteo(100, 100, None), conteo(250, 150, None)])
        (uso,) = uso_de_sesiones(self.home)
        self.assertEqual(uso.tokens, 250)

    def test_el_proyecto_sale_de_session_meta(self):
        self.rollout("a", [meta("sesion-a", "/home/x/Projects/Demo"), conteo(10, 10, None)])
        (uso,) = uso_de_sesiones(self.home)
        self.assertEqual((uso.sesion, uso.proyecto_ruta), ("sesion-a", "/home/x/Projects/Demo"))

    def test_sin_session_meta_o_sin_tokens_no_cuenta(self):
        self.rollout("a", [conteo(10, 10, None)])
        self.rollout("b", [meta("b")])
        self.assertEqual(uso_de_sesiones(self.home), [])

    def test_sin_carpeta_es_lista_vacia(self):
        self.assertEqual(uso_de_sesiones(self.home / "no"), [])

    def test_un_registro_que_no_ha_cambiado_no_se_vuelve_a_leer(self):
        ruta = self.rollout("a", [meta(), conteo(10, 10, None)])
        uso_de_sesiones(self.home)
        with unittest.mock.patch.object(codex_cuota, "_leer_uso", wraps=codex_cuota._leer_uso) as leer:
            (uso,) = uso_de_sesiones(self.home)
            self.assertEqual((leer.call_count, uso.tokens), (0, 10))
            with ruta.open("a", encoding="utf-8") as fichero:
                fichero.write(json.dumps(conteo(99, 89, None)) + "\n")
            (uso,) = uso_de_sesiones(self.home)
            self.assertEqual((leer.call_count, uso.tokens), (1, 99))


if __name__ == "__main__":
    unittest.main()
