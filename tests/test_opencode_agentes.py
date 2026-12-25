"""El agente autónomo con OpenCode: su unidad de systemd, su worktree, su estado y lo que hizo.

No se llama a `opencode`, `git` ni `systemctl`: responde `Maquina`. La base de OpenCode sí es una
SQLite de verdad, con las tablas de la 1.19.6."""

import contextlib
import json
import os
import pwd
import shlex
import sqlite3
import subprocess
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from managents import agentes, boveda, config, informe, servicios
from managents.herramientas import FalloDeHerramienta
from managents.herramientas import opencode_agentes as oa
from managents.herramientas.opencode import OpenCode
from tests.test_opencode import ESQUEMA_1_19_6, crear_base
from tests.test_servicios import Maquina
from tests.test_servidor import ID, TAREAS, ConServidor

FICHA = "---\nproyecto: Demo\nresumen: De qué va\nruta: {ruta}\n---\n\n# Demo\n\nUna cosa de prueba.\n"
TEXTO = "Añadir prueba de la cola #auto → `tests/test_cola.py`"
NOMBRE = "auto-anadir-prueba-de-la-cola"
RAMA = f"worktree-{NOMBRE}"
MODELO = "opencode/deepseek-v4.1-flash-free"
BASE = "44d3187e93e673e2817f93b8e1de8b522d391d31"
SES = "ses_d66909c62ffe7J3FB9M69eZzGQ"
DESDE = 1797870000.0  # 2026-12-21T16:20:00Z
# La tabla `part`, tal como la crea OpenCode 1.19.6 (copiada de una base real).
PARTES = """
CREATE TABLE `part` (
  `id` text PRIMARY KEY, `message_id` text NOT NULL, `session_id` text NOT NULL,
  `time_created` integer NOT NULL, `time_updated` integer NOT NULL, `data` text NOT NULL,
  CONSTRAINT `fk_part_message_id_message_id_fk` FOREIGN KEY (`message_id`) REFERENCES `message`(`id`) ON DELETE CASCADE
);
"""


def poner_partes(datos, partes):
    """`partes`: (mensaje, papel, creada_ms, actualizada_ms, data) de la sesión SES."""
    with contextlib.closing(sqlite3.connect(Path(datos) / "opencode.db")) as base, base:
        for numero, (mensaje, papel, creada, actualizada, data) in enumerate(partes):
            base.execute(
                "INSERT OR IGNORE INTO message (id, session_id, time_created, time_updated, data) VALUES (?, ?, ?, ?, ?)",
                (mensaje, SES, creada, creada, json.dumps({"role": papel})),
            )
            base.execute(
                "INSERT INTO part (id, message_id, session_id, time_created, time_updated, data) VALUES (?, ?, ?, ?, ?, ?)",
                (f"prt_{numero:03d}", mensaje, SES, creada, actualizada, json.dumps(data)),
            )


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = raiz = Path(tmp.name)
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
            datos=raiz / "datos", tope_agente=20,
        )
        self.proyecto = config.Proyecto("Demo", self.repo, self.notas, {}, True)
        (self.tarea,) = boveda.leer_tareas(boveda.leer(self.notas / "Tareas.md"))
        self.worktree = self.repo / ".claude" / "worktrees" / NOMBRE
        self.datos_opencode = raiz / "opencode"
        self.carpeta = raiz / "datos" / "opencode-agentes"
        self.maquina = Maquina()
        self.maquina.responder(["git", "-C", str(self.repo), "rev-parse", "HEAD"], servicios.Resultado(0, BASE + "\n", ""))
        self.maquina.responder(["git", "-C", str(self.repo), "symbolic-ref"], servicios.Resultado(0, "main\n", ""))
        self.git_comun = self.repo / ".git"
        self.maquina.responder(
            ["git", "-C", str(self.repo), "rev-parse", "--path-format=absolute", "--git-common-dir"],
            servicios.Resultado(0, f"{self.git_comun}\n", ""),
        )
        self.esperas = []
        self.ids = ["0a1b2c3d"]
        self.agentes = oa.AgentesDeOpenCode(
            self.carpeta, opencode="opencode", datos=self.datos_opencode, ejecutar=self.maquina.ejecutar,
            entorno={"HOME": "/home/x", "XDG_DATA_HOME": "/home/x/.local/share", "OTRA": "no"}, camino="/usr/bin",
            ahora=lambda: datetime(2026, 12, 21, 17, 20), reloj=lambda: DESDE, dormir=self.esperas.append,
            nuevo_id=lambda: self.ids.pop(0) if len(self.ids) > 1 else self.ids[0],
        )

    def lanzar(self):
        return self.agentes.lanzar(self.proyecto, self.configuracion, self.tarea, MODELO)

    def apuntado(self, identificador="0a1b2c3d", **cambios):
        """Un agente ya lanzado, como lo deja `lanzar`."""
        apunte = {
            "id": identificador, "proyecto": "Demo", "ruta": str(self.repo), "worktree": str(self.worktree), "rama": RAMA,
            "base": BASE, "rama_original": "main", "nombre": f"auto · Demo · Añadir prueba de la cola",
            "tarea": "Añadir prueba de la cola", "modelo": MODELO, "tope": 20, "desde": DESDE, **cambios,
        }
        suya = self.carpeta / identificador
        suya.mkdir(parents=True, exist_ok=True)
        (suya / "agente.json").write_text(json.dumps(apunte), encoding="utf-8")
        return suya

    def acabo(self, identificador, texto, cuando=DESDE + 600):
        fin = self.carpeta / identificador / "fin"
        fin.write_text(texto, encoding="utf-8")
        os.utime(fin, (cuando, cuando))

    def activos(self, *estados):
        self.maquina.responder(["systemctl", "--user", "is-active"], servicios.Resultado(3, "".join(f"{e}\n" for e in estados), ""))

    def lanzadas(self, *principio):
        return [paso["orden"] for paso in self.maquina.lanzadas(list(principio))]


class Lanzar(Base):
    def test_crea_su_worktree_con_su_rama_desde_lo_que_hay_ahora(self):
        self.lanzar()
        self.assertEqual(
            self.lanzadas("git", "-C", str(self.repo), "worktree"),
            [["git", "-C", str(self.repo), "worktree", "add", "-b", RAMA, str(self.worktree), "HEAD"]],
        )

    def test_es_una_unidad_de_systemd_con_su_tope_que_ejecuta_opencode_sin_nadie_delante(self):
        self.lanzar()
        (orden,) = self.lanzadas("systemd-run")
        suya = self.carpeta / "0a1b2c3d"
        self.assertEqual(orden[:7], ["systemd-run", "--user", "--quiet", "--collect", "--unit=managents-opencode-0a1b2c3d",
                                     "--description=ManAgents · agente 0a1b2c3d de OpenCode", f"--working-directory={self.worktree}"])
        for propiedad in ("RuntimeMaxSec=1200", "TimeoutStopSec=5", f"StandardOutput=file:{suya / 'sucesos.jsonl'}",
                          f"StandardError=file:{suya / 'errores.txt'}"):
            self.assertIn(propiedad, orden)
        self.assertIn(f"--setenv=MANAGENTS_FIN={suya / 'fin'}", orden)
        fin = orden.index("--")
        self.assertEqual(
            orden[fin + 1 : -1],
            ["/bin/sh", "-c", oa.CON_REINTENTO, "sh", "opencode", "run", "--auto", "--format", "json", "--title", "auto · Demo · Añadir prueba de la cola",
             "--dir", str(self.worktree), "-m", MODELO],
        )
        self.assertEqual(orden[-1], agentes.encargo(self.proyecto, self.tarea))

    def arrancar(self, *intentos):
        """Ejecuta el guion de la unidad con un `opencode` que en cada intento hace lo que se le diga: (sucesos, error,
        código). Devuelve el código y cuántas veces lo intentó."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            for numero, (sucesos, error, codigo) in enumerate(intentos):
                (tmp / f"{numero}.sh").write_text(f"printf %s {shlex.quote(sucesos)}\nprintf %s {shlex.quote(error)} >&2\nexit {codigo}\n")
            falso = tmp / "opencode"
            falso.write_text(f'#!/bin/sh\n[ "$1 $2" = \'run di «hola $HOME»\' ] || exit 99\nn=$(cat {tmp}/n 2>/dev/null || echo 0)\necho $((n+1)) > {tmp}/n\n. {tmp}/$n.sh\n')
            (tmp / "sleep").write_text("#!/bin/sh\n")  # sin esperas
            falso.chmod(0o755)
            (tmp / "sleep").chmod(0o755)
            with open(tmp / "sucesos.jsonl", "w") as salida, open(tmp / "errores.txt", "w") as errores:
                resultado = subprocess.run(
                    ["/bin/sh", "-c", oa.CON_REINTENTO.replace("$$", "$"), "sh", str(falso), "run", "di «hola $HOME»"],
                    stdout=salida, stderr=errores, timeout=20,
                    env={"PATH": f"{tmp}:/usr/bin:/bin", "MANAGENTS_FIN": str(tmp / "fin")},
                )
            return resultado.returncode, int((tmp / "n").read_text())

    BLOQUEADA = ("", "Error: Unexpected error\n\ndatabase is locked\n", 1)

    def test_si_la_base_de_opencode_estaba_bloqueada_al_arrancar_lo_vuelve_a_intentar(self):
        self.assertEqual(self.arrancar(self.BLOQUEADA, self.BLOQUEADA, ("{}\n", "", 0)), (0, 3))
        self.assertEqual(self.arrancar(*[self.BLOQUEADA] * 9), (1, 6))  # y no sin fin

    def test_solo_reintenta_ese_fallo_y_si_no_llego_a_empezar(self):
        self.assertEqual(self.arrancar(("{}\n", "", 0)), (0, 1))
        self.assertEqual(self.arrancar(("", "Error: Model not found\n", 1)), (1, 1))
        self.assertEqual(self.arrancar(("{}\n", "database is locked\n", 1)), (1, 1))  # a medias: repetiría lo hecho
        self.assertEqual(self.arrancar(self.BLOQUEADA, ("", "Error: Model not found\n", 7)), (7, 2))
        self.assertEqual(self.arrancar(("", "database is locked\n", 0)), (0, 1))

    def test_al_pararse_systemd_apunta_como_acabo_en_su_carpeta(self):
        self.lanzar()
        (orden,) = self.lanzadas("systemd-run")
        self.assertIn("ExecStopPost=/bin/sh -c 'echo \"$$SERVICE_RESULT $$EXIT_CODE $$EXIT_STATUS\" > \"$$MANAGENTS_FIN\"'", orden)

    def test_lleva_el_entorno_que_necesita_opencode_y_nada_mas(self):
        self.lanzar()
        (orden,) = self.lanzadas("systemd-run")
        variables = [o.split("=", 2)[1] for o in orden if o.startswith("--setenv=")]
        self.assertEqual(variables, ["MANAGENTS_FIN", "MANAGENTS_CASA", "PATH", "HOME", "XDG_DATA_HOME", "OPENCODE_CONFIG_CONTENT"])
        self.assertIn("--setenv=PATH=/usr/bin", orden)
        self.assertIn("--setenv=HOME=/home/x", orden)

    def test_sus_instrucciones_las_skills_de_la_boveda_y_sus_permisos(self):
        self.lanzar()
        (orden,) = self.lanzadas("systemd-run")
        (contenido,) = [o.split("=", 2)[2] for o in orden if o.startswith("--setenv=OPENCODE_CONFIG_CONTENT=")]
        conf = json.loads(contenido)
        (fichero,) = conf["instructions"]
        texto = Path(fichero).read_text(encoding="utf-8")
        self.assertIn("## Agente autónomo", texto)
        self.assertIn(f"en la rama `{RAMA}`", texto)
        self.assertIn("Tienes 20 minutos", texto)
        self.assertEqual(conf["skills"], [str(self.raiz / "Boveda" / "Agente" / "Skills")])
        bash = conf["permission"]["bash"]
        self.assertEqual(list(bash)[0], "*")  # la última regla que encaja manda: las negadas van después
        self.assertEqual({p: a for p, a in bash.items() if a == "deny"}, dict.fromkeys(oa.NEGADAS, "deny"))
        self.assertEqual(
            conf["permission"]["external_directory"],
            {"*": "deny", f"{self.raiz / 'Boveda'}/*": "allow", f"{self.raiz / 'datos' / 'agentes'}/*": "allow", "/tmp/*": "allow"},
        )

    def test_todo_el_disco_es_de_solo_lectura_menos_lo_suyo(self):
        """Lo que las reglas de OpenCode no ven (`echo x > fuera`, un guion) lo para la unidad."""
        self.lanzar()
        (orden,) = self.lanzadas("systemd-run")
        # Sin ProtectHome, `strict` deja /home escribible.
        self.assertIn("ProtectSystem=strict", orden)
        self.assertIn("ProtectHome=read-only", orden)
        (escribibles,) = [o.split("=", 1)[1] for o in orden if o.startswith("ReadWritePaths=")]
        self.assertEqual(
            shlex.split(escribibles),
            [str(self.worktree), str(self.git_comun), str(self.raiz / "Boveda"), str(self.raiz / "datos" / "agentes"),
             str(self.carpeta / "0a1b2c3d"), "/tmp", f"-{self.datos_opencode}", "-/home/x/.local/share/opencode",
             "-/home/x/.local/state/opencode", "-/home/x/.cache", "-/home/x/.npm", "-/home/x/.m2/repository", "-/home/x/.m2/wrapper"],
        )
        self.assertNotIn(str(self.repo), shlex.split(escribibles))

    def test_no_ve_la_llave_del_panel(self):
        """Con ella podría abrir desde el panel una sesión que no lleva este aislamiento."""
        self.agentes.entorno["XDG_RUNTIME_DIR"] = str(self.raiz)
        self.lanzar()
        (orden,) = self.lanzadas("systemd-run")
        self.assertIn(f'InaccessiblePaths="{self.raiz / "managents"}"', orden)
        self.assertTrue((self.raiz / "managents").is_dir())  # una carpeta que no está no se puede ocultar

    def test_si_el_disco_no_queda_de_solo_lectura_no_arranca(self):
        """systemd se salta el aislamiento sin avisar cuando no puede ponerlo: se mira antes de empezar."""
        self.lanzar()
        (orden,) = self.lanzadas("systemd-run")
        self.assertIn("ExecStartPre=/bin/sh -c '! test -w \"$$MANAGENTS_CASA\"'", orden)
        self.assertIn(f"--setenv=MANAGENTS_CASA={pwd.getpwuid(os.getuid()).pw_dir}", orden)

    def test_una_ruta_con_espacios_y_comillas_es_una_sola(self):
        self.assertEqual(oa.lista_de_rutas(["/a b/c", '-/d"e\\f']), '"/a b/c" "-/d\\"e\\\\f"')

    def test_si_no_se_sabe_donde_guarda_git_sus_commits_no_se_crea_nada(self):
        self.maquina.responder(
            ["git", "-C", str(self.repo), "rev-parse", "--path-format=absolute"], servicios.Resultado(128, "", "fatal: no es un repo")
        )
        with self.assertRaisesRegex(FalloDeHerramienta, "dónde guarda git sus commits: fatal: no es un repo"):
            self.lanzar()
        self.assertEqual(self.lanzadas("git", "-C", str(self.repo), "worktree"), [])

    def test_apunta_lo_que_sabe_de_el_y_devuelve_lo_que_necesita_el_panel(self):
        lanzado = self.lanzar()
        self.assertEqual(
            lanzado,
            {
                "id": "0a1b2c3d", "tope": 20, "modelo": MODELO,
                "afirmaciones": str(self.raiz / "datos" / "agentes" / f"Demo-2026-12-21-1720-{NOMBRE}.afirmaciones.json"),
                "informe": str(self.notas / "Informes" / f"2026-12-21-1720-{NOMBRE}.md"),
            },
        )
        apunte = json.loads((self.carpeta / "0a1b2c3d" / "agente.json").read_text(encoding="utf-8"))
        self.assertEqual(
            {clave: apunte[clave] for clave in ("ruta", "worktree", "rama", "base", "rama_original", "modelo", "tope", "desde")},
            {"ruta": str(self.repo), "worktree": str(self.worktree), "rama": RAMA, "base": BASE, "rama_original": "main",
             "modelo": MODELO, "tope": 20, "desde": DESDE},
        )

    def test_no_repite_el_identificador_de_otro_agente(self):
        informe.apuntar(self.configuracion.datos, "0a1b2c3d", {"proyecto": "Demo"})  # uno de Claude Code
        self.apuntado("11112222")
        self.ids[:] = ["0a1b2c3d", "11112222", "33334444"]
        self.assertEqual(self.lanzar()["id"], "33334444")

    def test_solo_toma_tareas_abiertas_marcadas_con_auto(self):
        (self.notas / "Tareas.md").write_text("- [ ] Sin etiqueta\n", encoding="utf-8")
        (tarea,) = boveda.leer_tareas(boveda.leer(self.notas / "Tareas.md"))
        with self.assertRaisesRegex(FalloDeHerramienta, "solo toma tareas abiertas marcadas con #auto"):
            self.agentes.lanzar(self.proyecto, self.configuracion, tarea, MODELO)
        self.assertEqual(self.maquina.ordenes, [])

    def test_sin_modelo_no_se_lanza(self):
        with self.assertRaisesRegex(FalloDeHerramienta, "OpenCode no tiene modelo"):
            self.agentes.lanzar(self.proyecto, self.configuracion, self.tarea, None)
        self.assertEqual(self.maquina.ordenes, [])

    def test_si_la_tarea_ya_tiene_worktree_no_lanza_otro(self):
        self.worktree.mkdir(parents=True)
        with self.assertRaisesRegex(FalloDeHerramienta, "ya tiene el worktree de un agente anterior"):
            self.lanzar()
        self.assertEqual(self.maquina.ordenes, [])

    def test_si_git_no_crea_el_worktree_no_arranca_nada(self):
        self.maquina.responder(["git", "-C", str(self.repo), "worktree", "add"], servicios.Resultado(128, "", "fatal: a branch named 'x' already exists"))
        with self.assertRaisesRegex(FalloDeHerramienta, "No se pudo crear su worktree: fatal: a branch named"):
            self.lanzar()
        self.assertEqual(self.lanzadas("systemd-run"), [])
        self.assertFalse(self.carpeta.exists())

    def test_si_no_arranca_la_unidad_deshace_el_worktree_y_la_rama(self):
        self.maquina.responder(["systemd-run"], servicios.Resultado(1, "", "Failed to start transient service unit"))
        with self.assertRaisesRegex(FalloDeHerramienta, "No se pudo arrancar su unidad de systemd: Failed to start"):
            self.lanzar()
        self.assertEqual(
            self.lanzadas("git", "-C", str(self.repo), "worktree", "remove") + self.lanzadas("git", "-C", str(self.repo), "branch"),
            [["git", "-C", str(self.repo), "worktree", "remove", "--force", str(self.worktree)],
             ["git", "-C", str(self.repo), "branch", "-D", RAMA]],
        )
        self.assertEqual(list(self.carpeta.iterdir()), [])


class Lista(Base):
    def test_su_estado_sale_de_su_unidad_y_de_como_acabo(self):
        for identificador, desde in (("aaaa0001", 1), ("aaaa0002", 2), ("aaaa0003", 3), ("aaaa0004", 4)):
            self.apuntado(identificador, desde=DESDE + desde, worktree=str(self.worktree.with_name(identificador)))
        self.acabo("aaaa0002", "success exited 0\n")
        self.acabo("aaaa0003", "timeout killed KILL\n")
        self.activos("active", "inactive", "inactive", "inactive")
        lista = self.agentes.listar(self.proyecto)
        self.assertEqual(
            [(a["id"], a["estado"], a["vivo"]) for a in lista],
            [("aaaa0004", "parado", False), ("aaaa0003", "parado", False), ("aaaa0002", "terminado", False), ("aaaa0001", "trabajando", True)],
        )
        (orden,) = self.lanzadas("systemctl", "--user", "is-active")
        self.assertEqual(orden[3:], [f"managents-opencode-aaaa000{n}" for n in (1, 2, 3, 4)])

    def test_lo_que_el_panel_pinta_de_cada_uno(self):
        self.apuntado()
        crear_base(self.datos_opencode, [{"id": SES, "directory": str(self.worktree)}], esquema=ESQUEMA_1_19_6 + PARTES)
        self.acabo("0a1b2c3d", "success exited 0\n")
        self.activos("inactive")
        (agente,) = self.agentes.listar(self.proyecto)
        self.assertEqual(
            agente,
            {"id": "0a1b2c3d", "nombre": "auto · Demo · Añadir prueba de la cola", "tarea": "Añadir prueba de la cola",
             "auto": True, "estado": "terminado", "vivo": False, "desde": "2026-12-21T16:20:00.000Z", "rama": RAMA,
             "sesion": SES, "adjuntable": True},
        )

    def test_mientras_trabaja_no_se_adjunta(self):
        self.apuntado()
        crear_base(self.datos_opencode, [{"id": SES, "directory": str(self.worktree)}], esquema=ESQUEMA_1_19_6 + PARTES)
        self.activos("active")
        (agente,) = self.agentes.listar(self.proyecto)
        self.assertEqual((agente["sesion"], agente["adjuntable"]), (SES, False))

    def test_solo_los_del_proyecto(self):
        self.apuntado("aaaa0001")
        self.apuntado("aaaa0002", ruta=str(self.raiz / "Projects" / "Otro"))
        (self.carpeta / "no-es-un-id").mkdir()
        self.activos("inactive")
        self.assertEqual([a["id"] for a in self.agentes.listar(self.proyecto)], ["aaaa0001"])

    def test_sin_agentes_no_pregunta_a_systemd(self):
        self.assertEqual(self.agentes.listar(self.proyecto), [])
        self.assertEqual(self.maquina.ordenes, [])

    def test_si_systemctl_no_dice_como_estan_se_cuenta(self):
        self.apuntado()
        self.maquina.responder(["systemctl"], servicios.Resultado(1, "", "Failed to connect to bus"))
        with self.assertRaisesRegex(FalloDeHerramienta, "systemctl no ha dicho cómo están los agentes: Failed to connect to bus"):
            self.agentes.listar(self.proyecto)


class Parar(Base):
    def test_lo_mata_al_momento_y_espera_a_que_deje_de_estar_activo(self):
        self.apuntado()
        self.maquina.responder(["systemctl", "--user", "is-active"], [
            servicios.Resultado(0, "deactivating\n", ""), servicios.Resultado(3, "inactive\n", "")
        ])
        self.agentes.parar(self.proyecto, "0a1b2c3d")
        self.assertEqual(self.lanzadas("systemctl", "--user", "kill"), [["systemctl", "--user", "kill", "--signal=KILL", "managents-opencode-0a1b2c3d"]])
        self.assertEqual(len(self.lanzadas("systemctl", "--user", "is-active")), 2)
        self.assertEqual(self.esperas, [oa._PAUSA])

    def test_si_systemd_no_lo_mata_se_cuenta(self):
        self.apuntado()
        self.maquina.responder(["systemctl", "--user", "kill"], servicios.Resultado(1, "", "Failed to kill unit"))
        with self.assertRaisesRegex(FalloDeHerramienta, "Failed to kill unit"):
            self.agentes.parar(self.proyecto, "0a1b2c3d")

    def test_solo_los_suyos(self):
        self.apuntado(ruta=str(self.raiz / "Projects" / "Otro"))
        for identificador, motivo in (("0a1b2c3d", "no tiene ese agente de OpenCode"), ("../x", "no es el identificador")):
            with self.subTest(identificador=identificador), self.assertRaisesRegex(FalloDeHerramienta, motivo):
                self.agentes.parar(self.proyecto, identificador)
        self.assertEqual(self.maquina.ordenes, [])


class Borrar(Base):
    def setUp(self):
        super().setUp()
        self.worktree.mkdir(parents=True)
        self.apuntado()
        self.activos("inactive")
        self.repo_git = ["git", "-C", str(self.repo)]

    def contiene(self, *ramas):
        refs = "".join(f"refs/heads/{rama}\n" for rama in ramas)
        self.maquina.responder([*self.repo_git, "for-each-ref"], servicios.Resultado(0, refs, ""))

    def test_con_sus_commits_en_otra_rama_y_sin_cambios_quita_worktree_rama_y_lo_apuntado(self):
        self.contiene(RAMA, "main")
        self.agentes.borrar(self.proyecto, "0a1b2c3d")
        self.assertEqual(
            self.lanzadas(*self.repo_git, "worktree") + self.lanzadas(*self.repo_git, "branch"),
            [[*self.repo_git, "worktree", "remove", str(self.worktree)], [*self.repo_git, "branch", "-D", RAMA]],
        )
        self.assertEqual(self.lanzadas("git", "-C", str(self.worktree)), [["git", "-C", str(self.worktree), "status", "--porcelain", "--untracked-files=all"]])
        self.assertFalse((self.carpeta / "0a1b2c3d").exists())

    def test_si_su_rama_tiene_commits_que_no_estan_en_otra_no_se_borra(self):
        self.contiene(RAMA)
        with self.assertRaisesRegex(FalloDeHerramienta, f"Su rama `{RAMA}` tiene commits que no están en ninguna otra rama"):
            self.agentes.borrar(self.proyecto, "0a1b2c3d")
        self.assertEqual(self.lanzadas(*self.repo_git, "worktree"), [])
        self.assertTrue((self.carpeta / "0a1b2c3d").exists())

    def test_si_su_worktree_tiene_cambios_sin_commit_no_se_borra(self):
        self.contiene(RAMA, "main")
        self.maquina.responder(["git", "-C", str(self.worktree), "status"], servicios.Resultado(0, "?? nuevo.py\n", ""))
        with self.assertRaisesRegex(FalloDeHerramienta, "tiene cambios sin commit"):
            self.agentes.borrar(self.proyecto, "0a1b2c3d")
        self.assertEqual(self.lanzadas(*self.repo_git, "worktree"), [])

    def test_si_sigue_trabajando_no_se_toca(self):
        self.activos("active")
        with self.assertRaisesRegex(FalloDeHerramienta, "Sigue trabajando: páralo antes de borrarlo"):
            self.agentes.borrar(self.proyecto, "0a1b2c3d")
        self.assertEqual(self.lanzadas("git"), [])

    def test_si_ya_no_estan_ni_su_rama_ni_su_worktree_solo_queda_lo_apuntado(self):
        self.worktree.rmdir()
        self.maquina.responder([*self.repo_git, "rev-parse", "--verify"], servicios.Resultado(1, "", ""))
        self.agentes.borrar(self.proyecto, "0a1b2c3d")
        self.assertEqual(self.lanzadas(*self.repo_git, "worktree"), [[*self.repo_git, "worktree", "prune"]])
        self.assertEqual(self.lanzadas(*self.repo_git, "branch"), [])
        self.assertFalse((self.carpeta / "0a1b2c3d").exists())


class BorrarSesion(Base):
    def setUp(self):
        super().setUp()
        crear_base(self.datos_opencode, [
            {"id": SES, "directory": str(self.worktree)},
            {"id": "ses_ajena0000000000", "directory": str(self.raiz / "Projects" / "Otro")},
        ], esquema=ESQUEMA_1_19_6 + PARTES)

    def test_borra_con_opencode_la_de_un_worktree_del_proyecto(self):
        self.assertTrue(self.agentes.borrar_sesion(self.proyecto, SES))
        self.assertEqual(self.lanzadas("opencode"), [["opencode", "session", "delete", SES]])

    def test_la_de_otro_proyecto_no(self):
        with self.assertRaisesRegex(FalloDeHerramienta, "Esa conversación no es de «Demo»"):
            self.agentes.borrar_sesion(self.proyecto, "ses_ajena0000000000")
        self.assertEqual(self.lanzadas("opencode"), [])

    def test_la_que_ya_no_esta_no_se_cuenta_como_borrada(self):
        self.assertFalse(self.agentes.borrar_sesion(self.proyecto, "ses_noesta000000000"))
        self.maquina.responder(["opencode", "session"], servicios.Resultado(1, "", "Error: Session not found: " + SES))
        self.assertFalse(self.agentes.borrar_sesion(self.proyecto, SES))

    def test_si_opencode_no_la_borra_se_cuenta(self):
        self.maquina.responder(["opencode", "session"], servicios.Resultado(1, "", "Error: database is locked"))
        with self.assertRaisesRegex(FalloDeHerramienta, "database is locked"):
            self.agentes.borrar_sesion(self.proyecto, SES)


class LoQueHizo(Base):
    MS = int(DESDE * 1000)

    def setUp(self):
        super().setUp()
        crear_base(self.datos_opencode, [{"id": SES, "directory": str(self.worktree)}], esquema=ESQUEMA_1_19_6 + PARTES)
        poner_partes(self.datos_opencode, [
            ("msg_1", "user", self.MS + 1000, self.MS + 1000, {"type": "text", "text": "Tarea de Tareas.md: «Añadir…»"}),
            ("msg_2", "assistant", self.MS + 2000, self.MS + 2000, {"type": "text", "text": "Empiezo por las pruebas."}),
            ("msg_2", "assistant", self.MS + 3000, self.MS + 4000,
             {"type": "tool", "tool": "bash", "state": {"status": "completed", "input": {"command": "python3 -m unittest"},
                                                        "metadata": {"output": "OK\n", "exit": 0}}}),
            ("msg_2", "assistant", self.MS + 5000, self.MS + 5000,
             {"type": "tool", "tool": "bash", "state": {"status": "error", "input": {"command": "git push"}, "error": "The user has specified a rule"}}),
            ("msg_2", "assistant", self.MS + 6000, self.MS + 6000, {"type": "step-finish", "reason": "stop", "cost": 0.1}),
        ])

    def test_la_transcripcion_sale_de_su_base_y_lo_demas_de_lo_apuntado(self):
        self.apuntado()
        self.acabo("0a1b2c3d", "success exited 0\n", cuando=DESDE + 7)
        t = self.agentes.transcripcion(SES)
        self.assertEqual([(e.orden, e.resultado) for e in t.ordenes], [("python3 -m unittest", informe.BIEN), ("git push", informe.ERROR)])
        self.assertEqual((t.base, t.rama, t.worktree, t.rama_original), (BASE, RAMA, str(self.worktree), "main"))
        self.assertEqual((t.duracion, t.coste, t.turno_acabado), (7.0, 0.1, True))

    def test_sin_lo_apuntado_queda_lo_de_la_base(self):
        t = self.agentes.transcripcion(SES)
        self.assertEqual((len(t.ordenes), t.rama, t.duracion), (2, None, None))

    def test_si_ya_no_esta_no_hay_transcripcion(self):
        self.assertIsNone(self.agentes.transcripcion("ses_noesta000000000"))
        self.assertIsNone(self.agentes.transcripcion("no-es-de-opencode"))

    def test_el_registro_dice_el_encargo_lo_que_fue_diciendo_y_lo_que_uso(self):
        lineas = [linea.split("] ", 1)[1] for linea in self.agentes.registro(SES).splitlines()]
        self.assertEqual(
            lineas,
            ["Encargo: Tarea de Tareas.md: «Añadir…»", "Empiezo por las pruebas.", "▸ bash: python3 -m unittest",
             "▸ bash: git push", "✗ The user has specified a rule"],
        )


class Adjuntar(Base):
    def setUp(self):
        super().setUp()
        self.apuntado()
        crear_base(self.datos_opencode, [{"id": SES, "directory": str(self.worktree)}], esquema=ESQUEMA_1_19_6 + PARTES)

    def test_abre_su_sesion_en_su_worktree_con_su_modelo(self):
        self.activos("inactive")
        self.assertEqual(self.agentes.orden_de_adjuntar("0a1b2c3d"), ["opencode", "-m", MODELO, "-s", SES, str(self.worktree)])

    def test_mientras_trabaja_no(self):
        self.activos("active")
        with self.assertRaisesRegex(FalloDeHerramienta, "Sigue trabajando: su sesión se puede abrir cuando acabe"):
            self.agentes.orden_de_adjuntar("0a1b2c3d")


class LaBaseParaLosAgentes(Base):
    def setUp(self):
        super().setUp()
        otro = self.worktree.with_name("auto-otra")
        crear_base(self.datos_opencode, [
            {"id": "ses_vieja000000000", "directory": str(self.worktree), "time_created": 1},
            {"id": SES, "directory": str(self.worktree), "time_created": 5},
            {"id": "ses_hija0000000000", "directory": str(self.worktree), "time_created": 9, "parent_id": SES},
            {"id": "ses_otra0000000000", "directory": str(otro), "time_created": 2},
            {"id": "ses_repo0000000000", "directory": str(self.repo), "time_created": 3},
            {"id": "ses_vecina00000000", "directory": str(self.repo / ".claude" / "worktrees-viejos"), "time_created": 4},
        ], esquema=ESQUEMA_1_19_6 + PARTES)

    def test_la_sesion_de_un_worktree_es_la_ultima_de_primer_nivel(self):
        from managents.herramientas import opencode_base
        self.assertEqual(opencode_base.ultima_de_la_carpeta(self.datos_opencode, self.worktree), SES)
        self.assertIsNone(opencode_base.ultima_de_la_carpeta(self.datos_opencode, self.raiz / "nada"))
        self.assertEqual(opencode_base.carpeta_de_sesion(self.datos_opencode, SES), str(self.worktree))
        self.assertIsNone(opencode_base.carpeta_de_sesion(self.datos_opencode, "ses_noesta00000000"))

    def test_las_carpetas_de_los_worktrees_y_no_la_del_repo(self):
        from managents.herramientas import opencode_base
        raiz = self.repo / ".claude" / "worktrees"
        self.assertEqual(opencode_base.carpetas_bajo(self.datos_opencode, raiz), [str(self.worktree), str(raiz / "auto-otra")])

    def test_una_parte_que_no_es_json_no_tumba_las_demas(self):
        from managents.herramientas import opencode_base
        poner_partes(self.datos_opencode, [("msg_1", "assistant", 10, 20, {"type": "text", "text": "hola"})])
        with contextlib.closing(sqlite3.connect(self.datos_opencode / "opencode.db")) as base, base:
            base.execute("INSERT INTO part VALUES ('prt_roto', 'msg_1', ?, 30, 30, 'no es json')", (SES,))
        self.assertEqual(
            opencode_base.partes_de(self.datos_opencode, SES), [(10, 20, {"type": "text", "text": "hola"}, "assistant"), (30, 30, None, "assistant")]
        )

    def test_sin_base_no_hay_nada_y_con_otro_esquema_se_dice(self):
        from managents.herramientas import opencode_base
        self.assertEqual(opencode_base.partes_de(self.raiz / "sin", SES), [])
        (self.datos_opencode / "opencode.db").unlink()
        crear_base(self.datos_opencode, esquema="CREATE TABLE session (id text);")
        with self.assertRaisesRegex(FalloDeHerramienta, "No se pudo leer lo que hizo la sesión de OpenCode"):
            opencode_base.partes_de(self.datos_opencode, SES)


class SinCarpeta(Base):
    def test_sin_donde_apuntarlos_no_tiene_agentes_ni_lanza_ninguno(self):
        sin = oa.AgentesDeOpenCode(None, datos=self.datos_opencode, ejecutar=self.maquina.ejecutar, camino="/usr/bin")
        self.assertEqual(sin.listar(self.proyecto), [])
        with self.assertRaisesRegex(FalloDeHerramienta, "no le ha dado a OpenCode dónde apuntar sus agentes"):
            sin.lanzar(self.proyecto, self.configuracion, self.tarea, MODELO)
        self.assertEqual(self.maquina.ordenes, [])
        self.assertIsNone(OpenCode(MODELO).encargado.carpeta)


class ElPanel(ConServidor):
    """El panel con agentes de Claude Code y de OpenCode a la vez."""

    AUTO = "Tercera, para el agente #auto"
    CORTO = "cb35fa6e"
    WORKTREE = "auto-tercera-para-el-agente"

    def setUp(self):
        super().setUp()
        (self.notas / "Tareas.md").write_text(TAREAS + f"- [ ] {self.AUTO}\n", encoding="utf-8")
        self.linea = (self.notas / "Tareas.md").read_text(encoding="utf-8").splitlines().index(f"- [ ] {self.AUTO}")
        de_claude = {
            "pid": 20831, "id": self.CORTO, "cwd": str(self.repo / ".claude" / "worktrees" / "otra"), "kind": "background",
            "startedAt": 1794520737284, "sessionId": ID, "name": "auto · Demo · Otra", "status": "busy", "state": "working",
        }
        self.maquina.responder(["claude", "agents"], servicios.Resultado(0, json.dumps([de_claude]), ""))
        self.maquina.responder(["claude", "--bg"], servicios.Resultado(0, f"backgrounded · {self.CORTO} · auto · Demo · x\n", ""))
        self.maquina.responder(
            ["git", "-C", str(self.repo), "rev-parse", "--path-format=absolute"], servicios.Resultado(0, f"{self.repo}/.git\n", "")
        )
        self.worktree = self.repo / ".claude" / "worktrees" / self.WORKTREE
        self.datos_opencode = self.configuracion.datos.parent / "opencode"
        crear_base(self.datos_opencode, [{"id": SES, "directory": str(self.worktree), "cost": 0.3}], esquema=ESQUEMA_1_19_6 + PARTES)
        self.carpeta = self.configuracion.datos / "opencode-agentes"
        encargado = oa.AgentesDeOpenCode(
            self.carpeta, datos=self.datos_opencode, ejecutar=self.maquina.ejecutar, entorno={}, camino="/usr/bin",
            reloj=lambda: DESDE, nuevo_id=lambda: "0a1b2c3d", dormir=lambda segundos: None,
        )
        self.panel.otras = {"opencode": OpenCode(MODELO, datos=self.datos_opencode, encargado=encargado)}

    def de_opencode(self, estado="inactive", fin="success exited 0\n"):
        """Un agente de OpenCode ya lanzado sobre la tarea `#auto`."""
        suya = self.carpeta / "0a1b2c3d"
        suya.mkdir(parents=True)
        apunte = {
            "id": "0a1b2c3d", "proyecto": "Demo", "ruta": str(self.repo), "worktree": str(self.worktree),
            "rama": f"worktree-{self.WORKTREE}", "base": BASE, "rama_original": "main",
            "nombre": "auto · Demo · Tercera, para el agente", "tarea": "Tercera, para el agente", "modelo": MODELO,
            "tope": 30, "desde": DESDE,
        }
        (suya / "agente.json").write_text(json.dumps(apunte), encoding="utf-8")
        if fin:
            (suya / "fin").write_text(fin, encoding="utf-8")
        self.maquina.responder(["systemctl", "--user", "is-active"], servicios.Resultado(0 if estado == "active" else 3, f"{estado}\n", ""))

    def lanzar(self, **cambios):
        return self.pedir("POST", "/api/agente", {"proyecto": "Demo", "accion": "lanzar", "linea": self.linea, "texto": self.AUTO, **cambios})

    def test_la_lista_trae_los_de_las_dos_cada_uno_con_su_herramienta(self):
        self.de_opencode()
        _, datos = self.pedir("GET", "/api/agentes?nombre=Demo")
        self.assertEqual(
            [(a["id"], a["herramienta"], a["estado"], a["adjuntable"]) for a in datos["agentes"]],
            [("0a1b2c3d", "opencode", "terminado", True), (self.CORTO, "claude-code", "trabajando", True)],
        )

    def test_se_elige_la_herramienta_con_el_modelo_y_por_defecto_la_de_siempre(self):
        self.configuracion.modelo_agente = "sonnet"
        _, datos = self.pedir("GET", "/api/agentes?nombre=Demo")
        self.assertEqual(
            [(m["id"], m["herramienta"], m["defecto"]) for m in datos["modelos"]],
            [("fable", "claude-code", False), ("opus", "claude-code", False), ("sonnet", "claude-code", True),
             ("haiku", "claude-code", False), (None, "opencode", False)],
        )
        self.assertEqual(datos["modelos"][-1]["nombre"], MODELO)

    def test_lanzar_con_opencode_lo_lanza_opencode_y_lo_apunta(self):
        self.maquina.responder(["systemctl", "--user", "is-active"], servicios.Resultado(0, "active\n", ""))
        estado, datos = self.lanzar(herramienta="opencode")
        self.assertEqual((estado, datos["id"], datos["modelo"]), (200, "0a1b2c3d", MODELO))
        (orden,) = [paso["orden"] for paso in self.maquina.lanzadas(["systemd-run"])]
        self.assertIn("--unit=managents-opencode-0a1b2c3d", orden)
        self.assertEqual(self.maquina.lanzadas(["claude", "--bg"]), [])
        apunte = informe.leer_apunte(self.configuracion.datos, "0a1b2c3d")
        self.assertEqual((apunte["herramienta"], apunte["modelo"], apunte["tarea"]), ("opencode", MODELO, "Tercera, para el agente"))
        self.assertEqual([a["herramienta"] for a in datos["agentes"]], ["opencode", "claude-code"])

    def test_sin_decir_herramienta_lo_lanza_la_de_siempre(self):
        estado, _ = self.lanzar()
        self.assertEqual(estado, 200)
        self.assertEqual(len(self.maquina.lanzadas(["claude", "--bg"])), 1)
        # El único `systemd-run` es el tope de Claude Code.
        self.assertEqual([p["orden"][4] for p in self.maquina.lanzadas(["systemd-run"])], [f"--unit=managents-tope-{self.CORTO}"])

    def test_con_opencode_no_se_elige_otro_modelo(self):
        estado, datos = self.lanzar(herramienta="opencode", modelo="sonnet")
        self.assertEqual((estado, datos["error"]), (400, "Ese modelo no está entre los que puede usar el agente."))
        self.assertEqual(self.maquina.lanzadas(["systemd-run"]), [])

    def test_una_herramienta_que_no_lanza_agentes_no(self):
        estado, datos = self.lanzar(herramienta="codex")
        self.assertEqual((estado, datos["error"]), (400, "Esa herramienta no lanza agentes en este equipo."))

    def test_parar_uno_de_opencode_lo_para_su_unidad(self):
        self.de_opencode(estado="active", fin=None)
        estado, _ = self.pedir("POST", "/api/agente", {"proyecto": "Demo", "accion": "parar", "id": "0a1b2c3d"})
        self.assertEqual(estado, 200)
        self.assertEqual(len(self.maquina.lanzadas(["systemctl", "--user", "kill", "--signal=KILL", "managents-opencode-0a1b2c3d"])), 1)
        self.assertEqual(self.maquina.lanzadas(["claude", "stop"]), [])
        self.assertTrue(informe.leer_apunte(self.configuracion.datos, "0a1b2c3d")["parado_a_mano"])

    def test_su_registro_y_su_informe_salen_de_su_base(self):
        self.de_opencode()
        ms = int(DESDE * 1000)
        poner_partes(self.datos_opencode, [
            ("msg_1", "assistant", ms + 1000, ms + 1000, {"type": "tool", "tool": "skill", "state": {"status": "completed", "input": {"name": "escribir-y-verificar-codigo"}}}),
            ("msg_1", "assistant", ms + 2000, ms + 3000,
             {"type": "tool", "tool": "bash", "state": {"status": "completed", "input": {"command": "python3 -m unittest"}, "metadata": {"output": "OK", "exit": 0}}}),
            ("msg_1", "assistant", ms + 4000, ms + 4000, {"type": "step-finish", "reason": "stop", "cost": 0.3}),
        ])
        _, datos = self.pedir("GET", "/api/agente?nombre=Demo&id=0a1b2c3d")
        self.assertIn("▸ bash: python3 -m unittest", datos["registro"])
        _, datos = self.pedir("GET", "/api/informe?nombre=Demo&id=0a1b2c3d")
        self.assertIn("- **Skills que cargó:** `escribir-y-verificar-codigo`", datos["informe"])
        self.assertIn("- **Órdenes:** 1; todas acabaron con código 0.", datos["informe"])
        self.assertIn("Terminó su turno solo.", datos["informe"])

    def test_borrar_uno_de_opencode_quita_su_worktree_y_su_conversacion(self):
        self.de_opencode()
        self.worktree.mkdir(parents=True)
        refs = f"refs/heads/worktree-{self.WORKTREE}\nrefs/heads/main\n"
        self.maquina.responder(["git", "-C", str(self.repo), "for-each-ref"], servicios.Resultado(0, refs, ""))
        estado, _ = self.pedir("POST", "/api/agente", {"proyecto": "Demo", "accion": "borrar", "id": "0a1b2c3d"})
        self.assertEqual(estado, 200)
        self.assertEqual(len(self.maquina.lanzadas(["git", "-C", str(self.repo), "worktree", "remove"])), 1)
        self.assertEqual([p["orden"] for p in self.maquina.lanzadas(["opencode"])], [["opencode", "session", "delete", SES]])
        self.assertEqual(self.maquina.lanzadas(["claude", "rm"]), [])
        self.assertFalse((self.carpeta / "0a1b2c3d").exists())
        libro = (self.configuracion.datos / "libro.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertIn(("Demo", "opencode", SES, 0.3), [(l["p"], l["h"], l["s"], l["c"]) for l in map(json.loads, libro)])

    def test_el_coste_de_sus_agentes_va_al_libro_sin_salir_en_la_lista(self):
        _, datos = self.pedir("GET", "/api/proyecto?nombre=Demo")
        self.assertNotIn(SES, [s["id"] for s in datos["sesiones"]])
        libro = (self.configuracion.datos / "libro.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertIn(("Demo", "opencode", SES, 0.3), [(l["p"], l["h"], l["s"], l["c"]) for l in map(json.loads, libro)])


if __name__ == "__main__":
    unittest.main()
