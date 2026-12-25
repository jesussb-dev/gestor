import json
import os
import tempfile
import unittest
from pathlib import Path

from managents import sesiones

ID_A = "11111111-1111-4111-8111-111111111111"
ID_B = "22222222-2222-4222-8222-222222222222"


def asistente(momento, entrada, creada, leida, lateral=False, rama="main"):
    return {
        "type": "assistant",
        "isSidechain": lateral,
        "timestamp": momento,
        "gitBranch": rama,
        "message": {
            "role": "assistant",
            "usage": {
                "input_tokens": entrada,
                "cache_creation_input_tokens": creada,
                "cache_read_input_tokens": leida,
                "output_tokens": 50,
            },
        },
    }


def usuario(momento, texto):
    return {"type": "user", "isSidechain": False, "timestamp": momento, "message": {"role": "user", "content": texto}}


class CarpetaTemporal(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.carpeta = Path(tmp.name)

    def registro(self, identificador, entradas, relleno_delante=0):
        ruta = self.carpeta / f"{identificador}.jsonl"
        with open(ruta, "w", encoding="utf-8") as fichero:
            if relleno_delante:
                linea = json.dumps({"type": "api-request-blob", "message": "x" * 1000}) + "\n"
                for _ in range(relleno_delante // len(linea) + 1):
                    fichero.write(linea)
            for entrada in entradas:
                fichero.write(json.dumps(entrada, ensure_ascii=False) + "\n")
        return ruta


class CarpetaDeSesiones(unittest.TestCase):
    def test_cambia_por_guiones_todo_lo_que_no_es_letra_ni_numero(self):
        self.assertEqual(
            sesiones.carpeta_de_sesiones("/home/u/Mis Proyectos/a_b.c", Path("/base")),
            Path("/base/-home-u-Mis-Proyectos-a-b-c"),
        )


class LeerSesion(CarpetaTemporal):
    def test_saca_titulo_fecha_contexto_coste_y_rama(self):
        ruta = self.registro(
            ID_A,
            [
                usuario("2026-11-10T10:00:00.000Z", "hola"),
                {"type": "ai-title", "aiTitle": "Título antiguo", "sessionId": ID_A},
                asistente("2026-11-10T10:00:05.000Z", 10, 20, 30),
                {"type": "ai-title", "aiTitle": "Título de la IA", "sessionId": ID_A},
                asistente("2026-11-10T11:30:00.000Z", 100, 200, 300, rama="rama-nueva"),
                {"type": "cost-state", "totalCostUSD": 1.25, "sessionId": ID_A},
                {"type": "cost-state", "totalCostUSD": 4.5, "sessionId": ID_A},
            ],
        )
        sesion = sesiones.leer_sesion(ruta)
        self.assertEqual(sesion.id, ID_A)
        self.assertEqual(sesion.titulo, "Título de la IA")
        self.assertEqual(sesion.fecha, "2026-11-10T11:30:00.000Z")
        self.assertEqual(sesion.contexto, 600)
        self.assertEqual(sesion.coste, 4.5)
        self.assertEqual(sesion.rama, "rama-nueva")

    def test_el_titulo_puesto_a_mano_gana_al_de_la_ia(self):
        ruta = self.registro(
            ID_A,
            [
                {"type": "custom-title", "customTitle": "Puesto a mano", "sessionId": ID_A},
                asistente("2026-11-10T10:00:05.000Z", 1, 2, 3),
                {"type": "ai-title", "aiTitle": "Título de la IA", "sessionId": ID_A},
            ],
        )
        self.assertEqual(sesiones.leer_sesion(ruta).titulo, "Puesto a mano")

    def test_sin_titulo_usa_el_ultimo_mensaje_del_usuario(self):
        ruta = self.registro(
            ID_A,
            [
                asistente("2026-11-10T10:00:05.000Z", 1, 2, 3),
                {"type": "last-prompt", "lastPrompt": "Objetivo: añadir una cosa", "sessionId": ID_A},
            ],
        )
        self.assertEqual(sesiones.leer_sesion(ruta).titulo, "Objetivo: añadir una cosa")

    def test_el_contexto_no_cuenta_los_turnos_de_subagentes(self):
        ruta = self.registro(
            ID_A,
            [
                asistente("2026-11-10T10:00:00.000Z", 100, 200, 300),
                asistente("2026-11-10T10:05:00.000Z", 9000, 9000, 9000, lateral=True),
            ],
        )
        self.assertEqual(sesiones.leer_sesion(ruta).contexto, 600)

    def test_un_mensaje_sin_uso_no_borra_el_contexto_del_turno_anterior(self):
        # Claude Code añade mensajes «<synthetic>» con el uso a cero (p. ej. al interrumpir).
        ruta = self.registro(
            ID_A,
            [
                asistente("2026-11-10T10:00:00.000Z", 100, 200, 300),
                asistente("2026-11-10T10:05:00.000Z", 0, 0, 0),
            ],
        )
        self.assertEqual(sesiones.leer_sesion(ruta).contexto, 600)

    def test_lee_solo_el_final_de_un_registro_enorme(self):
        ruta = self.registro(
            ID_A,
            [
                asistente("2026-11-10T10:00:00.000Z", 1, 2, 3),
                {"type": "ai-title", "aiTitle": "Al final", "sessionId": ID_A},
            ],
            relleno_delante=3 * sesiones.VENTANA,
        )
        sesion = sesiones.leer_sesion(ruta)
        self.assertEqual((sesion.titulo, sesion.contexto), ("Al final", 6))

    def test_amplia_la_lectura_si_el_ultimo_turno_queda_lejos_del_final(self):
        relleno = [{"type": "api-request-blob", "message": "x" * 1000} for _ in range(2 * sesiones.VENTANA // 1000)]
        ruta = self.registro(
            ID_A,
            [asistente("2026-11-10T10:00:00.000Z", 1, 2, 3), *relleno, {"type": "ai-title", "aiTitle": "Lejos"}],
            relleno_delante=sesiones.VENTANA,
        )
        sesion = sesiones.leer_sesion(ruta)
        self.assertEqual((sesion.titulo, sesion.contexto), ("Lejos", 6))

    def test_un_registro_sin_turnos_no_da_error(self):
        ruta = self.registro(ID_A, [{"type": "mode", "mode": "normal", "sessionId": ID_A}])
        sesion = sesiones.leer_sesion(ruta)
        self.assertEqual((sesion.titulo, sesion.contexto, sesion.coste), ("", None, None))

    def test_una_linea_estropeada_no_impide_leer_las_demas(self):
        ruta = self.registro(ID_A, [asistente("2026-11-10T10:00:00.000Z", 1, 2, 3)])
        with open(ruta, "a", encoding="utf-8") as fichero:
            fichero.write('{"type": "ai-title", "aiTit\n')
        self.assertEqual(sesiones.leer_sesion(ruta).contexto, 6)


class Borrar(CarpetaTemporal):
    """Lo que Claude Code guarda de una conversación (visto con la 2.1.353): su `.jsonl`, una carpeta
    con su nombre (subagentes, resultados largos, título) y, fuera, `file-history/<id>` y `session-env/<id>`."""

    def montar(self, identificador):
        raiz = self.carpeta / "claude"
        carpeta = raiz / "projects" / "-repo"
        (carpeta / identificador / "subagents").mkdir(parents=True)
        (carpeta / f"{identificador}.jsonl").write_text("{}\n", encoding="utf-8")
        (carpeta / identificador / "subagents" / "a.jsonl").write_text("{}\n", encoding="utf-8")
        for aparte in ("file-history", "session-env"):
            (raiz / aparte / identificador).mkdir(parents=True)
            (raiz / aparte / identificador / "x").write_text("x", encoding="utf-8")
        return raiz, carpeta

    def test_borra_la_conversacion_sus_subagentes_y_lo_que_guarda_aparte(self):
        raiz, carpeta = self.montar(ID_A)
        self.assertTrue(sesiones.borrar(carpeta, ID_A, raiz))
        for resto in (carpeta / f"{ID_A}.jsonl", carpeta / ID_A, raiz / "file-history" / ID_A, raiz / "session-env" / ID_A):
            self.assertFalse(resto.exists(), resto)

    def test_no_toca_otras_conversaciones_ni_la_memoria_del_proyecto(self):
        raiz, carpeta = self.montar(ID_A)
        self.montar(ID_B)
        (carpeta / "memory").mkdir()
        sesiones.borrar(carpeta, ID_A, raiz)
        self.assertEqual(sorted(ruta.name for ruta in carpeta.iterdir()), sorted([ID_B, f"{ID_B}.jsonl", "memory"]))
        self.assertTrue((raiz / "file-history" / ID_B).is_dir())

    def test_si_no_esta_no_borra_nada(self):
        raiz, carpeta = self.montar(ID_A)
        (raiz / "file-history" / ID_B).mkdir()
        self.assertFalse(sesiones.borrar(carpeta, ID_B, raiz))
        self.assertTrue((raiz / "file-history" / ID_B).is_dir())

    def test_lo_que_no_es_el_identificador_de_una_sesion_no_borra_nada(self):
        raiz, carpeta = self.montar(ID_A)
        for malo in ("..", "*", f"../-repo/{ID_A}", "", None, ID_A + ".jsonl"):
            with self.subTest(malo=malo):
                with self.assertRaises(ValueError):
                    sesiones.borrar(carpeta, malo, raiz)
        self.assertTrue((carpeta / f"{ID_A}.jsonl").is_file())


class Listar(CarpetaTemporal):
    def test_ordena_de_la_mas_reciente_a_la_mas_antigua(self):
        self.registro(ID_A, [asistente("2026-11-01T10:00:00.000Z", 1, 2, 3)])
        self.registro(ID_B, [asistente("2026-11-09T10:00:00.000Z", 1, 2, 3)])
        self.assertEqual([s.id for s in sesiones.listar(self.carpeta)], [ID_B, ID_A])

    def test_ignora_lo_que_no_es_un_registro_de_sesion(self):
        self.registro(ID_A, [asistente("2026-11-01T10:00:00.000Z", 1, 2, 3)])
        (self.carpeta / ID_B).mkdir()
        (self.carpeta / "memory").mkdir()
        (self.carpeta / "notas.jsonl").write_text("{}\n", encoding="utf-8")
        self.assertEqual([s.id for s in sesiones.listar(self.carpeta)], [ID_A])

    def test_una_carpeta_que_no_existe_da_una_lista_vacia(self):
        self.assertEqual(sesiones.listar(self.carpeta / "no-existe"), [])

    def test_vuelve_a_leer_un_registro_que_ha_cambiado(self):
        ruta = self.registro(ID_A, [{"type": "ai-title", "aiTitle": "Antes"}])
        self.assertEqual(sesiones.listar(self.carpeta)[0].titulo, "Antes")
        with open(ruta, "a", encoding="utf-8") as fichero:
            fichero.write(json.dumps({"type": "ai-title", "aiTitle": "Después"}) + "\n")
        os.utime(ruta, (1_900_000_000, 1_900_000_000))
        self.assertEqual(sesiones.listar(self.carpeta)[0].titulo, "Después")


class Hilos(CarpetaTemporal):
    """Con `/clear` Claude Code abre otra sesión: para el panel sigue siendo el mismo hilo."""

    IDS = [f"{n}{n}{n}{n}{n}{n}{n}{n}-0000-4000-8000-000000000000" for n in range(1, 6)]

    def sesion(self, n, *vienen, coste=None):
        """La sesión `n`, del día `n`. `vienen`: pares (id, vía) de lo que apunta `derived-from`."""
        entradas = [{"type": "custom-title", "customTitle": f"Sesión {n}"}]
        if vienen:
            entradas.append({"type": "derived-from", "sessions": [{"id": quien, "via": via} for quien, via in vienen]})
        entradas.append(asistente(f"2026-12-0{n}T10:00:00.000Z", n, 0, 0))
        if coste is not None:
            entradas.append({"type": "cost-state", "totalCostUSD": coste})
        return self.registro(self.IDS[n - 1], entradas)

    def hilos(self):
        return {sesion.id: sesion.hilo for sesion in sesiones.listar(self.carpeta)}

    def test_las_enlazadas_por_clear_son_un_planeta_con_lo_de_la_ultima_y_el_coste_de_todas(self):
        uno, dos, tres, cuatro, _ = self.IDS
        self.sesion(1, coste=1.5)
        self.sesion(2, (uno, "clear"))
        self.sesion(3, (dos, "clear"), (uno, "clear"), coste=2)
        self.sesion(4, coste=4)
        self.assertEqual(self.hilos(), {uno: uno, dos: uno, tres: uno, cuatro: cuatro})
        suelta, hilo = sesiones.planetas(sesiones.listar(self.carpeta))
        self.assertEqual((suelta["id"], suelta["sesiones"], suelta["coste"]), (cuatro, 1, 4))
        self.assertEqual(hilo, {"id": uno, "sesion": tres, "titulo": "Sesión 3", "contexto": 3, "coste": 3.5, "sesiones": 3})

    def test_sin_coste_conocido_no_se_inventa_un_cero(self):
        self.sesion(1)
        self.assertIsNone(sesiones.planetas(sesiones.listar(self.carpeta))[0]["coste"])

    def test_compactar_o_reanudar_no_une_sesiones(self):
        uno, dos, tres, *_ = self.IDS
        self.sesion(1)
        self.sesion(2, (uno, "compact"))
        self.sesion(3, (uno, "resume"))
        self.assertEqual(self.hilos(), {uno: uno, dos: dos, tres: tres})

    def test_borrar_la_primera_no_cambia_el_hilo_y_borrar_una_de_en_medio_no_lo_parte_si_consta_la_anterior(self):
        uno, dos, tres, cuatro, _ = self.IDS
        self.sesion(3, (dos, "clear"), (uno, "clear"))
        self.assertEqual(self.hilos(), {tres: dos})
        self.sesion(1)
        self.assertEqual(self.hilos(), {uno: uno, tres: uno})

    def test_un_enlace_en_circulo_o_estropeado_no_rompe_la_lista(self):
        uno, dos, tres, cuatro, _ = self.IDS
        self.sesion(1, (dos, "clear"))
        self.sesion(2, (uno, "clear"))
        self.sesion(3, ("../fuera", "clear"))
        self.registro(cuatro, [{"type": "derived-from", "sessions": "nada"}, asistente("2026-12-04T10:00:00.000Z", 1, 0, 0)])
        hilos = self.hilos()
        self.assertEqual((hilos[tres], hilos[cuatro]), (tres, cuatro))
        self.assertEqual(len(hilos), 4)


if __name__ == "__main__":
    unittest.main()
