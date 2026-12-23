import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from managents import agentes, boveda, config, idioma, servicios
from tests.test_servicios import Maquina

ID = "cb35fa6e"
SESION = "cb35fa6e-b9c1-41ed-8796-435e161d3794"
LANZADO = f"""Starting background service…
backgrounded · {ID} · auto · Demo · Añadir prueba de la cola
  claude agents             list sessions
  claude attach {ID}    open in this terminal
"""
FICHA = "---\nproyecto: Demo\nresumen: De qué va\nruta: {ruta}\n---\n\n# Demo\n\nUna cosa de prueba.\n"
TEXTO = "Añadir prueba de la cola #auto → `tests/test_cola.py`"


def sesion(**cambios):
    datos = {
        "pid": 20831,
        "id": ID,
        "cwd": "/repo/.claude/worktrees/auto-anadir-prueba-de-la-cola",
        "kind": "background",
        "startedAt": 1794520737284,
        "sessionId": SESION,
        "name": "auto · Demo · Añadir prueba de la cola",
        "status": "busy",
        "state": "working",
    }
    datos.update(cambios)
    return {clave: valor for clave, valor in datos.items() if valor is not None}


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        raiz = Path(tmp.name)
        self.repo = raiz / "Projects" / "Demo"
        self.repo.mkdir(parents=True)
        self.notas = raiz / "Boveda" / "Proyectos" / "Demo"
        self.notas.mkdir(parents=True)
        (raiz / "Boveda" / "Agente").mkdir()
        (raiz / "Boveda" / "Agente" / "Reglas.md").write_text("Busca primero en la bóveda.\n", encoding="utf-8")
        (self.notas / "Ficha.md").write_text(FICHA.format(ruta=self.repo), encoding="utf-8")
        (self.notas / "Tareas.md").write_text(f"# Tareas\n\n- [ ] {TEXTO}\n", encoding="utf-8")
        self.configuracion = config.Configuracion(
            boveda=raiz / "Boveda", proyectos=raiz / "Projects", sesiones=raiz / "sesiones", cache=raiz / "cache",
            datos=raiz / "datos",
        )
        self.proyecto = config.Proyecto("Demo", self.repo, self.notas, {}, True)
        (self.tarea,) = boveda.leer_tareas(boveda.leer(self.notas / "Tareas.md"))
        self.maquina = Maquina()
        self.esperas = []
        self.maquina.responder(["claude", "--bg"], servicios.Resultado(0, LANZADO, ""))
        self.agentes = agentes.Agentes(
            ejecutar=self.maquina.ejecutar, claude="claude", camino="/usr/bin", ahora=lambda: datetime(2026, 12, 20, 9, 5),
            dormir=self.esperas.append,
        )
        informes = self.notas / "Informes"
        # Las afirmaciones, fuera de la bóveda; el informe llegará a ella cuando se conserve.
        self.rutas = {
            "afirmaciones": str(raiz / "datos" / "agentes" / "Demo-2026-12-20-0905-auto-anadir-prueba-de-la-cola.afirmaciones.json"),
            "informe": str(informes / "2026-12-20-0905-auto-anadir-prueba-de-la-cola.md"),
        }


class Nombres(unittest.TestCase):
    def test_el_titulo_es_la_tarea_sin_etiquetas_ni_puntero(self):
        self.assertEqual(agentes.titulo(TEXTO), "Añadir prueba de la cola")

    def test_un_titulo_largo_se_recorta(self):
        largo = agentes.titulo("Revisar una por una todas las pantallas del panel de ajustes y sus pestañas #auto")
        self.assertLessEqual(len(largo), 60)
        self.assertTrue(largo.endswith("…"))

    def test_el_worktree_sale_del_titulo_sin_acentos_ni_espacios(self):
        self.assertEqual(agentes.worktree(TEXTO), "auto-anadir-prueba-de-la-cola")

    def test_un_titulo_sin_letras_tambien_da_un_worktree(self):
        self.assertRegex(agentes.worktree("¿¡…!? #auto"), r"^auto-[a-z0-9-]+$")

    def test_la_sesion_se_llama_como_el_proyecto_y_la_tarea(self):
        self.assertEqual(agentes.nombre_de_sesion("Demo", TEXTO), "auto · Demo · Añadir prueba de la cola")

    def test_la_rama_se_deduce_del_nombre_de_la_sesion(self):
        nombre = agentes.nombre_de_sesion("Demo", TEXTO)
        self.assertEqual(agentes.rama_de(nombre, "Demo"), "worktree-auto-anadir-prueba-de-la-cola")
        self.assertIsNone(agentes.rama_de("Errores backend en revision-codigo-main.md", "Demo"))


class Orden(Base):
    def orden(self, **opciones):
        return agentes.orden_de_lanzamiento(self.proyecto, self.configuracion, self.tarea, Path("/c/reglas.md"), **opciones)

    def test_lanza_en_segundo_plano_con_worktree_modo_automatico_boveda_e_instrucciones(self):
        orden = self.orden()
        self.assertEqual(
            orden[:-1],
            [
                "claude",
                "--bg",
                "-w",
                "auto-anadir-prueba-de-la-cola",
                "-n",
                "auto · Demo · Añadir prueba de la cola",
                "--permission-mode",
                "auto",
                "--add-dir",
                str(self.configuracion.boveda),
                "--append-system-prompt-file",
                "/c/reglas.md",
            ],
        )

    def test_el_encargo_es_la_tarea_tal_como_esta_en_la_boveda(self):
        encargo = self.orden()[-1]
        self.assertIn(TEXTO, encargo)
        self.assertFalse(encargo.startswith("-"))

    def test_el_modelo_solo_se_pasa_si_la_configuracion_lo_pide(self):
        self.assertNotIn("--model", self.orden())
        self.configuracion.modelo_agente = "sonnet"
        orden = self.orden()
        self.assertEqual(orden[orden.index("--model") + 1], "sonnet")
        self.assertIn(TEXTO, orden[-1])

    def test_el_modelo_elegido_al_lanzar_manda_sobre_el_de_la_configuracion(self):
        self.configuracion.modelo_agente = "sonnet"
        orden = self.orden(modelo="haiku")
        self.assertEqual(orden[orden.index("--model") + 1], "haiku")
        self.assertEqual(orden.count("--model"), 1)
        self.assertIn(TEXTO, orden[-1])

    def test_se_puede_dar_la_ruta_de_claude(self):
        self.assertEqual(self.orden(claude="/opt/claude")[0], "/opt/claude")


class Modelos(Base):
    def opciones(self):
        return agentes.opciones_de_modelo(self.configuracion)

    def test_se_elige_entre_los_cuatro_modelos_que_claude_conoce_por_su_nombre_corto(self):
        self.assertEqual(list(agentes.MODELOS), ["fable", "opus", "sonnet", "haiku"])

    def test_sin_modelo_en_la_configuracion_hay_que_elegir_uno_por_su_nombre(self):
        opciones = self.opciones()
        self.assertEqual([opcion["id"] for opcion in opciones], ["fable", "opus", "sonnet", "haiku"])
        self.assertEqual([opcion["nombre"] for opcion in opciones], ["Fable", "Opus", "Sonnet", "Haiku"])
        self.assertFalse(any(opcion["defecto"] for opcion in opciones))
        self.assertTrue(all(opcion["nota"] for opcion in opciones))

    def test_el_modelo_de_la_configuracion_sale_marcado(self):
        self.configuracion.modelo_agente = "sonnet"
        opciones = self.opciones()
        self.assertEqual([opcion["id"] for opcion in opciones], ["fable", "opus", "sonnet", "haiku"])
        self.assertEqual([opcion["nombre"] for opcion in opciones if opcion["defecto"]], ["Sonnet"])

    def test_un_modelo_de_la_configuracion_que_no_es_de_la_lista_va_el_primero_con_su_nombre(self):
        self.configuracion.modelo_agente = "claude-sonnet-5-5"
        primera, *resto = self.opciones()
        self.assertEqual((primera["id"], primera["nombre"], primera["defecto"]), (None, "claude-sonnet-5-5", True))
        self.assertEqual(len(resto), 4)


class Instrucciones(Base):
    def test_llevan_el_resumen_del_proyecto_y_las_reglas_del_agente(self):
        texto = agentes.instrucciones(self.proyecto, self.configuracion, self.tarea)
        self.assertIn("Una cosa de prueba.", texto)
        self.assertIn("Busca primero en la bóveda.", texto)
        for regla in ("git push", "worktree-auto-anadir-prueba-de-la-cola", "#revisar", "no preguntes"):
            self.assertIn(regla, texto.replace("No preguntes", "no preguntes"))
        self.assertIn(str(self.notas / "Bitacora.md"), texto)
        self.assertIn(str(self.notas / "Tareas.md"), texto)

    def test_en_los_dos_idiomas_prohiben_firmar_los_commits(self):
        self.addCleanup(idioma.poner, idioma.actual())
        for codigo, regla in (("es", "No firmes tus commits: ni `Co-Authored-By`"), ("en", "Do not sign your commits: no `Co-Authored-By`")):
            with self.subTest(codigo):
                idioma.poner(codigo)
                self.assertIn(regla, agentes.instrucciones(self.proyecto, self.configuracion, self.tarea))

    def test_piden_las_afirmaciones_con_su_prueba_donde_las_buscara_managents(self):
        rutas = (self.notas / "Informes" / "a.afirmaciones.json", self.notas / "Informes" / "a.md")
        texto = agentes.instrucciones(self.proyecto, self.configuracion, self.tarea, rutas=rutas)
        self.assertIn(f"escribe en `{rutas[0]}` lo que has conseguido", texto)
        self.assertIn('{"afirmaciones": [{"afirmacion": "…", "orden": "…"}', texto)
        self.assertIn("«sin prueba»", texto)
        self.assertIn("ejecútala sola, en su propia llamada", texto)
        self.assertIn('"hecho": "…", "pregunta": "…"}', texto)

    def test_la_bitacora_la_escribe_managents_y_no_el_agente(self):
        self.addCleanup(idioma.poner, idioma.actual())
        for codigo, regla in (("es", "No escribas en `{}`"), ("en", "Do not write to `{}`")):
            with self.subTest(codigo):
                idioma.poner(codigo)
                texto = agentes.instrucciones(self.proyecto, self.configuracion, self.tarea)
                self.assertIn(regla.format(self.notas / "Bitacora.md"), texto)

    def test_en_ingles_solo_los_nombres_de_las_claves_van_en_espanol(self):
        self.addCleanup(idioma.poner, idioma.actual())
        idioma.poner("en")
        texto = " ".join(agentes.instrucciones(self.proyecto, self.configuracion, self.tarea).split())
        self.assertIn("Only those key names are in Spanish", texto)
        self.assertIn("write the text of every claim and pending item, and of `hecho` and `pregunta`, in English", texto)

    def test_piden_cargar_la_skill_de_escribir_y_verificar_antes_de_programar_y_antes_del_commit(self):
        texto = agentes.instrucciones(self.proyecto, self.configuracion, self.tarea)
        self.assertIn(
            "Antes de escribir código, carga la skill `escribir-y-verificar-codigo` con la herramienta Skill,"
            " y vuelve a cargarla antes de hacer el commit",
            " ".join(texto.split()),
        )

    def test_al_lanzar_las_rutas_llevan_la_fecha_y_la_hora_del_lanzamiento(self):
        self.agentes.lanzar(self.proyecto, self.configuracion, self.tarea)
        (lanzada,) = self.maquina.lanzadas(["claude", "--bg"])
        fichero = Path(lanzada["orden"][lanzada["orden"].index("--append-system-prompt-file") + 1])
        self.assertIn(self.rutas["afirmaciones"], fichero.read_text(encoding="utf-8"))
        # La carpeta ya existe: el agente solo tiene que escribir su fichero.
        self.assertTrue(Path(self.rutas["afirmaciones"]).parent.is_dir())


class Borrar(Base):
    RAMA = "worktree-auto-anadir-prueba-de-la-cola"
    # Lo que contesta `claude rm` (2.1.353) cuando la rama no está en ningún remoto, aunque esté mezclada.
    SE_NIEGA = (
        f"kept {ID} — its worktree is still at “/repo/.claude/worktrees/auto-anadir-prueba-de-la-cola”\n"
        "  2 unpushed commits on “worktree-auto-anadir-prueba-de-la-cola”: 6777a55 “b” and 1 more. They exist on no remote,"
        " so deleting the worktree would lose them.\n"
        f"  push them and run 'claude rm {ID}' again, or discard the worktree and its commits: claude rm {ID}"
        " --discard-unpushed 6777a5538d1675b38a2bc6172d01d83320ba484a@1064f4f2d3211e2426aab9e1d9ea8c3c\n"
    )
    VALOR = "6777a5538d1675b38a2bc6172d01d83320ba484a@1064f4f2d3211e2426aab9e1d9ea8c3c"

    def setUp(self):
        super().setUp()
        (self.repo / ".claude" / "worktrees" / "auto-anadir-prueba-de-la-cola").mkdir(parents=True)

    def contiene(self, *ramas):
        refs = "".join(f"refs/heads/{rama}\n" for rama in ramas)
        self.maquina.responder(["git", "-C", str(self.repo), "for-each-ref"], servicios.Resultado(0, refs, ""))

    def test_si_claude_rm_puede_lo_borra_sin_descartar_nada(self):
        self.maquina.responder(["claude", "rm"], servicios.Resultado(0, f"removed {ID}\n", ""))
        self.agentes.borrar(self.proyecto, ID, self.RAMA)
        self.assertEqual([paso["orden"] for paso in self.maquina.lanzadas(["claude", "rm"])], [["claude", "rm", ID]])
        self.assertEqual(self.maquina.lanzadas(["git"]), [])

    def test_sin_remoto_descarta_sus_commits_solo_si_ya_estan_en_otra_rama(self):
        self.maquina.responder(["claude", "rm"], servicios.Resultado(1, self.SE_NIEGA, ""))
        self.maquina.responder(["claude", "rm", ID, "--discard-unpushed"], servicios.Resultado(0, f"removed {ID}\n", ""))
        self.contiene("main", self.RAMA)
        self.agentes.borrar(self.proyecto, ID, self.RAMA)
        self.assertEqual(
            [paso["orden"] for paso in self.maquina.lanzadas(["claude", "rm"])],
            [["claude", "rm", ID], ["claude", "rm", ID, "--discard-unpushed", self.VALOR]],
        )
        (estado,) = self.maquina.lanzadas(["git", "-C", str(self.repo / ".claude" / "worktrees" / "auto-anadir-prueba-de-la-cola")])
        self.assertEqual(estado["orden"][-3:], ["status", "--porcelain", "--untracked-files=all"])

    def test_si_su_rama_tiene_commits_que_no_estan_en_otra_no_se_borra(self):
        self.maquina.responder(["claude", "rm"], servicios.Resultado(1, self.SE_NIEGA, ""))
        self.contiene(self.RAMA)
        with self.assertRaises(agentes.Fallo) as fallo:
            self.agentes.borrar(self.proyecto, ID, self.RAMA)
        self.assertIn("commits que no están en ninguna otra rama", str(fallo.exception))
        self.assertEqual(len(self.maquina.lanzadas(["claude", "rm"])), 1)

    def test_si_su_worktree_tiene_cambios_sin_commit_no_se_borra(self):
        self.maquina.responder(["claude", "rm"], servicios.Resultado(1, self.SE_NIEGA, ""))
        self.contiene("main", self.RAMA)
        worktree = str(self.repo / ".claude" / "worktrees" / "auto-anadir-prueba-de-la-cola")
        self.maquina.responder(["git", "-C", worktree, "status"], servicios.Resultado(0, "?? notas.txt\n", ""))
        with self.assertRaises(agentes.Fallo) as fallo:
            self.agentes.borrar(self.proyecto, ID, self.RAMA)
        self.assertIn("cambios sin commit", str(fallo.exception))
        self.assertEqual(len(self.maquina.lanzadas(["claude", "rm"])), 1)

    def test_si_claude_se_niega_por_otra_cosa_se_cuenta_su_motivo(self):
        self.maquina.responder(["claude", "rm"], servicios.Resultado(1, "", "No background session with that id\n"))
        with self.assertRaises(agentes.Fallo) as fallo:
            self.agentes.borrar(self.proyecto, ID, self.RAMA)
        self.assertIn("No background session", str(fallo.exception))
        self.assertEqual(len(self.maquina.lanzadas(["claude", "rm"])), 1)

    def test_sin_rama_no_se_descarta_nada(self):
        self.maquina.responder(["claude", "rm"], servicios.Resultado(1, self.SE_NIEGA, ""))
        self.contiene("main")  # aunque git dijera que hay otra rama: sin saber cuál es la suya no se mira
        with self.assertRaises(agentes.Fallo) as fallo:
            self.agentes.borrar(self.proyecto, ID, None)
        self.assertIn("unpushed commits", str(fallo.exception))
        self.assertEqual(self.maquina.lanzadas(["git"]), [])
        self.assertEqual(len(self.maquina.lanzadas(["claude", "rm"])), 1)

    # Lo que contesta `claude rm` (2.1.353) con su servicio de fondo parado, a una sesión que se pasó a
    # segundo plano desde una conversación interactiva y se quedó esperando sin proceso (2026-12-21).
    SIN_SERVICIO = f"couldn't remove {ID} — the background service may be restarting. Try again in a moment.\n"
    PARADO = servicios.Resultado(1, "not running\n", "")
    EN_MARCHA = servicios.Resultado(0, "pid:     19516\nversion: 2.1.353\n", "")

    def claude_lanzadas(self):
        return [paso["orden"] for paso in self.maquina.ordenes if paso["orden"][0] in ("claude", "systemd-run")]

    def test_si_su_servicio_de_fondo_esta_parado_lo_arranca_la_para_y_la_quita(self):
        self.maquina.responder(["claude", "rm"], [servicios.Resultado(1, "", self.SIN_SERVICIO), servicios.Resultado(0, f"removed {ID}\n", "")])
        self.maquina.responder(["claude", "daemon", "status"], [self.PARADO, self.PARADO, self.EN_MARCHA])
        self.agentes.borrar(self.proyecto, ID, self.RAMA)
        ordenes = self.claude_lanzadas()
        servicio = agentes.orden_del_servicio("claude", "/usr/bin")
        self.assertEqual(ordenes, [
            ["claude", "rm", ID], ["claude", "daemon", "status"], servicio,
            ["claude", "daemon", "status"], ["claude", "daemon", "status"],
            ["claude", "stop", ID], ["claude", "rm", ID],
        ])
        self.assertEqual(len(self.esperas), 2)

    def test_si_su_servicio_de_fondo_no_arranca_lo_dice_y_no_la_toca(self):
        self.maquina.responder(["claude", "rm"], servicios.Resultado(1, "", self.SIN_SERVICIO))
        self.maquina.responder(["claude", "daemon", "status"], self.PARADO)
        with self.assertRaises(agentes.Fallo) as fallo:
            self.agentes.borrar(self.proyecto, ID, self.RAMA)
        self.assertIn("su servicio de fondo no arrancó", str(fallo.exception))
        self.assertEqual(len(self.maquina.lanzadas(["systemd-run"])), 1)
        self.assertEqual(self.maquina.lanzadas(["claude", "stop"]), [])
        self.assertEqual(len(self.maquina.lanzadas(["claude", "rm"])), 1)
        self.assertLessEqual(sum(self.esperas), agentes.ESPERA_DEL_SERVICIO)

    def test_si_su_servicio_ya_esta_en_marcha_no_lanza_otro(self):
        self.maquina.responder(["claude", "rm"], [servicios.Resultado(1, "", self.SIN_SERVICIO), servicios.Resultado(0, f"removed {ID}\n", "")])
        self.maquina.responder(["claude", "daemon", "status"], self.EN_MARCHA)
        self.agentes.borrar(self.proyecto, ID, self.RAMA)
        self.assertEqual(self.maquina.lanzadas(["systemd-run"]), [])
        self.assertEqual(len(self.maquina.lanzadas(["claude", "rm"])), 2)

    def test_si_no_se_puede_parar_tampoco_se_quita(self):
        self.maquina.responder(["claude", "rm"], servicios.Resultado(1, "", self.SIN_SERVICIO))
        self.maquina.responder(["claude", "daemon", "status"], self.EN_MARCHA)
        self.maquina.responder(["claude", "stop"], servicios.Resultado(1, "", "No session matching it\n"))
        with self.assertRaises(agentes.Fallo) as fallo:
            self.agentes.borrar(self.proyecto, ID, self.RAMA)
        self.assertIn("No session matching it", str(fallo.exception))
        self.assertEqual(len(self.maquina.lanzadas(["claude", "rm"])), 1)

    def test_solo_borra_identificadores_de_sesion_en_segundo_plano(self):
        for malo in ("--all", "zzzz", "", None):
            with self.subTest(malo=malo), self.assertRaises(agentes.Fallo):
                self.agentes.borrar(self.proyecto, malo, self.RAMA)
        self.assertEqual(self.maquina.lanzadas(["claude", "rm"]), [])


class ServicioDeFondo(unittest.TestCase):
    def test_se_arranca_como_lo_arranca_claude_y_en_su_propia_unidad(self):
        orden = agentes.orden_del_servicio("/bin/claude", "/usr/bin")
        corte = orden.index("--")
        self.assertEqual(orden[:2], ["systemd-run", "--user"])
        self.assertIn("--unit=managents-servicio-de-claude", orden[:corte])
        self.assertIn("--collect", orden[:corte])
        self.assertIn("--setenv=PATH=/usr/bin", orden[:corte])
        # Como `claude --bg`: se va solo cuando no le queda ninguna sesión ni cliente.
        self.assertEqual(orden[corte + 1 :], ["/bin/claude", "daemon", "run", "--origin", "transient"])


class IdLanzado(unittest.TestCase):
    def test_sale_de_lo_que_imprime_claude_al_lanzar(self):
        self.assertEqual(agentes.id_lanzado(LANZADO), ID)

    def test_si_claude_no_lo_dice_no_se_inventa(self):
        self.assertIsNone(agentes.id_lanzado("Workspace not trusted. Run `claude` in /repo once.\n"))


class Tope(unittest.TestCase):
    def test_es_un_temporizador_de_systemd_que_para_al_agente(self):
        orden = agentes.orden_de_tope(ID, 30, "/bin/claude", "/usr/bin")
        corte = orden.index("--")
        self.assertEqual(orden[:2], ["systemd-run", "--user"])
        self.assertIn(f"--unit=managents-tope-{ID}", orden[:corte])
        self.assertIn("--on-active=1800", orden[:corte])
        self.assertIn("--setenv=PATH=/usr/bin", orden[:corte])
        self.assertEqual(orden[corte + 1 :], ["/bin/claude", "stop", ID])


class Lista(Base):
    def listar(self, *sesiones):
        # Las carpetas de ejemplo («/repo/…») pasan a ser las del repo de la prueba.
        sesiones = [{**s, "cwd": s["cwd"].replace("/repo", str(self.repo), 1)} if "cwd" in s else s for s in sesiones]
        self.maquina.responder(["claude", "agents"], servicios.Resultado(0, json.dumps(sesiones), ""))
        return self.agentes.listar(self.proyecto)

    def test_pregunta_por_todas_las_sesiones_tambien_las_terminadas(self):
        self.listar()
        (paso,) = self.maquina.lanzadas(["claude", "agents"])
        self.assertEqual(paso["orden"], ["claude", "agents", "--json", "--all"])

    def test_son_del_proyecto_las_de_su_carpeta_y_las_de_los_worktrees_de_sus_agentes(self):
        # Claude Code 2.1.353 da a un agente lanzado con `-w` la carpeta de su worktree.
        del_repo = sesion(id="aaaaaaaa", cwd="/repo")
        del_worktree = sesion(id="bbbbbbbb", cwd="/repo/.claude/worktrees/auto-x")
        de_otro = sesion(id="cccccccc", cwd="/otro/.claude/worktrees/auto-x")
        de_una_subcarpeta = sesion(id="dddddddd", cwd="/repo/backend")
        parecido = sesion(id="eeeeeeee", cwd="/repo/.claude/worktrees-viejos/auto-x")
        sin_carpeta = sesion(id="ffffffff", cwd=None)
        listados = self.listar(del_repo, del_worktree, de_otro, de_una_subcarpeta, parecido, sin_carpeta)
        self.assertEqual(sorted(agente["id"] for agente in listados), ["aaaaaaaa", "bbbbbbbb"])

    def test_solo_cuenta_las_sesiones_en_segundo_plano(self):
        interactiva = sesion(id=None, kind="interactive", name="projects-e0", state=None)
        self.assertEqual([agente["id"] for agente in self.listar(sesion(), interactiva)], [ID])

    def test_cuenta_que_hace_cada_una_y_cuales_lanzo_managents(self):
        ajena = sesion(id="b67bcced", name="Errores backend", state="blocked", status=None, pid=None)
        propia, otra = self.listar(sesion(), ajena)
        self.assertEqual(
            propia,
            {
                "id": ID,
                "nombre": "auto · Demo · Añadir prueba de la cola",
                "tarea": "Añadir prueba de la cola",
                "auto": True,
                "estado": "trabajando",
                "vivo": True,
                "desde": "2026-11-12T21:58:57.284Z",
                "rama": "worktree-auto-anadir-prueba-de-la-cola",
                "sesion": SESION,
            },
        )
        self.assertEqual(
            (otra["tarea"], otra["auto"], otra["estado"], otra["vivo"], otra["rama"]),
            ("Errores backend", False, "esperando", False, None),
        )

    def test_una_sesion_terminada_o_parada_lo_dice(self):
        (terminada,) = self.listar(sesion(state="done", status="idle"))
        self.assertEqual((terminada["estado"], terminada["vivo"]), ("terminado", True))
        (parada,) = self.listar(sesion(state="done", status=None, pid=None, cwd="/repo"))
        self.assertEqual((parada["estado"], parada["vivo"]), ("terminado", False))

    def test_una_sesion_que_se_paro_sin_acabar_no_pasa_por_terminada(self):
        # Lo que devuelve claude tras `claude stop` (a mano o por el tope) si aún no había acabado.
        (cortada,) = self.listar(sesion(state="stopped", status=None, pid=None, cwd="/repo"))
        self.assertEqual((cortada["estado"], cortada["vivo"]), ("parado", False))

    def test_una_sesion_recien_lanzada_ya_cuenta_como_viva(self):
        # Durante el primer segundo claude la da por «working» sin haber apuntado aún su proceso.
        (nueva,) = self.listar(sesion(state="working", status=None, pid=None))
        self.assertEqual((nueva["estado"], nueva["vivo"]), ("trabajando", True))

    def test_las_mas_recientes_van_primero(self):
        vieja = sesion(id="aaaaaaaa", startedAt=1794000000000)
        self.assertEqual([agente["id"] for agente in self.listar(vieja, sesion())], [ID, "aaaaaaaa"])

    def test_si_claude_no_contesta_con_una_lista_es_un_fallo(self):
        self.maquina.responder(["claude", "agents"], servicios.Resultado(0, "no es json", ""))
        with self.assertRaises(agentes.Fallo):
            self.agentes.listar(self.proyecto)

    def test_si_falta_claude_se_dice(self):
        self.maquina.responder(["claude"], FileNotFoundError(2, "No such file or directory", "claude"))
        with self.assertRaises(agentes.Fallo) as error:
            self.agentes.listar(self.proyecto)
        self.assertIn("claude", str(error.exception))


class Lanzar(Base):
    def test_escribe_las_instrucciones_lanza_en_la_carpeta_del_proyecto_y_pone_el_tope(self):
        resultado = self.agentes.lanzar(self.proyecto, self.configuracion, self.tarea)
        self.assertEqual(resultado, {"id": ID, "tope": 30, "modelo": None, **self.rutas})

        (lanzada,) = self.maquina.lanzadas(["claude", "--bg"])
        self.assertEqual(Path(lanzada["directorio"]), self.repo)
        fichero = Path(lanzada["orden"][lanzada["orden"].index("--append-system-prompt-file") + 1])
        self.assertTrue(fichero.is_relative_to(self.configuracion.cache))
        self.assertIn("git push", fichero.read_text(encoding="utf-8"))

        (tope,) = self.maquina.lanzadas(["systemd-run"])
        self.assertEqual(tope["orden"], agentes.orden_de_tope(ID, 30, "claude", "/usr/bin"))
        ordenes = [paso["orden"][:2] for paso in self.maquina.ordenes]
        self.assertLess(ordenes.index(["claude", "--bg"]), ordenes.index(["systemd-run", "--user"]))

    def test_el_tope_es_el_de_la_configuracion(self):
        self.configuracion.tope_agente = 5
        self.assertEqual(self.agentes.lanzar(self.proyecto, self.configuracion, self.tarea)["tope"], 5)
        (tope,) = self.maquina.lanzadas(["systemd-run"])
        self.assertIn("--on-active=300", tope["orden"])

    def test_se_puede_elegir_el_modelo_al_lanzar(self):
        self.configuracion.modelo_agente = "sonnet"
        resultado = self.agentes.lanzar(self.proyecto, self.configuracion, self.tarea, modelo="haiku")
        self.assertEqual(resultado, {"id": ID, "tope": 30, "modelo": "haiku", **self.rutas})
        (lanzada,) = self.maquina.lanzadas(["claude", "--bg"])
        self.assertEqual(lanzada["orden"][lanzada["orden"].index("--model") + 1], "haiku")

    def test_sin_elegir_modelo_se_usa_el_de_la_configuracion(self):
        self.configuracion.modelo_agente = "sonnet"
        self.assertEqual(self.agentes.lanzar(self.proyecto, self.configuracion, self.tarea)["modelo"], "sonnet")

    def test_un_modelo_que_no_esta_en_la_lista_no_llega_a_la_orden(self):
        for malo in ("otro-modelo", "--dangerously-skip-permissions", "", 5, ["haiku"]):
            with self.subTest(malo):
                with self.assertRaises(agentes.Fallo):
                    self.agentes.lanzar(self.proyecto, self.configuracion, self.tarea, modelo=malo)
        self.assertEqual(self.maquina.ordenes, [])

    def test_si_claude_se_niega_se_cuenta_su_motivo_y_no_se_pone_tope(self):
        motivo = "Workspace not trusted. Run `claude` in /repo once and accept the trust prompt, then retry.\n"
        self.maquina.responder(["claude", "--bg"], servicios.Resultado(1, motivo, ""))
        with self.assertRaises(agentes.Fallo) as error:
            self.agentes.lanzar(self.proyecto, self.configuracion, self.tarea)
        self.assertIn("Workspace not trusted", str(error.exception))
        self.assertEqual(self.maquina.lanzadas(["systemd-run"]), [])

    def test_una_carpeta_sin_confianza_se_explica_en_espanol_con_el_arreglo(self):
        # Claude Code 2.1.x se niega con código 0 y sin id de sesión.
        motivo = "Added folder not trusted: /home/usuario/Boveda. Leave out its --add-dir or, if you trust it, start `claude` there once.\n"
        for resultado in (servicios.Resultado(0, motivo, ""), servicios.Resultado(1, "", motivo)):
            with self.subTest(codigo=resultado.codigo):
                self.maquina.responder(["claude", "--bg"], resultado)
                with self.assertRaises(agentes.Fallo) as error:
                    self.agentes.lanzar(self.proyecto, self.configuracion, self.tarea)
                self.assertIn("no se fía", str(error.exception))
                self.assertIn("cd /home/usuario/Boveda && claude", str(error.exception))
                self.assertNotIn("Added folder", str(error.exception))
        self.assertEqual(self.maquina.lanzadas(["systemd-run"]), [])

    def test_no_se_lanzan_dos_agentes_sobre_la_misma_tarea(self):
        (self.repo / ".claude" / "worktrees" / "auto-anadir-prueba-de-la-cola").mkdir(parents=True)
        with self.assertRaises(agentes.Fallo) as error:
            self.agentes.lanzar(self.proyecto, self.configuracion, self.tarea)
        self.assertIn("auto-anadir-prueba-de-la-cola", str(error.exception))
        self.assertEqual(self.maquina.ordenes, [])

    def test_solo_toma_tareas_abiertas_marcadas_para_el_agente(self):
        for texto in ("- [ ] Sin etiqueta", "- [x] Ya hecha #auto", "- [ ] Esperando revisión #revisar"):
            with self.subTest(texto):
                (tarea,) = boveda.leer_tareas(texto + "\n")
                with self.assertRaises(agentes.Fallo):
                    self.agentes.lanzar(self.proyecto, self.configuracion, tarea)
        self.assertEqual(self.maquina.ordenes, [])

    def test_si_no_se_puede_poner_el_tope_el_agente_se_para(self):
        self.maquina.responder(["systemd-run"], servicios.Resultado(1, "", "Failed to start transient timer unit\n"))
        with self.assertRaises(agentes.Fallo) as error:
            self.agentes.lanzar(self.proyecto, self.configuracion, self.tarea)
        self.assertIn("tope", str(error.exception))
        self.assertEqual([paso["orden"] for paso in self.maquina.lanzadas(["claude", "stop"])], [["claude", "stop", ID]])

    def test_si_claude_no_dice_que_sesion_abrio_es_un_fallo(self):
        self.maquina.responder(["claude", "--bg"], servicios.Resultado(0, "algo inesperado\n", ""))
        with self.assertRaises(agentes.Fallo):
            self.agentes.lanzar(self.proyecto, self.configuracion, self.tarea)
        self.assertEqual(self.maquina.lanzadas(["systemd-run"]), [])


class Parar(Base):
    def test_para_la_sesion_y_cancela_su_tope(self):
        self.agentes.parar(self.proyecto, ID)
        self.assertEqual(
            [paso["orden"] for paso in self.maquina.ordenes],
            [["claude", "stop", ID], ["systemctl", "--user", "stop", f"managents-tope-{ID}.timer"]],
        )

    def test_que_el_tope_ya_no_exista_no_es_un_error(self):
        self.maquina.responder(["systemctl"], servicios.Resultado(5, "", "Unit not loaded.\n"))
        self.agentes.parar(self.proyecto, ID)

    def test_si_claude_no_la_conoce_se_cuenta(self):
        self.maquina.responder(["claude", "stop"], servicios.Resultado(1, "", "No job matching 'cb35fa6e'.\n"))
        with self.assertRaises(agentes.Fallo) as error:
            self.agentes.parar(self.proyecto, ID)
        self.assertIn("No job matching", str(error.exception))

    def test_un_identificador_que_no_lo_parece_no_llega_a_la_orden(self):
        for malo in ("--all", "cb35fa6e; rm -rf /", "CB35FA6E", ""):
            with self.subTest(malo):
                with self.assertRaises(agentes.Fallo):
                    self.agentes.parar(self.proyecto, malo)
        self.assertEqual(self.maquina.ordenes, [])


class Adjuntar(unittest.TestCase):
    def test_la_orden_abre_la_sesion_por_su_identificador(self):
        self.assertEqual(agentes.orden_de_adjuntar(ID, claude="/opt/claude"), ["/opt/claude", "attach", ID])

    def test_no_se_adjunta_algo_que_no_sea_un_identificador(self):
        with self.assertRaises(agentes.Fallo):
            agentes.orden_de_adjuntar("--help")


class Registro(Base):
    def transcripcion(self, *entradas):
        carpeta = self.configuracion.sesiones / "-repo--claude-worktrees-auto-x"
        carpeta.mkdir(parents=True, exist_ok=True)
        ruta = carpeta / f"{SESION}.jsonl"
        ruta.write_text("".join(json.dumps(entrada) + "\n" for entrada in entradas), encoding="utf-8")
        return ruta

    def del_agente(self, *bloques):
        return {"type": "assistant", "timestamp": "2026-11-12T21:59:06.931Z", "message": {"content": list(bloques)}}

    def test_cuenta_el_encargo_lo_que_dijo_y_lo_que_hizo(self):
        self.transcripcion(
            {"type": "user", "timestamp": "2026-11-12T21:58:57.512Z", "message": {"content": "Tarea: crea hola.txt"}},
            self.del_agente({"type": "thinking", "thinking": "pienso en secreto"}),
            self.del_agente({"type": "tool_use", "name": "Write", "input": {"file_path": "/w/hola.txt", "content": "hola"}}),
            self.del_agente({"type": "tool_use", "name": "Bash", "input": {"command": "git add hola.txt && git commit"}}),
            {"type": "user", "message": {"content": [{"type": "tool_result", "content": "75e3543 Añade hola.txt"}]}},
            self.del_agente({"type": "text", "text": "Hecho: hola.txt creado y confirmado."}),
        )
        lineas = self.agentes.registro(self.configuracion, SESION).splitlines()
        self.assertEqual(len(lineas), 4)
        self.assertRegex(lineas[0], r"^\[\d\d:\d\d:\d\d\] Encargo: Tarea: crea hola\.txt$")
        self.assertTrue(lineas[1].endswith("▸ Write: /w/hola.txt"))
        self.assertTrue(lineas[2].endswith("▸ Bash: git add hola.txt && git commit"))
        self.assertTrue(lineas[3].endswith("Hecho: hola.txt creado y confirmado."))

    def test_un_error_de_una_herramienta_tambien_se_ve(self):
        self.transcripcion(
            {
                "type": "user",
                "timestamp": "2026-11-12T21:59:08.459Z",
                "message": {"content": [{"type": "tool_result", "is_error": True, "content": "Permission denied"}]},
            }
        )
        self.assertIn("✗ Permission denied", self.agentes.registro(self.configuracion, SESION))

    def test_lo_de_los_subagentes_no_cuenta(self):
        entrada = self.del_agente({"type": "text", "text": "soy un subagente"})
        entrada["isSidechain"] = True
        self.transcripcion(entrada)
        self.assertEqual(self.agentes.registro(self.configuracion, SESION), "")

    def test_sin_transcripcion_no_hay_registro(self):
        self.assertEqual(self.agentes.registro(self.configuracion, SESION), "")

    def test_de_un_registro_largo_se_queda_el_final(self):
        self.transcripcion(*[self.del_agente({"type": "text", "text": f"paso {numero} " + "x" * 400}) for numero in range(400)])
        texto = self.agentes.registro(self.configuracion, SESION)
        self.assertLessEqual(len(texto), servicios.TOPE_DE_REGISTRO)
        self.assertIn("paso 399 ", texto)
        self.assertNotIn("paso 0 ", texto)

    def test_no_se_lee_nada_que_no_sea_una_sesion(self):
        with self.assertRaises(agentes.Fallo):
            self.agentes.registro(self.configuracion, "../../etc/passwd")


if __name__ == "__main__":
    unittest.main()
