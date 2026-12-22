import unittest

from managents.cuota import Cuota, Ventana, a_json, vigente


class LaCuota(unittest.TestCase):
    def test_ventana_pasada_es_sin_datos(self):
        self.assertIsNone(vigente(Ventana(40.0, 100.0), 100.0))
        self.assertIsNone(vigente(Ventana(40.0, 100.0), 101.0))

    def test_ventana_vigente_se_conserva(self):
        ventana = Ventana(40.0, 100.0)
        self.assertEqual(vigente(ventana, 99.0), ventana)

    def test_sin_ventana_es_sin_datos(self):
        self.assertIsNone(vigente(None, 1.0))

    def test_a_json_filtra_la_ventana_pasada_y_deja_la_otra(self):
        cuota = Cuota(Ventana(10.0, 50.0), Ventana(20.0, 500.0), 40.0, None)
        datos = a_json(cuota, 100.0)
        self.assertIsNone(datos["cinco_horas"])
        self.assertEqual(datos["semanal"], {"porcentaje": 20.0, "reinicia": 500.0})
        self.assertEqual(datos["actualizada"], 40.0)

    def test_a_json_con_las_dos_ventanas_ausentes_lleva_la_nota(self):
        datos = a_json(Cuota(None, None, None, "Abre una sesión desde el panel."), 1.0)
        self.assertIsNone(datos["cinco_horas"])
        self.assertIsNone(datos["semanal"])
        self.assertEqual(datos["nota"], "Abre una sesión desde el panel.")


if __name__ == "__main__":
    unittest.main()
