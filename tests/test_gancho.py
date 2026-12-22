import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from managents import gancho

SESION = "11111111-1111-4111-8111-111111111111"


def aviso(suceso, **mas):
    return {"hook_event_name": suceso, "session_id": SESION, "cwd": "/repo", **mas}


class Apunte(unittest.TestCase):
    def test_antes_de_leer_apunta_herramienta_ruta_e_identificador(self):
        linea = gancho.apunte(
            aviso("PreToolUse", tool_name="Read", tool_input={"file_path": "/repo/a.py"}, tool_use_id="t1"), 12.3456
        )
        self.assertEqual(
            linea, {"s": "antes", "t": 12.346, "sesion": SESION, "h": "Read", "id": "t1", "ruta": "/repo/a.py"}
        )

    def test_despues_no_copia_lo_que_devolvio_la_herramienta(self):
        linea = gancho.apunte(
            aviso(
                "PostToolUse",
                tool_name="Edit",
                tool_input={"file_path": "/repo/a.py", "old_string": "secreto", "new_string": "otro"},
                tool_response={"content": "el fichero entero"},
                tool_use_id="t2",
            ),
            1,
        )
        self.assertEqual(linea["s"], "despues")
        self.assertEqual(linea["ruta"], "/repo/a.py")
        self.assertNotIn("secreto", json.dumps(linea))
        self.assertNotIn("el fichero entero", json.dumps(linea))

    def test_una_herramienta_que_falla_se_apunta_como_fallo(self):
        linea = gancho.apunte(
            aviso("PostToolUseFailure", tool_name="Edit", tool_input={"file_path": "/repo/a.py"}, tool_use_id="t3"), 1
        )
        self.assertEqual(linea["s"], "fallo")
        self.assertEqual(linea["id"], "t3")

    def test_escribir_un_fichero_que_no_existia_lo_marca_como_nuevo(self):
        entrada = aviso("PreToolUse", tool_name="Write", tool_input={"file_path": "/repo/nuevo.py"}, tool_use_id="t4")
        self.assertIs(gancho.apunte(entrada, 1, existe=lambda ruta: False)["nuevo"], True)
        self.assertNotIn("nuevo", gancho.apunte(entrada, 1, existe=lambda ruta: True))

    def test_solo_escribir_marca_nuevo_y_solo_antes(self):
        no_existe = lambda ruta: False  # noqa: E731
        editar = aviso("PreToolUse", tool_name="Edit", tool_input={"file_path": "/repo/x.py"}, tool_use_id="t5")
        despues = aviso("PostToolUse", tool_name="Write", tool_input={"file_path": "/repo/x.py"}, tool_use_id="t5")
        self.assertNotIn("nuevo", gancho.apunte(editar, 1, existe=no_existe))
        self.assertNotIn("nuevo", gancho.apunte(despues, 1, existe=no_existe))

    def test_un_cuaderno_trae_su_ruta(self):
        linea = gancho.apunte(
            aviso("PreToolUse", tool_name="NotebookEdit", tool_input={"notebook_path": "/repo/c.ipynb"}, tool_use_id="t6"),
            1,
        )
        self.assertEqual(linea["ruta"], "/repo/c.ipynb")

    def test_una_skill_apunta_su_nombre(self):
        linea = gancho.apunte(
            aviso("PostToolUse", tool_name="Skill", tool_input={"skill": "superpowers:brainstorming"}, tool_use_id="t7"),
            1,
        )
        self.assertEqual(linea["skill"], "superpowers:brainstorming")
        self.assertNotIn("ruta", linea)

    def test_de_una_orden_con_barra_solo_se_guarda_el_nombre(self):
        linea = gancho.apunte(aviso("UserPromptSubmit", prompt="/bitacora y apunta mi contraseña 1234"), 1)
        self.assertEqual(linea, {"s": "peticion", "t": 1, "sesion": SESION, "orden": "bitacora"})

    def test_de_una_peticion_normal_no_se_guarda_nada_de_lo_escrito(self):
        linea = gancho.apunte(aviso("UserPromptSubmit", prompt="arregla /etc/hosts con mi clave"), 1)
        self.assertEqual(linea, {"s": "peticion", "t": 1, "sesion": SESION})

    def test_una_barra_suelta_no_es_una_orden(self):
        self.assertNotIn("orden", gancho.apunte(aviso("UserPromptSubmit", prompt="/"), 1))
        self.assertNotIn("orden", gancho.apunte(aviso("UserPromptSubmit", prompt="/ tmp"), 1))

    def test_el_nombre_de_la_orden_tiene_tope(self):
        linea = gancho.apunte(aviso("UserPromptSubmit", prompt="/" + "x" * 500), 1)
        self.assertEqual(len(linea["orden"]), gancho.ORDEN_MAXIMA)

    def test_el_inicio_dice_de_donde_viene_y_el_fin_cierra_el_turno(self):
        self.assertEqual(gancho.apunte(aviso("SessionStart", source="clear"), 1)["origen"], "clear")
        self.assertEqual(gancho.apunte(aviso("Stop", last_assistant_message="hecho"), 1), {"s": "fin", "t": 1, "sesion": SESION})

    def test_un_suceso_que_no_interesa_no_se_apunta(self):
        self.assertIsNone(gancho.apunte(aviso("Notification", message="hola"), 1))

    def test_una_entrada_de_herramienta_rara_no_rompe(self):
        linea = gancho.apunte(aviso("PreToolUse", tool_name="Read", tool_input="no es un objeto", tool_use_id="t8"), 1)
        self.assertIsNone(linea["ruta"])


class Programa(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.avisos = Path(tmp.name) / "avisos.jsonl"

    def test_anade_una_linea_por_aviso(self):
        for identificador in ("t1", "t2"):
            entrada = io.StringIO(
                json.dumps(aviso("PreToolUse", tool_name="Read", tool_input={"file_path": "/a"}, tool_use_id=identificador))
            )
            self.assertEqual(gancho.main([str(self.avisos)], entrada), 0)
        lineas = [json.loads(linea) for linea in self.avisos.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([linea["id"] for linea in lineas], ["t1", "t2"])

    def test_con_una_entrada_que_no_es_json_sale_con_cero_y_no_escribe(self):
        self.assertEqual(gancho.main([str(self.avisos)], io.StringIO("esto no es JSON")), 0)
        self.assertFalse(self.avisos.exists())

    def test_sin_fichero_donde_apuntar_sale_con_cero(self):
        self.assertEqual(gancho.main([], io.StringIO(json.dumps(aviso("Stop")))), 0)
        self.assertEqual(gancho.main(["/no/existe/avisos.jsonl"], io.StringIO(json.dumps(aviso("Stop")))), 0)

    def test_se_ejecuta_suelto_sin_el_paquete_y_sin_decir_nada(self):
        resultado = subprocess.run(
            [sys.executable, "-I", "-S", gancho.__file__, str(self.avisos)],
            input=json.dumps(aviso("Stop")),
            capture_output=True,
            text=True,
            cwd="/",
            timeout=20,
        )
        self.assertEqual((resultado.returncode, resultado.stdout, resultado.stderr), (0, "", ""))
        self.assertEqual(json.loads(self.avisos.read_text(encoding="utf-8"))["s"], "fin")


if __name__ == "__main__":
    unittest.main()
