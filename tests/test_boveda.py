import tempfile
import unittest
from pathlib import Path

from gestor import boveda

FICHA = """---
proyecto: Demo
resumen: Un proyecto: con dos puntos
ruta: /tmp/demo
estado: activo
---

# Demo

## Qué es

Una cosa de prueba.
"""

TAREAS = """# Tareas — Demo

<!-- Solo tareas abiertas, una línea por tarea:
     - [ ] ejemplo que no es una tarea -->

## Desarrollo

- [ ] Primera
- [x] Segunda, ya hecha
- [ ] Tercera #auto

## Producción

- [ ] Cuarta
"""

BITACORA = """# Bitácora — Demo

<!-- Una entrada por sesión, la más reciente arriba. -->

## 2026-11-12 · Segunda sesión

- Hecho: lo segundo
- Seguir por: `fichero.py`

## 2026-11-10 · Primera sesión

- Hecho: lo primero
"""

REGLAS = "# Reglas de uso de la bóveda\n\nBusca primero en la bóveda.\n"


class CarpetaTemporal(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.carpeta = Path(tmp.name)

    def escribir(self, nombre, texto):
        ruta = self.carpeta / nombre
        ruta.write_text(texto, encoding="utf-8")
        return ruta


class LeerCabecera(unittest.TestCase):
    def test_separa_los_campos_del_cuerpo(self):
        cabecera, cuerpo = boveda.leer_cabecera(FICHA)
        self.assertEqual(
            cabecera,
            {
                "proyecto": "Demo",
                "resumen": "Un proyecto: con dos puntos",
                "ruta": "/tmp/demo",
                "estado": "activo",
            },
        )
        self.assertTrue(cuerpo.startswith("# Demo\n"))
        self.assertNotIn("ruta:", cuerpo)

    def test_sin_cabecera_devuelve_el_texto_entero(self):
        cabecera, cuerpo = boveda.leer_cabecera("# Solo título\n")
        self.assertEqual(cabecera, {})
        self.assertEqual(cuerpo, "# Solo título\n")


class LeerTareas(unittest.TestCase):
    def test_lee_ambito_estado_y_linea_de_cada_tarea(self):
        tareas = boveda.leer_tareas(TAREAS)
        self.assertEqual(
            [(t.linea, t.ambito, t.texto, t.hecha, t.auto) for t in tareas],
            [
                (7, "Desarrollo", "Primera", False, False),
                (8, "Desarrollo", "Segunda, ya hecha", True, False),
                (9, "Desarrollo", "Tercera #auto", False, True),
                (13, "Producción", "Cuarta", False, False),
            ],
        )

    def test_una_tarea_que_el_agente_dejo_para_revisar_lo_dice_y_ya_no_es_para_el(self):
        (tarea,) = boveda.leer_tareas("- [ ] Tercera #revisar → rama `worktree-auto-tercera`\n")
        self.assertEqual((tarea.revisar, tarea.auto), (True, False))
        (otra,) = boveda.leer_tareas("- [ ] Revisar los #revisarlos pendientes #auto\n")
        self.assertEqual((otra.revisar, otra.auto), (False, True))

    def test_la_casilla_de_ejemplo_del_comentario_no_es_una_tarea(self):
        textos = [t.texto for t in boveda.leer_tareas(TAREAS)]
        self.assertNotIn("ejemplo que no es una tarea -->", textos)
        self.assertEqual(len(textos), 4)


class MarcarTarea(CarpetaTemporal):
    def test_marca_solo_la_linea_indicada(self):
        ruta = self.escribir("Tareas.md", TAREAS)
        boveda.marcar_tarea(ruta, 7, "Primera", True)
        self.assertEqual(
            ruta.read_text(encoding="utf-8"),
            TAREAS.replace("- [ ] Primera", "- [x] Primera"),
        )

    def test_desmarca_una_tarea_hecha(self):
        ruta = self.escribir("Tareas.md", TAREAS)
        boveda.marcar_tarea(ruta, 8, "Segunda, ya hecha", False)
        self.assertIn("- [ ] Segunda, ya hecha\n", ruta.read_text(encoding="utf-8"))

    def test_encuentra_la_tarea_por_su_texto_si_la_linea_se_ha_movido(self):
        movido = TAREAS.replace("## Desarrollo\n", "## Desarrollo\n\n- [ ] Nueva arriba\n")
        ruta = self.escribir("Tareas.md", movido)
        boveda.marcar_tarea(ruta, 7, "Primera", True)
        texto = ruta.read_text(encoding="utf-8")
        self.assertIn("- [x] Primera\n", texto)
        self.assertIn("- [ ] Nueva arriba\n", texto)

    def test_no_escribe_nada_si_la_tarea_ya_no_existe(self):
        ruta = self.escribir("Tareas.md", TAREAS)
        with self.assertRaises(boveda.TareaNoEncontrada):
            boveda.marcar_tarea(ruta, 7, "Una que borraron", True)
        self.assertEqual(ruta.read_text(encoding="utf-8"), TAREAS)


class ArchivarHechas(CarpetaTemporal):
    def test_mueve_las_hechas_al_principio_de_tareas_hechas_con_la_fecha(self):
        self.escribir("Tareas.md", TAREAS)
        hechas = self.escribir(
            "Tareas-hechas.md",
            "# Tareas hechas — Demo\n\n<!-- La más reciente arriba. -->\n\n- 2026-11-01 · Una antigua\n",
        )
        movidas = boveda.archivar_hechas(self.carpeta, "2026-11-12")
        self.assertEqual(movidas, 1)
        self.assertNotIn("Segunda, ya hecha", (self.carpeta / "Tareas.md").read_text(encoding="utf-8"))
        self.assertEqual(
            hechas.read_text(encoding="utf-8"),
            "# Tareas hechas — Demo\n\n<!-- La más reciente arriba. -->\n\n"
            "- 2026-11-12 · Segunda, ya hecha\n- 2026-11-01 · Una antigua\n",
        )

    def test_deja_intactas_las_tareas_abiertas(self):
        self.escribir("Tareas.md", TAREAS)
        boveda.archivar_hechas(self.carpeta, "2026-11-12")
        self.assertEqual(
            (self.carpeta / "Tareas.md").read_text(encoding="utf-8"),
            TAREAS.replace("- [x] Segunda, ya hecha\n", ""),
        )

    def test_sin_tareas_hechas_no_toca_ningun_fichero(self):
        abiertas = TAREAS.replace("- [x]", "- [ ]")
        self.escribir("Tareas.md", abiertas)
        self.assertEqual(boveda.archivar_hechas(self.carpeta, "2026-11-12"), 0)
        self.assertFalse((self.carpeta / "Tareas-hechas.md").exists())


class LeerBitacora(unittest.TestCase):
    def test_devuelve_las_entradas_en_el_orden_del_fichero(self):
        entradas = boveda.leer_bitacora(BITACORA)
        self.assertEqual(
            [(e.titulo, e.cuerpo) for e in entradas],
            [
                ("2026-11-12 · Segunda sesión", "- Hecho: lo segundo\n- Seguir por: `fichero.py`"),
                ("2026-11-10 · Primera sesión", "- Hecho: lo primero"),
            ],
        )

    def test_limita_el_numero_de_entradas(self):
        entradas = boveda.leer_bitacora(BITACORA, 1)
        self.assertEqual([e.titulo for e in entradas], ["2026-11-12 · Segunda sesión"])


class SeguirPor(unittest.TestCase):
    def test_saca_el_paso_siguiente_de_la_entrada(self):
        entrada = boveda.leer_bitacora(BITACORA, 1)[0]
        self.assertEqual(boveda.seguir_por(entrada.cuerpo), "`fichero.py`")

    def test_une_las_lineas_de_continuacion(self):
        cuerpo = "- Hecho: algo\n- Seguir por: fase 3, empezando por\n  `gestor/servicios.py` y sus pruebas.\n- Rama y commit: `main`"
        self.assertEqual(
            boveda.seguir_por(cuerpo), "fase 3, empezando por `gestor/servicios.py` y sus pruebas."
        )

    def test_una_entrada_sin_paso_siguiente_da_cadena_vacia(self):
        self.assertEqual(boveda.seguir_por("- Hecho: lo primero"), "")


class ConstruirResumen(CarpetaTemporal):
    def preparar(self, ficha=FICHA, tareas=TAREAS):
        self.escribir("Ficha.md", ficha)
        self.escribir("Tareas.md", tareas)
        self.escribir("Bitacora.md", BITACORA)

    def test_reune_ficha_tareas_abiertas_ultima_entrada_y_reglas(self):
        self.preparar()
        resumen = boveda.construir_resumen("Demo", self.carpeta, REGLAS)
        self.assertIn("Una cosa de prueba.", resumen)
        self.assertIn("- [ ] Primera", resumen)
        self.assertIn("lo segundo", resumen)
        self.assertIn("Busca primero en la bóveda.", resumen)

    def test_deja_fuera_las_tareas_hechas_y_las_entradas_antiguas(self):
        self.preparar()
        resumen = boveda.construir_resumen("Demo", self.carpeta, REGLAS)
        self.assertNotIn("Segunda, ya hecha", resumen)
        self.assertNotIn("lo primero", resumen)
        self.assertNotIn("ruta: /tmp/demo", resumen)

    def test_solo_entran_las_cinco_primeras_tareas_abiertas(self):
        muchas = "# Tareas\n\n## Desarrollo\n\n" + "".join(f"- [ ] Tarea {n}\n" for n in range(1, 8))
        self.preparar(tareas=muchas)
        resumen = boveda.construir_resumen("Demo", self.carpeta, REGLAS)
        self.assertIn("- [ ] Tarea 5\n", resumen)
        self.assertNotIn("Tarea 6", resumen)
        self.assertIn("5 de 7", resumen)

    def test_una_ficha_enorme_se_recorta_sin_pasar_del_tope(self):
        enorme = FICHA + "\n".join(f"Relleno número {n} de la ficha." for n in range(2000))
        self.preparar(ficha=enorme)
        resumen = boveda.construir_resumen("Demo", self.carpeta, REGLAS, tope=3000)
        self.assertLessEqual(len(resumen), 3000)
        self.assertIn("- [ ] Primera", resumen)
        self.assertIn("Busca primero en la bóveda.", resumen)
        self.assertIn(str(self.carpeta / "Ficha.md"), resumen)

    def test_un_proyecto_sin_tareas_ni_bitacora_tambien_tiene_resumen(self):
        self.escribir("Ficha.md", FICHA)
        resumen = boveda.construir_resumen("Demo", self.carpeta, REGLAS)
        self.assertIn("Una cosa de prueba.", resumen)
        self.assertIn("Busca primero en la bóveda.", resumen)


if __name__ == "__main__":
    unittest.main()


class Lecciones(CarpetaTemporal):
    def preparar(self, herramientas="[java-maven, postgresql]", **lecciones):
        self.raiz = self.carpeta / "raiz"
        (self.raiz / "Agente" / "Lecciones").mkdir(parents=True, exist_ok=True)
        (self.raiz / "Agente" / "Reglas.md").write_text("Reglas de la bóveda.\n", encoding="utf-8")
        for nombre, texto in lecciones.items():
            (self.raiz / "Agente" / "Lecciones" / f"{nombre}.md").write_text(texto, encoding="utf-8")
        cabecera = f"herramientas: {herramientas}\n" if herramientas else ""
        self.escribir("Ficha.md", f"---\nproyecto: Demo\n{cabecera}---\n\n# Demo\n")

    def test_la_ficha_declara_sus_herramientas(self):
        self.assertEqual(boveda.herramientas_de("---\nherramientas: [Java-Maven, 'postgresql']\n---\n"), ["java-maven", "postgresql"])
        self.assertEqual(boveda.herramientas_de("---\nproyecto: X\n---\n"), [])
        self.assertEqual(boveda.herramientas_de("sin cabecera"), [])

    def test_carga_proceso_y_solo_las_herramientas_declaradas(self):
        self.preparar(
            Proceso="# Proceso\n<!-- - comentario -->\n- Ver fallar la prueba.\n",
            **{"Java-Maven": "# Java\n- Contar en el XML.\n", "PostgreSQL": "- Usar has_any_column_privilege.\n", "Angular": "- Cosa de Angular.\n"},
        )
        texto = boveda.lecciones_de(self.raiz, self.carpeta)
        for esperado in ("Ver fallar la prueba.", "Contar en el XML.", "has_any_column_privilege"):
            self.assertIn(esperado, texto)
        self.assertNotIn("Angular", texto)
        self.assertNotIn("comentario", texto)

    def test_sin_herramientas_declaradas_solo_va_proceso(self):
        self.preparar(herramientas="", Proceso="- Una.\n", **{"Java-Maven": "- Otra.\n"})
        texto = boveda.lecciones_de(self.raiz, self.carpeta)
        self.assertIn("Una.", texto)
        self.assertNotIn("Otra.", texto)

    def test_lo_que_no_cabe_se_dice_con_su_fichero(self):
        self.preparar(Proceso="- " + "a" * 100 + "\n", **{"Java-Maven": "- " + "b" * 300 + "\n"})
        texto = boveda.lecciones_de(self.raiz, self.carpeta, tope=200)
        self.assertIn("aaaa", texto)
        self.assertNotIn("bbbb", texto)
        self.assertIn("Java-Maven.md", texto)

    def test_sin_carpeta_de_lecciones_no_hay_nada(self):
        self.preparar()
        (self.raiz / "Agente" / "Lecciones").rmdir()
        self.assertEqual(boveda.lecciones_de(self.raiz, self.carpeta), "")

    def test_solo_va_la_regla_y_el_porque_se_queda_en_el_fichero(self):
        self.preparar(Proceso="- 2026-01-01 · Hacer X — porque Y (en Demo, caso).\n")
        texto = boveda.lecciones_de(self.raiz, self.carpeta)
        self.assertIn("Hacer X", texto)
        self.assertNotIn("porque Y", texto)

    def test_el_resumen_lleva_las_lecciones_detras_sin_restar_sitio_a_la_ficha(self):
        self.preparar(Proceso="- Una.\n")
        self.escribir("Tareas.md", TAREAS)
        self.escribir("Bitacora.md", BITACORA)
        lecciones = boveda.lecciones_de(self.raiz, self.carpeta)
        sin = boveda.construir_resumen("Demo", self.carpeta, REGLAS, tope=3000)
        con = boveda.construir_resumen("Demo", self.carpeta, REGLAS, tope=3000, lecciones=lecciones)
        self.assertTrue(con.startswith(sin.rstrip("\n")))
        self.assertTrue(con.endswith(lecciones))
