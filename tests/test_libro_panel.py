"""El panel vuelca el coste de las sesiones al libro."""

import json

from gestor import sesiones
from tests.test_servidor import ID, ConServidor


class ElPanelAlimentaElLibro(ConServidor):
    def registro(self):
        return sesiones.carpeta_de_sesiones(self.repo, self.configuracion.sesiones) / f"{ID}.jsonl"

    def con_coste(self, dolares):
        with self.registro().open("a", encoding="utf-8") as fichero:
            fichero.write(json.dumps({"type": "cost-state", "totalCostUSD": dolares}) + "\n")

    def test_listar_proyectos_anota_el_coste_en_el_libro(self):
        self.con_coste(2.5)
        self.panel.proyectos()
        self.assertEqual(self.panel.libro.totales()["Demo"]["coste"], 2.5)

    def test_abrir_un_proyecto_tambien_lo_anota(self):
        self.con_coste(1.25)
        self.panel.proyecto("Demo")
        self.assertEqual(self.panel.libro.totales()["Demo"]["coste"], 1.25)

    def test_el_coste_sigue_en_el_libro_al_borrar_la_sesion(self):
        self.con_coste(2.5)
        self.panel.proyectos()
        self.registro().unlink()
        self.panel.proyectos()
        self.assertEqual(self.panel.libro.totales()["Demo"]["coste"], 2.5)

    def test_volcar_todo_importa_lo_que_hay_al_arrancar(self):
        self.con_coste(4.0)
        self.panel.volcar_todo()
        self.assertEqual(self.panel.libro.totales()["Demo"]["coste"], 4.0)

    def test_una_sesion_sin_coste_no_se_anota(self):
        self.panel.proyectos()
        self.assertNotIn("Demo", self.panel.libro.totales())

    def test_si_el_libro_no_se_puede_escribir_el_panel_sigue(self):
        self.con_coste(2.5)
        bloqueo = self.configuracion.datos
        bloqueo.write_text("esto es un fichero, no una carpeta", encoding="utf-8")
        self.panel.libro = type(self.panel.libro)(bloqueo / "libro.jsonl")
        self.assertEqual(len(self.panel.proyectos()["proyectos"]), 2)
        self.panel.volcar_todo()
        self.assertEqual(self.panel.proyecto("Demo")["nombre"], "Demo")
