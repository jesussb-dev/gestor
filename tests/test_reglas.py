"""Poner y quitar los controles de un proyecto, con git de verdad y un `claude` que solo dice su versión."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from managents import agentes, boveda, config, guardian, reglas

REGLA = {
    "id": "vetado", "tipo": "contenido", "patron": "PROHIBIDO", "ficheros": ["*.txt"], "motivo": "No.",
    "salta": ["PROHIBIDO"], "no_salta": ["permitido"],
}


class Base(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name).resolve()
        limpio = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        entorno = mock.patch.dict(os.environ, {**limpio, "HOME": str(self.raiz), "GIT_CONFIG_NOSYSTEM": "1"}, clear=True)
        entorno.start()
        self.addCleanup(entorno.stop)
        self.repo = self.raiz / "Projects" / "Demo"
        self.repo.mkdir(parents=True)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "p")
        self.git("config", "user.email", "p@example.invalid")
        self.conf = config.Configuracion(
            boveda=self.raiz / "Boveda", proyectos=self.raiz / "Projects", datos=self.raiz / "datos con espacio", cache=self.raiz / "cache"
        )
        self.skill = reglas.skills(self.conf) / "una"
        self.skill.mkdir(parents=True)
        self.reglas(REGLA)
        self.proyecto = config.Proyecto("Demo", self.repo, self.raiz / "notas", {}, True)
        self.claude = self.raiz / "claude"
        self.version("2.1.357")
        self.controles = reglas.Controles(self.proyecto, self.conf, claude=str(self.claude))
        self.local = self.repo / ".claude" / "settings.local.json"

    def reglas(self, *lista):
        (self.skill / "reglas.json").write_text(json.dumps({"lectura": ["*.sql"], "reglas": list(lista)}))

    def version(self, cual):
        self.claude.write_text(f"#!/bin/sh\necho '{cual} (Claude Code)'\n")
        self.claude.chmod(0o755)

    def git(self, *orden, bien=True):
        hecho = subprocess.run(["git", *orden], cwd=self.repo, capture_output=True, text=True)
        self.assertEqual(hecho.returncode == 0, bien, f"{orden}: {hecho.stderr}")
        return hecho.stdout

    def activar(self):
        self.controles.activar()
        if not self.controles.en_git():
            self.skipTest("este git no admite ganchos en la configuración")

    def confirmar(self, texto, bien=True):
        (self.repo / "a.txt").write_text(texto)
        self.git("add", "a.txt")
        self.git("commit", "-qm", "x", bien=bien)


class Activar(Base):
    def setUp(self):
        super().setUp()
        with contextlib.suppress(reglas.NoSePuede):
            reglas.Controles(self.proyecto, self.conf, claude=str(self.claude)).activar()
        if not self.controles.en_git():
            self.skipTest("este git no admite ganchos en la configuración")
        self.controles.desactivar()

    def test_pone_los_dos_controles_y_git_rechaza_de_verdad(self):
        self.assertEqual((self.controles.en_claude(), self.controles.en_git()), (False, False))
        self.activar()
        self.assertEqual(self.controles.estado(), {"guardian": True, "claude": True, "git": True})
        self.confirmar("PROHIBIDO", bien=False)
        self.confirmar("bien")

    def test_la_orden_del_gancho_de_claude_funciona_tal_como_queda_escrita(self):
        self.activar()
        grupo = json.loads(self.local.read_text())["hooks"]["PreToolUse"][-1]
        self.assertNotIn("matcher", grupo)
        self.assertEqual(grupo["hooks"][0]["onFailure"], "block")
        aviso = {"hook_event_name": "PreToolUse", "session_id": "s", "cwd": str(self.repo), "tool_name": "Write", "tool_input": {"file_path": "a.sql", "content": ""}}
        hecho = subprocess.run(grupo["hooks"][0]["command"], shell=True, input=json.dumps(aviso), capture_output=True, text=True)
        self.assertEqual(json.loads(hecho.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_no_se_ve_en_git_y_al_quitarlo_no_queda_nada(self):
        antes = (self.repo / ".git" / "config").read_text(), boveda.leer(self.repo / ".git" / "info" / "exclude")
        self.activar()
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.controles.desactivar()
        self.assertFalse(self.local.exists())
        self.assertEqual(((self.repo / ".git" / "config").read_text(), boveda.leer(self.repo / ".git" / "info" / "exclude")), antes)
        self.confirmar("PROHIBIDO")

    def test_conserva_los_ajustes_y_los_ganchos_que_hubiera(self):
        suyo = {"permissions": {"allow": ["Bash(ls)"]}, "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "mio"}]}]}}
        self.local.parent.mkdir(exist_ok=True)
        self.local.write_text(json.dumps(suyo))
        (self.repo / ".githooks").mkdir()
        self.git("config", "core.hooksPath", ".githooks")
        self.activar()
        self.controles.activar()  # dos veces no lo duplica
        ahora = json.loads(self.local.read_text())
        self.assertEqual(ahora["permissions"], suyo["permissions"])
        self.assertEqual(ahora["hooks"]["PreToolUse"][0], suyo["hooks"]["PreToolUse"][0])
        self.assertEqual(len(ahora["hooks"]["PreToolUse"]), 2)
        self.assertEqual(self.git("config", "core.hooksPath").strip(), ".githooks")
        self.controles.desactivar()
        self.assertEqual(json.loads(self.local.read_text()), suyo)

    def test_el_estado_ve_que_alguien_los_ha_apagado(self):
        self.activar()
        self.git("config", "hook.managents.enabled", "false")
        self.assertFalse(self.controles.en_git())
        ajustes = json.loads(self.local.read_text())
        self.local.write_text(json.dumps({**ajustes, "disableAllHooks": True}))
        self.assertFalse(self.controles.en_claude())
        del ajustes["hooks"]["PreToolUse"]
        self.local.write_text(json.dumps(ajustes))
        self.assertFalse(self.controles.en_claude())
        (reglas.carpeta(self.conf) / "guardian.py").write_text("")
        self.assertFalse(self.controles.estado()["guardian"])
        reglas.refrescar(self.conf)
        self.assertTrue(self.controles.estado()["guardian"])


class NoActiva(Base):
    def no_puede(self, trozo):
        with self.assertRaisesRegex(reglas.NoSePuede, trozo):
            self.controles.activar()
        self.assertFalse(self.controles.en_git())
        self.assertFalse(self.controles.en_claude())

    def test_con_una_regla_rota(self):
        self.reglas({**REGLA, "salta": ["nada"]})
        self.no_puede("vetado")

    def test_con_un_claude_que_dejaria_pasar_un_fallo(self):
        self.version("2.1.294")
        self.no_puede("2.1.295")

    def test_con_unos_ajustes_que_no_se_entienden_y_no_los_toca(self):
        self.local.parent.mkdir()
        self.local.write_text("{")
        with self.assertRaisesRegex(reglas.NoSePuede, "JSON"):
            self.controles.activar()
        self.assertEqual(self.local.read_text(), "{")

    def test_con_los_ganchos_apagados(self):
        self.local.parent.mkdir()
        self.local.write_text('{"disableAllHooks": true}')
        self.no_puede("disableAllHooks")

    def test_con_los_ajustes_locales_en_el_repo(self):
        self.local.parent.mkdir()
        self.local.write_text("{}")
        self.git("add", ".")
        self.no_puede("está en el repo")

    def test_con_un_git_que_no_los_admite_lo_deshace(self):
        de_verdad = self.controles.ejecutar

        def antiguo(orden, **mas):
            resultado = de_verdad(orden, **mas)
            return type(resultado)(1, "", "") if orden[:3] == ["git", "hook", "list"] else resultado

        self.controles.ejecutar = antiguo
        self.no_puede("git")
        self.assertFalse(self.local.exists())
        self.assertNotIn("managents", self.git("config", "--local", "--list"))


class ElAgente(Base):
    def test_solo_lleva_los_controles_si_el_proyecto_los_tiene(self):
        self.assertIsNone(reglas.ajustes_del_agente(self.proyecto, self.conf))
        reglas.instalar(self.conf)
        self.controles._enganchar_claude({})
        fichero = reglas.ajustes_del_agente(self.proyecto, self.conf)
        orden = json.loads(fichero.read_text())["hooks"]["PreToolUse"][0]["hooks"][0]
        self.assertTrue(orden["command"].endswith("guardian.py' agente"), orden["command"])
        self.assertEqual(orden["onFailure"], "block")

    def test_la_orden_de_lanzamiento_los_pasa(self):
        tarea = boveda.leer_tareas("- [ ] Algo #auto\n")[0]
        orden = agentes.orden_de_lanzamiento(self.proyecto, self.conf, tarea, Path("/r.md"), ajustes=Path("/a.json"))
        self.assertEqual(orden[orden.index("--settings") + 1], "/a.json")
        self.assertIn("Algo", orden[-1])


class LaOrden(Base):
    def correr(self, *argumentos):
        with contextlib.redirect_stdout(io.StringIO()) as salida, contextlib.redirect_stderr(io.StringIO()) as error:
            codigo = reglas.main(list(argumentos), self.conf, claude=str(self.claude))
        return codigo, salida.getvalue() + error.getvalue()

    def test_estado_falla_si_falta_algo(self):
        codigo, dicho = self.correr("estado", "Demo")
        self.assertEqual(codigo, 1)
        self.assertIn("✗ Claude Code", dicho)

    def test_un_proyecto_o_una_regla_que_no_existen(self):
        self.assertIn("«Nada»", self.correr("activar", "Nada")[1])
        codigo, dicho = self.correr("permitir", "otra")
        self.assertEqual(codigo, 1)
        self.assertIn("vetado", dicho)

    def test_apagar_y_encender_una_en_un_proyecto(self):
        codigo, dicho = self.correr("apagar", "vetado", "Demo")
        self.assertEqual((codigo, dicho), (0, "Reglas puestas en Demo: 1 de 2. Apagadas: vetado\n"))
        self.assertIn("1 de 2. Apagadas: vetado", self.correr("estado", "Demo")[1])
        self.assertEqual(self.correr("apagar", "lectura:una", "Demo")[1], "Reglas puestas en Demo: 0 de 2. Apagadas: lectura:una, vetado\n")
        self.correr("encender", "vetado", "Demo")
        self.assertEqual(self.correr("encender", "lectura:una", "Demo")[1], "Reglas puestas en Demo: 2 de 2.\n")

    def test_no_apaga_una_que_no_existe_ni_fuera_de_un_repo(self):
        codigo, dicho = self.correr("apagar", "otra", "Demo")
        self.assertEqual(codigo, 1)
        self.assertIn("lectura:una, vetado", dicho)
        shutil.rmtree(self.repo / ".git")
        self.assertIn("no es un repo de git", self.correr("apagar", "vetado", "Demo")[1])
        self.assertFalse((reglas.carpeta(self.conf) / "apagadas").exists())

    def test_apagar_pone_al_dia_un_guardian_que_no_sabria_mirarlo(self):
        reglas.instalar(self.conf)
        guion = reglas.carpeta(self.conf) / "guardian.py"
        guion.write_text("viejo")
        self.correr("apagar", "vetado", "Demo")
        self.assertEqual(guion.read_text(), reglas.GUION.read_text())

    def test_con_una_regla_rota_el_estado_lo_dice(self):
        self.reglas({**REGLA, "salta": ["nada"]})
        codigo, dicho = self.correr("estado", "Demo")
        self.assertEqual(codigo, 1)
        self.assertIn("✗ Claude Code", dicho)
        self.assertIn("tendría que saltar", dicho)

    def test_cada_comprobacion_tiene_su_explicacion(self):
        self.assertEqual(set(reglas._COMPROBACIONES), set(guardian.COMPROBACIONES))

    def test_permitir_deja_una_excepcion(self):
        self.assertEqual(self.correr("permitir", "vetado")[0], 0)
        self.assertTrue((reglas.carpeta(self.conf) / "permisos" / "vetado.git").exists())


if __name__ == "__main__":
    unittest.main()
