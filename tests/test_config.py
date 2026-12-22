import json
import tempfile
import unittest
from pathlib import Path

from managents import config


class CarpetaTemporal(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name)
        self.boveda = self.raiz / "Boveda"
        self.proyectos = self.raiz / "Projects"
        (self.boveda / "Proyectos").mkdir(parents=True)
        self.proyectos.mkdir()

    def configuracion(self):
        return config.Configuracion(boveda=self.boveda, proyectos=self.proyectos)

    def ficha(self, nombre, ruta, resumen="Un resumen"):
        carpeta = self.boveda / "Proyectos" / nombre
        carpeta.mkdir()
        (carpeta / "Ficha.md").write_text(
            f"---\nproyecto: {nombre}\nresumen: {resumen}\nruta: {ruta}\nestado: activo\n---\n\n# {nombre}\n",
            encoding="utf-8",
        )
        return carpeta


class Cargar(CarpetaTemporal):
    def test_sin_fichero_usa_los_valores_por_defecto(self):
        c = config.cargar(self.raiz / "no-existe.json")
        self.assertEqual(c.boveda, Path.home() / "Boveda")
        self.assertEqual(c.proyectos, Path.home() / "Projects")
        self.assertEqual(c.aviso_contexto, 150_000)

    def test_el_fichero_cambia_solo_lo_que_nombra(self):
        ruta = self.raiz / "config.json"
        ruta.write_text(json.dumps({"boveda": "~/Notas", "aviso_contexto": 90000}), encoding="utf-8")
        c = config.cargar(ruta)
        self.assertEqual(c.boveda, Path.home() / "Notas")
        self.assertEqual(c.aviso_contexto, 90000)
        self.assertEqual(c.proyectos, Path.home() / "Projects")

    def test_una_clave_desconocida_es_un_error_con_su_nombre(self):
        ruta = self.raiz / "config.json"
        ruta.write_text(json.dumps({"bobeda": "~/Notas"}), encoding="utf-8")
        with self.assertRaisesRegex(config.ConfiguracionInvalida, "bobeda"):
            config.cargar(ruta)

    def test_el_agente_tiene_media_hora_y_el_modelo_de_siempre_si_no_se_dice_otra_cosa(self):
        c = config.cargar(self.raiz / "no-existe.json")
        self.assertEqual((c.tope_agente, c.modelo_agente), (30, None))

    def test_el_tope_y_el_modelo_del_agente_se_pueden_cambiar(self):
        ruta = self.raiz / "config.json"
        ruta.write_text(json.dumps({"tope_agente": 10, "modelo_agente": "sonnet"}), encoding="utf-8")
        c = config.cargar(ruta)
        self.assertEqual((c.tope_agente, c.modelo_agente), (10, "sonnet"))

    def test_un_tope_o_un_modelo_del_agente_sin_sentido_es_un_error(self):
        ruta = self.raiz / "config.json"
        for clave, valor in (("tope_agente", 0), ("tope_agente", "30"), ("modelo_agente", ""), ("modelo_agente", 5)):
            with self.subTest(clave=clave, valor=valor):
                ruta.write_text(json.dumps({clave: valor}), encoding="utf-8")
                with self.assertRaisesRegex(config.ConfiguracionInvalida, clave):
                    config.cargar(ruta)

    def test_sin_servicios_definidos_ningun_proyecto_los_tiene(self):
        self.assertEqual(config.cargar(self.raiz / "no-existe.json").servicios, {})

    def test_los_servicios_se_definen_por_proyecto(self):
        ruta = self.raiz / "config.json"
        definicion = {
            "Demo": [
                {"id": "infra", "tipo": "compose"},
                {"id": "api", "tipo": "proceso", "orden": ["npm", "start"], "puerto": 4200},
            ]
        }
        ruta.write_text(json.dumps({"servicios": definicion}), encoding="utf-8")
        infra, api = config.cargar(ruta).servicios["Demo"]
        self.assertEqual((infra.id, infra.tipo), ("infra", "compose"))
        self.assertEqual((api.id, list(api.orden), api.puerto), ("api", ["npm", "start"], 4200))

    def test_un_servicio_mal_definido_es_un_error_que_nombra_el_fichero_y_el_proyecto(self):
        ruta = self.raiz / "config.json"
        ruta.write_text(json.dumps({"servicios": {"Demo": [{"id": "api", "tipo": "proceso"}]}}), encoding="utf-8")
        with self.assertRaises(config.ConfiguracionInvalida) as error:
            config.cargar(ruta)
        self.assertIn(str(ruta), str(error.exception))
        self.assertIn("Demo", str(error.exception))
        self.assertIn("orden", str(error.exception))


class Descubrir(CarpetaTemporal):
    def test_un_proyecto_con_ficha_trae_su_ruta_y_su_carpeta_de_la_boveda(self):
        (self.proyectos / "Demo").mkdir()
        carpeta = self.ficha("Demo", self.proyectos / "Demo", resumen="De qué va")
        (proyecto,) = config.descubrir(self.configuracion())
        self.assertEqual(proyecto.nombre, "Demo")
        self.assertEqual(proyecto.ruta, self.proyectos / "Demo")
        self.assertEqual(proyecto.notas, carpeta)
        self.assertEqual(proyecto.cabecera["resumen"], "De qué va")
        self.assertTrue(proyecto.existe)

    def test_una_carpeta_sin_ficha_aparece_sin_notas(self):
        (self.proyectos / "Nuevo").mkdir()
        (proyecto,) = config.descubrir(self.configuracion())
        self.assertEqual((proyecto.nombre, proyecto.ruta, proyecto.notas), ("Nuevo", self.proyectos / "Nuevo", None))

    def test_la_ficha_manda_sobre_el_nombre_de_la_carpeta(self):
        (self.proyectos / "repo-con-otro-nombre").mkdir()
        self.ficha("Demo", self.proyectos / "repo-con-otro-nombre")
        self.assertEqual([p.nombre for p in config.descubrir(self.configuracion())], ["Demo"])

    def test_ignora_ficheros_y_carpetas_ocultas(self):
        (self.proyectos / ".oculta").mkdir()
        (self.proyectos / "entrega.zip").write_text("", encoding="utf-8")
        self.assertEqual(config.descubrir(self.configuracion()), [])

    def test_una_ficha_cuya_ruta_no_existe_se_lista_marcada(self):
        self.ficha("Perdido", self.raiz / "ya-no-esta")
        (proyecto,) = config.descubrir(self.configuracion())
        self.assertEqual((proyecto.nombre, proyecto.existe), ("Perdido", False))

    def test_una_ficha_sin_ruta_no_es_un_proyecto(self):
        carpeta = self.boveda / "Proyectos" / "Borrador"
        carpeta.mkdir()
        (carpeta / "Ficha.md").write_text("# Borrador\n", encoding="utf-8")
        self.assertEqual(config.descubrir(self.configuracion()), [])

    def test_un_fichero_suelto_entre_las_carpetas_de_fichas_no_rompe_nada(self):
        (self.boveda / "Proyectos" / "Sin título.md").write_text("nota suelta\n", encoding="utf-8")
        self.assertEqual(config.descubrir(self.configuracion()), [])

    def test_ordena_por_nombre_sin_distinguir_mayusculas(self):
        for nombre in ("beta", "Alfa", "Gamma"):
            (self.proyectos / nombre).mkdir()
        self.assertEqual([p.nombre for p in config.descubrir(self.configuracion())], ["Alfa", "beta", "Gamma"])


if __name__ == "__main__":
    unittest.main()
