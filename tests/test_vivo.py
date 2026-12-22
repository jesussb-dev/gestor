import json
import shlex
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from managents import sesiones, vivo

SESION = "11111111-1111-4111-8111-111111111111"
OTRA = "22222222-2222-4222-8222-222222222222"


def antes(herramienta, ruta, identificador, t, **mas):
    return {"s": "antes", "t": t, "sesion": SESION, "h": herramienta, "id": identificador, "ruta": ruta, **mas}


def despues(herramienta, ruta, identificador, t):
    return {"s": "despues", "t": t, "sesion": SESION, "h": herramienta, "id": identificador, "ruta": ruta}


def skill(nombre, t, suceso="despues"):
    return {"s": suceso, "t": t, "sesion": SESION, "h": "Skill", "id": f"s{t}", "skill": nombre}


def turno(contexto, **mas):
    return {
        "type": "assistant",
        "isSidechain": False,
        "gitBranch": "main",
        "message": {"model": "claude-opus-5-5", "usage": {"input_tokens": 200, "cache_read_input_tokens": contexto - 200}},
        **mas,
    }


PETICION = {"type": "user", "message": {"role": "user", "content": "haz algo"}}
RESULTADO = {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "content": "ok"}]}}


def lista_de_skills(nombres, inicial=True):
    return {"type": "attachment", "attachment": {"type": "skill_listing", "names": nombres, "isInitial": inicial}}


def escribir(ruta, entradas, modo="w"):
    with open(ruta, modo, encoding="utf-8") as fichero:
        for entrada in entradas:
            fichero.write(json.dumps(entrada, ensure_ascii=False) + "\n")


class Ajustes(unittest.TestCase):
    def test_cada_gancho_ejecuta_el_gancho_de_managents_con_el_fichero_de_avisos(self):
        ajustes = vivo.ajustes(Path("/cache/vivo/a b.jsonl"), python="/usr/bin/python3")
        self.assertEqual(
            set(ajustes["hooks"]),
            {"SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure", "Stop"},
        )
        for grupos in ajustes["hooks"].values():
            (grupo,) = grupos
            (gancho,) = grupo["hooks"]
            self.assertEqual(gancho["type"], "command")
            self.assertEqual(
                shlex.split(gancho["command"]),
                ["/usr/bin/python3", "-I", "-S", str(vivo.GANCHO), "/cache/vivo/a b.jsonl"],
            )

    def test_solo_las_herramientas_de_ficheros_y_las_skills_lanzan_el_gancho(self):
        ajustes = vivo.ajustes(Path("/x.jsonl"))
        for suceso in ("PreToolUse", "PostToolUse", "PostToolUseFailure"):
            self.assertEqual(ajustes["hooks"][suceso][0]["matcher"], "Read|Edit|Write|NotebookEdit|Skill")
        for suceso in ("SessionStart", "UserPromptSubmit", "Stop"):
            self.assertNotIn("matcher", ajustes["hooks"][suceso][0])

    def test_preparar_escribe_los_ajustes_y_deja_listo_el_fichero_de_avisos(self):
        with tempfile.TemporaryDirectory() as tmp:
            ajustes, avisos = vivo.preparar(Path(tmp) / "cache")
            otros, otros_avisos = vivo.preparar(Path(tmp) / "cache")
            self.assertEqual(avisos.read_text(encoding="utf-8"), "")
            orden = json.loads(ajustes.read_text(encoding="utf-8"))["hooks"]["Stop"][0]["hooks"][0]["command"]
            self.assertEqual(shlex.split(orden)[-1], str(avisos))
            self.assertNotEqual((ajustes, avisos), (otros, otros_avisos))
            self.assertEqual(ajustes.parent, Path(tmp) / "cache" / "vivo")

    def test_los_ajustes_llevan_la_linea_de_estado(self):
        ajustes = vivo.ajustes(
            Path("/x.jsonl"), python="/usr/bin/python3", linea=Path("/l.py"), cuota=Path("/c/q.json")
        )
        self.assertEqual(ajustes["statusLine"]["type"], "command")
        self.assertEqual(
            shlex.split(ajustes["statusLine"]["command"]), ["/usr/bin/python3", "-I", "-S", "/l.py", "/c/q.json", "5 h {uso} % usado"]
        )

    def test_sin_linea_los_ajustes_son_los_de_antes(self):
        self.assertNotIn("statusLine", vivo.ajustes(Path("/x.jsonl")))

    def test_preparar_lleva_la_linea_de_estado_con_el_fichero_de_cuota_de_claude(self):
        with tempfile.TemporaryDirectory() as tmp:
            ajustes, _ = vivo.preparar(Path(tmp) / "cache")
            orden = json.loads(ajustes.read_text(encoding="utf-8"))["statusLine"]["command"]
            partes = shlex.split(orden)
            self.assertEqual(partes[-3], str(vivo.LINEA_DE_ESTADO))
            self.assertEqual(partes[-2], str(Path(tmp) / "cache" / "cuota" / "claude-code.json"))

    def test_el_gancho_de_los_ajustes_funciona_de_verdad(self):
        with tempfile.TemporaryDirectory() as tmp:
            ajustes, avisos = vivo.preparar(tmp)
            orden = json.loads(ajustes.read_text(encoding="utf-8"))["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
            aviso = {
                "hook_event_name": "PreToolUse",
                "session_id": SESION,
                "tool_name": "Read",
                "tool_input": {"file_path": "/repo/a.py"},
                "tool_use_id": "t1",
            }
            subprocess.run(orden, shell=True, input=json.dumps(aviso), text=True, check=True, timeout=20)
            (linea,) = avisos.read_text(encoding="utf-8").splitlines()
            self.assertEqual(json.loads(linea)["ruta"], "/repo/a.py")


class Nombres(unittest.TestCase):
    def test_el_modelo_se_dice_como_lo_dice_la_gente(self):
        self.assertEqual(vivo.nombre_de_modelo("claude-opus-5-5"), "Opus 5.5")
        self.assertEqual(vivo.nombre_de_modelo("claude-sonnet-4-5-20250929"), "Sonnet 4.5")
        self.assertEqual(vivo.nombre_de_modelo("claude-fable-5-2[1m]"), "Fable 5.2")
        self.assertEqual(vivo.nombre_de_modelo("claude-3-5-haiku-20241022"), "Haiku 3.5")
        self.assertEqual(vivo.nombre_de_modelo(None), "")

    def test_la_rama_sale_de_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            self.assertEqual(vivo.rama_de(repo), "")
            (repo / ".git").mkdir()
            (repo / ".git" / "HEAD").write_text("ref: refs/heads/fase-6-en-vivo\n", encoding="utf-8")
            self.assertEqual(vivo.rama_de(repo), "fase-6-en-vivo")
            (repo / ".git" / "HEAD").write_text("0123456789abcdef0123456789abcdef01234567\n", encoding="utf-8")
            self.assertEqual(vivo.rama_de(repo), "01234567")

    def test_la_rama_de_un_worktree(self):
        with tempfile.TemporaryDirectory() as tmp:
            principal = Path(tmp) / "repo" / ".git" / "worktrees" / "auto"
            principal.mkdir(parents=True)
            (principal / "HEAD").write_text("ref: refs/heads/worktree-auto\n", encoding="utf-8")
            arbol = Path(tmp) / "arbol"
            arbol.mkdir()
            (arbol / ".git").write_text(f"gitdir: {principal}\n", encoding="utf-8")
            self.assertEqual(vivo.rama_de(arbol), "worktree-auto")


class Archivos(unittest.TestCase):
    def setUp(self):
        self.seguimiento = vivo.Seguimiento("/repo")

    def apuntar(self, *apuntes):
        for apunte in apuntes:
            self.seguimiento.apuntar(apunte)

    def uno(self, ahora=1000):
        (archivo,) = self.seguimiento.archivos(ahora)
        return archivo

    def test_un_archivo_leido(self):
        self.apuntar(antes("Read", "/repo/managents/a.py", "t1", 10), despues("Read", "/repo/managents/a.py", "t1", 10.01))
        self.assertEqual(
            self.uno(),
            {"ruta": "managents/a.py", "estado": "leido", "veces": 1, "ultimo": 10.01, "ahora": False, "accion": "leyendo"},
        )

    def test_editado_gana_a_leido_y_cuenta_las_ediciones(self):
        self.apuntar(
            antes("Read", "/repo/a.py", "t1", 10), despues("Read", "/repo/a.py", "t1", 10),
            antes("Edit", "/repo/a.py", "t2", 20), despues("Edit", "/repo/a.py", "t2", 20),
            antes("Edit", "/repo/a.py", "t3", 30), despues("Edit", "/repo/a.py", "t3", 30),
            antes("Read", "/repo/a.py", "t4", 40), despues("Read", "/repo/a.py", "t4", 40),
        )
        archivo = self.uno()
        self.assertEqual((archivo["estado"], archivo["veces"], archivo["ultimo"]), ("editado", 2, 40))

    def test_un_fichero_que_no_existia_queda_como_creado(self):
        self.apuntar(antes("Write", "/repo/nuevo.py", "t1", 10, nuevo=True), despues("Write", "/repo/nuevo.py", "t1", 11))
        self.assertEqual(self.uno()["estado"], "creado")
        self.apuntar(antes("Edit", "/repo/nuevo.py", "t2", 12), despues("Edit", "/repo/nuevo.py", "t2", 12))
        archivo = self.uno()
        self.assertEqual((archivo["estado"], archivo["veces"]), ("creado", 2))

    def test_sobrescribir_uno_que_existia_es_editarlo(self):
        self.apuntar(antes("Write", "/repo/a.py", "t1", 10), despues("Write", "/repo/a.py", "t1", 11))
        self.assertEqual(self.uno()["estado"], "editado")

    def test_mientras_la_herramienta_no_acaba_se_esta_tocando_ahora(self):
        self.apuntar(antes("Write", "/repo/a.py", "t1", 10, nuevo=True))
        archivo = self.uno(ahora=500)
        self.assertEqual((archivo["ahora"], archivo["accion"], archivo["estado"]), (True, "escribiendo", "editado"))
        self.apuntar(despues("Write", "/repo/a.py", "t1", 12))
        self.assertIs(self.uno(ahora=500)["ahora"], False)

    def test_una_lectura_de_milisegundos_sigue_ahora_un_momento(self):
        self.apuntar(antes("Read", "/repo/a.py", "t1", 10), despues("Read", "/repo/a.py", "t1", 10.01))
        self.assertIs(self.uno(ahora=10.5)["ahora"], True)
        self.assertIs(self.uno(ahora=10.01 + vivo.MINIMO_AHORA)["ahora"], False)

    def test_dos_herramientas_a_la_vez_sobre_el_mismo_archivo(self):
        self.apuntar(antes("Read", "/repo/a.py", "t1", 10), antes("Read", "/repo/a.py", "t2", 10))
        self.apuntar(despues("Read", "/repo/a.py", "t1", 11))
        self.assertIs(self.uno(ahora=500)["ahora"], True)
        self.apuntar(despues("Read", "/repo/a.py", "t2", 12))
        archivo = self.uno(ahora=500)
        self.assertEqual((archivo["ahora"], archivo["veces"]), (False, 2))

    def test_lo_que_solo_se_intento_no_cuenta_como_tocado(self):
        self.apuntar(antes("Edit", "/repo/a.py", "t1", 10))
        self.assertEqual(len(self.seguimiento.archivos(500)), 1)
        self.apuntar({"s": "fin", "t": 20, "sesion": SESION})
        self.assertEqual(self.seguimiento.archivos(500), [])

    def test_una_herramienta_que_falla_no_cuenta(self):
        fallo = {**despues("Edit", "/repo/a.py", "t1", 11), "s": "fallo"}
        self.apuntar(antes("Edit", "/repo/a.py", "t1", 10), fallo)
        self.assertEqual(self.seguimiento.archivos(500), [])

    def test_el_fin_del_turno_apaga_lo_que_no_aviso_de_su_final(self):
        self.apuntar(
            antes("Read", "/repo/a.py", "t1", 10), despues("Read", "/repo/a.py", "t1", 10),
            antes("Edit", "/repo/a.py", "t2", 20),
            {"s": "fin", "t": 30, "sesion": SESION},
        )
        archivo = self.uno(ahora=500)
        self.assertEqual((archivo["ahora"], archivo["estado"]), (False, "leido"))

    def test_primero_lo_que_se_toca_ahora_y_luego_por_ultimo_toque(self):
        self.apuntar(
            antes("Read", "/repo/viejo.py", "t1", 10), despues("Read", "/repo/viejo.py", "t1", 10),
            antes("Read", "/repo/reciente.py", "t2", 50), despues("Read", "/repo/reciente.py", "t2", 50),
            antes("Edit", "/repo/en-marcha.py", "t3", 30),
        )
        self.assertEqual(
            [archivo["ruta"] for archivo in self.seguimiento.archivos(500)], ["en-marcha.py", "reciente.py", "viejo.py"]
        )

    def test_las_rutas_de_fuera_del_proyecto_se_dicen_desde_la_carpeta_personal_o_enteras(self):
        casa = str(Path.home() / "Boveda" / "Inicio.md")
        self.apuntar(
            antes("Read", casa, "t1", 10), despues("Read", casa, "t1", 10),
            antes("Read", "/etc/hosts", "t2", 20), despues("Read", "/etc/hosts", "t2", 20),
        )
        self.assertEqual([archivo["ruta"] for archivo in self.seguimiento.archivos(500)], ["/etc/hosts", "~/Boveda/Inicio.md"])

    def test_las_herramientas_que_no_son_de_ficheros_no_cuentan(self):
        self.apuntar(antes("Bash", "/repo/a.py", "t1", 10), despues("Grep", "/repo/a.py", "t1", 10))
        self.apuntar(antes("Read", None, "t2", 10), antes("Read", "", "t3", 10))
        self.assertEqual(self.seguimiento.archivos(500), [])

    def test_sabe_que_sesion_avisa_y_si_hay_un_turno_en_marcha(self):
        self.assertIsNone(self.seguimiento.sesion)
        self.apuntar({"s": "peticion", "t": 1, "sesion": SESION})
        self.assertEqual((self.seguimiento.sesion, self.seguimiento.trabajando), (SESION, True))
        self.apuntar({"s": "fin", "t": 2, "sesion": "no-es-un-identificador"})
        self.assertEqual((self.seguimiento.sesion, self.seguimiento.trabajando), (SESION, False))

    def test_una_conversacion_nueva_empieza_sin_nada_tocado(self):
        self.apuntar(
            antes("Read", "/repo/a.py", "t1", 10), despues("Read", "/repo/a.py", "t1", 10), skill("bitacora", 11),
            {"s": "inicio", "t": 20, "sesion": OTRA, "origen": "clear"},
        )
        self.assertEqual((self.seguimiento.archivos(500), self.seguimiento.skills()), ([], []))
        self.assertEqual(self.seguimiento.sesion, OTRA)

    def test_reanudar_o_compactar_no_borra_lo_tocado(self):
        self.apuntar(antes("Read", "/repo/a.py", "t1", 10), despues("Read", "/repo/a.py", "t1", 10))
        self.apuntar({"s": "inicio", "t": 20, "sesion": SESION, "origen": "compact"})
        self.assertEqual(len(self.seguimiento.archivos(500)), 1)


class Skills(unittest.TestCase):
    def setUp(self):
        self.seguimiento = vivo.Seguimiento("/repo")

    def test_una_skill_usada_con_la_herramienta(self):
        self.seguimiento.apuntar(skill("superpowers:brainstorming", 10, "antes"))
        self.assertEqual(self.seguimiento.skills(), [])
        self.seguimiento.apuntar(skill("superpowers:brainstorming", 10))
        self.assertEqual(
            self.seguimiento.skills(), [{"nombre": "superpowers:brainstorming", "veces": 1, "ultimo": 10, "ahora": True}]
        )

    def test_la_del_turno_es_la_ultima_y_se_apaga_al_acabar(self):
        for apunte in (skill("frontend-design", 10), skill("bitacora", 20), skill("frontend-design", 30)):
            self.seguimiento.apuntar(apunte)
        self.assertEqual(
            [(s["nombre"], s["veces"], s["ahora"]) for s in self.seguimiento.skills()],
            [("frontend-design", 2, True), ("bitacora", 1, False)],
        )
        self.seguimiento.apuntar({"s": "fin", "t": 40, "sesion": SESION})
        self.assertEqual([s["ahora"] for s in self.seguimiento.skills()], [False, False])

    def test_una_orden_con_barra_cuenta_si_es_una_skill_cargada(self):
        self.seguimiento.apuntar({"s": "peticion", "t": 10, "sesion": SESION, "orden": "bitacora"})
        self.seguimiento.apuntar({"s": "peticion", "t": 20, "sesion": SESION, "orden": "clear"})
        self.assertEqual(self.seguimiento.skills(), [])
        self.assertEqual(
            self.seguimiento.skills(["bitacora", "code-review"]),
            [{"nombre": "bitacora", "veces": 1, "ultimo": 10, "ahora": False}],
        )

    def test_la_orden_y_la_herramienta_se_suman(self):
        self.seguimiento.apuntar({"s": "peticion", "t": 10, "sesion": SESION, "orden": "bitacora"})
        self.seguimiento.apuntar(skill("bitacora", 30))
        (usada,) = self.seguimiento.skills(["bitacora"])
        self.assertEqual((usada["veces"], usada["ultimo"]), (2, 30))
        self.assertEqual(len(self.seguimiento.skills(["bitacora"])), 1)  # pedir el resumen no acumula


class LaTranscripcion(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ruta = Path(tmp.name) / f"{SESION}.jsonl"
        self.transcripcion = vivo.Transcripcion(self.ruta)

    def test_sin_fichero_no_se_sabe_nada(self):
        self.transcripcion.leer()
        t = self.transcripcion
        self.assertEqual((t.contexto, t.aumento, t.modelo, t.cargadas), (None, None, "", []))

    def test_el_contexto_es_el_del_ultimo_turno_como_en_la_lista_de_sesiones(self):
        escribir(self.ruta, [PETICION, turno(60_000), RESULTADO, turno(84_200)])
        self.transcripcion.leer()
        self.assertEqual(self.transcripcion.contexto, 84_200)
        self.assertEqual(self.transcripcion.contexto, sesiones.leer_sesion(self.ruta).contexto)
        self.assertEqual((self.transcripcion.modelo, self.transcripcion.rama), ("Opus 5.5", "main"))

    def test_el_aumento_es_lo_que_crece_desde_que_la_persona_escribio(self):
        escribir(self.ruta, [PETICION, turno(60_000), RESULTADO, turno(82_100), PETICION, turno(83_000), RESULTADO, turno(84_200)])
        self.transcripcion.leer()
        self.assertEqual(self.transcripcion.aumento, 2_100)

    def test_en_el_primer_turno_no_hay_aumento_que_decir(self):
        escribir(self.ruta, [PETICION, turno(60_000)])
        self.transcripcion.leer()
        self.assertEqual((self.transcripcion.contexto, self.transcripcion.aumento), (60_000, None))

    def test_si_el_contexto_baja_tras_compactar_no_se_dice_aumento(self):
        escribir(self.ruta, [PETICION, turno(180_000), PETICION, turno(40_000)])
        self.transcripcion.leer()
        self.assertIsNone(self.transcripcion.aumento)

    def test_los_subagentes_no_cuentan(self):
        escribir(self.ruta, [PETICION, turno(60_000), turno(5_000, isSidechain=True)])
        self.transcripcion.leer()
        self.assertEqual(self.transcripcion.contexto, 60_000)

    def test_las_skills_cargadas_salen_de_la_lista_y_de_lo_que_se_anade_despues(self):
        escribir(
            self.ruta,
            [lista_de_skills(["bitacora", "code-review"]), lista_de_skills(["nueva", "bitacora"], inicial=False)],
        )
        self.transcripcion.leer()
        self.assertEqual(self.transcripcion.cargadas, ["bitacora", "code-review", "nueva"])

    def test_una_lista_inicial_nueva_sustituye_a_la_anterior(self):
        escribir(self.ruta, [lista_de_skills(["a", "b", "c"]), lista_de_skills(["a", "d"])])
        self.transcripcion.leer()
        self.assertEqual(self.transcripcion.cargadas, ["a", "d"])

    def test_el_modelo_sale_de_su_aviso_y_cambia_si_la_persona_lo_cambia(self):
        aviso = {"type": "attachment", "attachment": {"type": "model", "identity": {"modelId": "claude-fable-5-2", "marketingName": "Fable 5.2"}}}
        escribir(self.ruta, [aviso])
        self.transcripcion.leer()
        self.assertEqual(self.transcripcion.modelo, "Fable 5.2")
        escribir(self.ruta, [PETICION, turno(60_000)], "a")
        self.transcripcion.leer()
        self.assertEqual(self.transcripcion.modelo, "Opus 5.5")

    def test_un_turno_sin_modelo_de_verdad_no_cambia_el_modelo(self):
        sintetico = turno(60_000)
        sintetico["message"]["model"] = "<synthetic>"
        escribir(self.ruta, [turno(50_000), sintetico])
        self.transcripcion.leer()
        self.assertEqual(self.transcripcion.modelo, "Opus 5.5")

    def test_lee_solo_lo_nuevo_y_espera_a_que_la_linea_este_entera(self):
        escribir(self.ruta, [PETICION, turno(60_000)])
        self.transcripcion.leer()
        with open(self.ruta, "a", encoding="utf-8") as fichero:
            mitad = json.dumps(turno(70_000))
            fichero.write(mitad[:40])
            fichero.flush()
            self.transcripcion.leer()
            self.assertEqual(self.transcripcion.contexto, 60_000)
            fichero.write(mitad[40:] + "\n")
        self.transcripcion.leer()
        self.assertEqual((self.transcripcion.contexto, self.transcripcion.aumento), (70_000, None))

    def test_de_una_transcripcion_enorme_lee_el_principio_y_el_final(self):
        relleno = {"type": "user", "isMeta": True, "message": {"content": "x" * 4000}}
        escribir(self.ruta, [lista_de_skills(["bitacora", "code-review"]), PETICION, turno(999_000)])
        escribir(self.ruta, [relleno] * 400, "a")  # 1,6 MB que no hace falta leer
        escribir(self.ruta, [PETICION, turno(60_000), RESULTADO, turno(84_200)], "a")
        self.assertGreater(self.ruta.stat().st_size, vivo.CABEZA + sesiones.VENTANA)
        self.transcripcion.leer()
        t = self.transcripcion
        self.assertEqual((t.contexto, t.aumento, t.cargadas), (84_200, None, ["bitacora", "code-review"]))
        escribir(self.ruta, [PETICION, turno(90_000)], "a")
        self.transcripcion.leer()
        self.assertEqual((t.contexto, t.aumento), (90_000, 5_800))

    def test_las_lineas_rotas_se_saltan(self):
        self.ruta.write_text("esto no es JSON\n[1, 2]\n" + json.dumps(turno(60_000)) + "\n", encoding="utf-8")
        self.transcripcion.leer()
        self.assertEqual(self.transcripcion.contexto, 60_000)


class SinTranscripcion(unittest.TestCase):
    """OpenCode no deja transcripción de Claude: el contexto y el modelo llegan en los propios avisos."""

    def test_el_uso_trae_contexto_y_modelo_y_el_aumento_cuenta_desde_la_peticion(self):
        seguimiento = vivo.Seguimiento("/p")
        seguimiento.apuntar({"s": "peticion", "t": 1})
        self.assertIsNone(seguimiento.aumento)
        seguimiento.apuntar({"s": "uso", "t": 2, "contexto": 8000, "modelo": "m"})
        seguimiento.apuntar({"s": "fin", "t": 3})
        seguimiento.apuntar({"s": "peticion", "t": 4})
        seguimiento.apuntar({"s": "uso", "t": 5, "contexto": 9500, "modelo": "m"})
        self.assertEqual((seguimiento.contexto, seguimiento.modelo, seguimiento.aumento), (9500, "m", 1500))

    def test_un_uso_sin_numero_no_borra_lo_sabido(self):
        seguimiento = vivo.Seguimiento("/p")
        seguimiento.apuntar({"s": "uso", "contexto": 800, "modelo": "m"})
        seguimiento.apuntar({"s": "uso", "contexto": 0})
        seguimiento.apuntar({"s": "uso", "contexto": "mucho", "modelo": 3})
        self.assertEqual((seguimiento.contexto, seguimiento.modelo), (800, "m"))

    def test_el_vigia_sin_transcripciones_publica_lo_que_cuentan_los_avisos(self):
        with tempfile.TemporaryDirectory() as carpeta:
            avisos = vivo.preparar_avisos(Path(carpeta))
            escribir(avisos, [{"s": "uso", "t": 1, "contexto": 700, "modelo": "m"}], "a")
            publicados = []
            vigia = vivo.Vigia(lambda i, r: publicados.append(r) or True, reloj=lambda: 10.0, pausa=0)
            vigia.seguir("T", avisos, carpeta, None, aviso=150_000)
        self.assertEqual((publicados[-1]["contexto"], publicados[-1]["modelo"], publicados[-1]["sesion"]), (700, "m", None))
        self.assertIsNone(publicados[-1]["skills"])  # no es «ninguna»: esa herramienta no las cuenta


class ElVigia(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        raiz = Path(tmp.name)
        self.repo = raiz / "repo"
        self.repo.mkdir()
        self.transcripciones = raiz / "transcripciones"
        self.transcripciones.mkdir()
        self.ajustes, self.avisos = vivo.preparar(raiz / "cache")
        self.publicados = []
        self.abiertas = {"T1"}
        self.ahora = 1000.0
        self.vigia = vivo.Vigia(self.publicar, reloj=lambda: self.ahora, pausa=0)  # sin hilo: los pasos, a mano

    def publicar(self, identificador, resumen):
        if identificador not in self.abiertas:
            return False
        self.publicados.append((identificador, resumen))
        return True

    def seguir(self, sesion=SESION):
        self.vigia.seguir("T1", self.avisos, self.repo, self.transcripciones, ajustes=self.ajustes, sesion=sesion, aviso=150_000)

    def avisar(self, *apuntes):
        escribir(self.avisos, apuntes, "a")

    def test_al_empezar_a_seguir_publica_la_primera_foto(self):
        self.seguir()
        ((identificador, resumen),) = self.publicados
        self.assertEqual(identificador, "T1")
        self.assertEqual(
            resumen,
            {
                "sesion": SESION,
                "contexto": None,
                "aumento": None,
                "aviso": 150_000,
                "modelo": "",
                "rama": "",
                "trabajando": False,
                "skills": {"cargadas": 0, "usadas": [], "otras": []},
                "archivos": {"editados": 0, "leidos": 0, "lista": []},
            },
        )

    def test_una_sesion_reanudada_trae_su_contexto_desde_el_principio(self):
        escribir(self.transcripciones / f"{SESION}.jsonl", [lista_de_skills(["bitacora"]), PETICION, turno(84_200)])
        (self.repo / ".git").mkdir()
        (self.repo / ".git" / "HEAD").write_text("ref: refs/heads/fase-6\n", encoding="utf-8")
        self.seguir()
        resumen = self.publicados[0][1]
        self.assertEqual((resumen["contexto"], resumen["modelo"], resumen["rama"]), (84_200, "Opus 5.5", "fase-6"))
        self.assertEqual(resumen["skills"], {"cargadas": 1, "usadas": [], "otras": ["bitacora"]})

    def test_sin_cambios_no_publica_y_con_un_aviso_si(self):
        self.seguir()
        self.vigia.paso()
        self.assertEqual(len(self.publicados), 1)
        self.avisar(antes("Edit", str(self.repo / "managents" / "vivo.py"), "t1", 999.9))
        self.vigia.paso()
        self.assertEqual(len(self.publicados), 2)
        archivos = self.publicados[-1][1]["archivos"]
        self.assertEqual((archivos["editados"], archivos["leidos"]), (1, 0))
        self.assertEqual(
            archivos["lista"],
            [{"ruta": "managents/vivo.py", "estado": "editado", "veces": 0, "ultimo": 999.9, "ahora": True, "accion": "editando"}],
        )
        self.assertIs(self.publicados[-1][1]["trabajando"], True)

    def test_cuando_deja_de_tocarse_vuelve_a_publicar(self):
        ruta = str(self.repo / "a.py")
        self.seguir()
        self.avisar(antes("Read", ruta, "t1", 999.9), despues("Read", ruta, "t1", 999.95))
        self.vigia.paso()
        self.assertIs(self.publicados[-1][1]["archivos"]["lista"][0]["ahora"], True)
        self.ahora += vivo.MINIMO_AHORA
        self.vigia.paso()
        self.assertIs(self.publicados[-1][1]["archivos"]["lista"][0]["ahora"], False)
        self.assertEqual(len(self.publicados), 3)

    def test_las_skills_usadas_salen_de_las_cargadas(self):
        escribir(self.transcripciones / f"{SESION}.jsonl", [lista_de_skills(["bitacora", "code-review", "simplify"])])
        self.seguir()
        self.avisar(skill("code-review", 990), {"s": "peticion", "t": 995, "sesion": SESION, "orden": "bitacora"})
        self.vigia.paso()
        skills = self.publicados[-1][1]["skills"]
        self.assertEqual(skills["cargadas"], 3)
        self.assertEqual([usada["nombre"] for usada in skills["usadas"]], ["code-review", "bitacora"])
        self.assertEqual(skills["otras"], ["simplify"])

    def test_solo_se_ensenan_unas_cuantas_de_las_que_no_se_han_usado(self):
        nombres = [f"skill-{numero}" for numero in range(40)]
        escribir(self.transcripciones / f"{SESION}.jsonl", [lista_de_skills(nombres)])
        self.seguir()
        skills = self.publicados[-1][1]["skills"]
        self.assertEqual((skills["cargadas"], skills["otras"]), (40, nombres[: vivo.SKILLS_SIN_USAR]))

    def test_la_lista_de_archivos_tiene_tope_pero_las_cuentas_no(self):
        self.seguir()
        self.avisar(*[paso for n in range(80) for paso in (antes("Read", f"/x/{n}.py", f"t{n}", n), despues("Read", f"/x/{n}.py", f"t{n}", n))])
        self.vigia.paso()
        archivos = self.publicados[-1][1]["archivos"]
        self.assertEqual((archivos["leidos"], len(archivos["lista"])), (80, vivo.ARCHIVOS_A_LA_VISTA))

    def test_una_sesion_sin_identificador_lo_aprende_de_sus_avisos(self):
        escribir(self.transcripciones / f"{OTRA}.jsonl", [PETICION, turno(61_000)])
        self.seguir(sesion=None)
        self.assertIsNone(self.publicados[-1][1]["contexto"])
        self.avisar({"s": "inicio", "t": 999, "sesion": OTRA, "origen": "startup"})
        self.vigia.paso()
        self.assertEqual((self.publicados[-1][1]["sesion"], self.publicados[-1][1]["contexto"]), (OTRA, 61_000))

    def test_tras_borrar_la_conversacion_sigue_a_la_sesion_nueva(self):
        escribir(self.transcripciones / f"{SESION}.jsonl", [PETICION, turno(120_000)])
        self.seguir()
        self.assertEqual(self.publicados[-1][1]["contexto"], 120_000)
        self.avisar({"s": "inicio", "t": 999, "sesion": OTRA, "origen": "clear"})
        self.vigia.paso()
        self.assertEqual((self.publicados[-1][1]["sesion"], self.publicados[-1][1]["contexto"]), (OTRA, None))

    def test_un_aviso_a_medio_escribir_espera_al_paso_siguiente(self):
        self.seguir()
        linea = json.dumps(antes("Read", "/x/a.py", "t1", 999))
        with open(self.avisos, "a", encoding="utf-8") as fichero:
            fichero.write(linea[:30])
            fichero.flush()
            self.vigia.paso()
            self.assertEqual(len(self.publicados), 1)
            fichero.write(linea[30:] + "\nbasura que no es JSON\n")
        self.vigia.paso()
        self.assertEqual(self.publicados[-1][1]["archivos"]["lista"][0]["ruta"], "/x/a.py")

    def test_soltar_deja_de_seguir_y_borra_sus_ficheros(self):
        self.seguir()
        self.vigia.soltar("T1")
        self.vigia.soltar("T1")  # dos veces no pasa nada
        self.assertFalse(self.ajustes.exists() or self.avisos.exists())
        self.vigia.paso()
        self.assertEqual(len(self.publicados), 1)

    def test_si_la_terminal_ya_no_esta_se_deja_de_seguir(self):
        self.seguir()
        self.abiertas.clear()
        self.avisar(antes("Read", "/x/a.py", "t1", 999))
        self.vigia.paso()
        self.assertFalse(self.avisos.exists())
        self.assertEqual(len(self.publicados), 1)

    def test_parar_borra_los_ficheros_de_todas(self):
        self.seguir()
        self.vigia.parar()
        self.assertFalse(self.ajustes.exists() or self.avisos.exists())


class ElHilo(unittest.TestCase):
    def test_el_vigia_mira_solo_cada_poco(self):
        with tempfile.TemporaryDirectory() as tmp:
            ajustes, avisos = vivo.preparar(Path(tmp) / "cache")
            publicados = []
            vigia = vivo.Vigia(lambda identificador, resumen: publicados.append(resumen) or True, pausa=0.01)
            self.addCleanup(vigia.parar)
            vigia.seguir("T1", avisos, tmp, tmp, ajustes=ajustes)
            escribir(avisos, [antes("Edit", f"{tmp}/a.py", "t1", 1)], "a")
            for _ in range(300):
                if len(publicados) > 1:
                    break
                time.sleep(0.01)
            self.assertEqual(publicados[-1]["archivos"]["lista"][0]["ruta"], "a.py")


if __name__ == "__main__":
    unittest.main()
