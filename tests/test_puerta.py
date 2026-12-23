"""La puerta local de fusión: con git de verdad y un GitHub que contesta lo que contestó el real."""
import contextlib
import io
import json
import os
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from managents import guardian, puerta, reglas, servicios
from tests.test_guardian import ConSkills
from tests.test_reglas import Base

REPO = "yo/demo"
SHA = "c3f41cd0" * 5
NO_LO_ADMITE = (1, "", "gh: Upgrade to GitHub Pro or make this repository public to enable this feature. (HTTP 403)")
SIN_PROTEGER = {"protected": False, "protection": {"enabled": False, "required_status_checks": {"contexts": [], "enforcement_level": "off"}}}
PROTEGIDA = {"protected": True, "protection": {"enabled": True, "required_status_checks": {"contexts": ["Pruebas"], "enforcement_level": "everyone"}}}


def comprobacion(conclusion="SUCCESS", flujo="CI", estado="COMPLETED", nombre="Pruebas"):
    return {"__typename": "CheckRun", "workflowName": flujo, "name": nombre, "status": estado, "conclusion": conclusion}


class AlFusionar(ConSkills):
    """Lo que decide antes de `gh pr merge`; solo se finge `gh`."""

    def setUp(self):
        super().setUp()
        self.skill("git-github", reglas=[])
        self.puerta = guardian.Puerta(self.propia, REPO)
        self.puerta.guardar(activa=True, principal="main", ci=["CI"], ordenes=[])
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)
        self.poner(self.repo)
        self.contesta([comprobacion()])
        de_verdad, self.pedido = guardian._ejecutar, []

        def ejecutar(orden, carpeta):
            if orden[0] != "gh":
                return de_verdad(orden, carpeta)
            self.pedido.append(orden)
            return subprocess.CompletedProcess(orden, *self.respuesta)

        parche = mock.patch.object(guardian, "_ejecutar", ejecutar)
        parche.start()
        self.addCleanup(parche.stop)

    def poner(self, repo):
        subprocess.run(["git", "config", f"{guardian.PUERTA}.command", f"x subida {REPO}"], cwd=repo, check=True)

    def contesta(self, comprobaciones):
        self.respuesta = (0, json.dumps({"headRefOid": SHA, "statusCheckRollup": comprobaciones}), "")

    def fusionar(self, resto=f"7 --squash --match-head-commit {SHA}"):
        return self.bash(f"gh pr merge {resto}")

    def test_pasa_con_el_flujo_en_verde_y_el_commit_exacto(self):
        self.contesta([comprobacion(), comprobacion("SKIPPED"), comprobacion("FAILURE", flujo="Revisión")])
        self.assertEqual(self.fusionar(), (None, ""))
        self.assertEqual(self.pedido[-1][:4], ["gh", "pr", "view", "7"])

    def test_no_pasa_sin_ese_commit(self):
        for resto in ("7 --squash", "7 --match-head-commit " + "a" * 40, f"7 --match-head-commit {SHA[:8]}"):
            with self.subTest(resto):
                decision, motivo = self.fusionar(resto)
                self.assertEqual(decision, "deny")
                self.assertIn(f"pasa --match-head-commit {SHA}", motivo)

    def test_no_pasa_si_el_flujo_no_esta_en_verde(self):
        casos = {
            "en rojo (Pruebas)": [comprobacion("FAILURE"), comprobacion(nombre="otra")],
            "sin acabar": [comprobacion("", estado="IN_PROGRESS"), comprobacion()],
            "no ha llegado a probar nada": [comprobacion("SKIPPED")],
            # La PR 52 de un proyecto real: el único verde era de un revisor.
            "no ha corrido": [comprobacion(flujo="", nombre="CodeRabbit")],
        }
        for motivo, comprobaciones in casos.items():
            with self.subTest(motivo):
                self.contesta(comprobaciones)
                decision, dicho = self.fusionar()
                self.assertEqual(decision, "deny")
                self.assertIn(motivo, dicho)

    def test_vale_el_pase_local_de_ese_commit_con_todas_sus_ordenes(self):
        self.puerta.guardar(ordenes=["uno", "dos"])
        self.contesta([comprobacion("FAILURE")])
        self.puerta.apuntar(SHA, "uno")
        self.puerta.apuntar("a" * 40, "dos")
        self.assertIn("faltan 1 de 2", self.fusionar()[1])
        self.puerta.apuntar(SHA, "dos")
        self.assertEqual(self.fusionar(), (None, ""))

    def test_sin_decir_que_pruebas_valen_no_pasa_nada(self):
        self.puerta.guardar(ci=[], ordenes=[])
        self.assertIn("falta decir qué pruebas valen", self.fusionar()[1])

    def test_si_github_no_contesta_no_pasa(self):
        self.respuesta = (1, "", "HTTP 401")
        self.assertIn("HTTP 401", self.fusionar()[1])

    def test_la_ve_se_escriba_como_se_escriba(self):
        self.contesta([])
        otro = self.raiz / "otro"
        otro.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=otro, check=True)
        for orden in (
            "gh pr merge", "gh pr -R Yo/Demo merge 7", "gh pr merge 7 --admin", "gh pr merge 7 --auto",
            f"cd {otro} && gh pr merge -R yo/demo 7", f"cd {otro} && GH_REPO=yo/demo gh pr merge 7",
            f"cd {otro} && gh pr merge https://github.com/yo/demo/pull/7",
        ):
            with self.subTest(orden):
                self.assertIn("Puerta de fusión de yo/demo", self.bash(orden)[1])
        self.assertEqual(self.bash(f"cd {otro} && gh pr merge 7"), (None, ""))
        self.assertIn("yo/demo", self.bash(f"cd {self.repo} && gh pr merge 7", cwd=str(otro))[1])

    def test_lo_que_no_fusiona_pasa(self):
        self.contesta([])
        for orden in (
            "gh pr merge --help", "gh pr merge 7 --disable-auto", "gh pr view 7", "gh pr create -t 'pr merge'", "gh api repos/yo/demo/pulls/7",
            "gh api repos/yo/demo/contents/a", "gh api -X GET repos/yo/demo/contents/a", "gh api repos/yo/demo/issues -f title=x", "gh api graphql -f query='{viewer{login}}'",
            "gh pr merge -R yo/otro 7",
        ):
            with self.subTest(orden):
                self.assertEqual(self.bash(orden), (None, ""))

    def test_tampoco_por_la_api_ni_por_un_servidor_mcp(self):
        for orden in (
            "gh api -X PUT repos/yo/demo/pulls/7/merge", "gh api --method=PUT 'repos/{owner}/{repo}/pulls/7/merge'", "gh api repos/yo/demo/merges -f base=main",
            "gh api -XPATCH repos/yo/demo/git/refs/heads/main -f sha=x", "gh api graphql -f query='mutation{mergePullRequest(input:{}){clientMutationId}}'",
        ):
            with self.subTest(orden):
                self.assertIn("se fusiona y se sube con una PR", self.bash(orden)[1])
        mcp = lambda cual, **entrada: self.aviso(  # noqa: E731
            "PreToolUse", f"mcp__plugin_github_github__{cual}", tool_input={"owner": "Yo", "repo": "demo", **entrada}
        )
        self.assertEqual(mcp("merge_pull_request", pullNumber=7)[0], "deny")
        self.assertEqual(mcp("push_files", branch="main")[0], "deny")
        self.assertEqual(mcp("push_files", branch="rama"), (None, ""))
        self.assertEqual(mcp("merge_pull_request", repo="otro"), (None, ""))

    def test_una_excepcion_vale_una_vez(self):
        self.contesta([])
        self.memoria.permitir("puerta-fusion")
        self.assertEqual(self.fusionar(), (None, ""))
        self.assertEqual(self.fusionar()[0], "deny")

    def test_si_falta_su_fichero_no_pasa(self):
        self.puerta.fichero.unlink()
        self.assertIn("managents reglas activar", self.fusionar()[1])

    def test_el_agente_puede_probar_y_no_decir_que_vale(self):
        self.assertEqual(self.bash("managents reglas probar --solo 1"), (None, ""))
        self.assertEqual(self.bash(r'gh pr create --title "La ayuda de \`managents reglas probar\` dice"'), (None, ""))
        self.assertEqual(self.bash("managents reglas pruebas --orden true")[0], "deny")
        self.assertEqual(self.bash(f"echo x >> {self.puerta.pases}")[0], "ask")


class ConGitHub(Base):
    """Activar de verdad, con un `gh` que contesta por el servidor."""

    def setUp(self):
        super().setUp()
        self.remoto = self.raiz / "remoto.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.remoto)], check=True)
        self.git("remote", "add", "origin", "https://github.com/Yo/Demo.git")
        self.git("remote", "add", "copia", str(self.remoto))
        self.rama, self.normas = SIN_PROTEGER, NO_LO_ADMITE
        self.controles.ejecutar = self.ejecutar

    def ejecutar(self, orden, **mas):
        if orden[0] != "gh":
            return servicios.ejecutar(orden, **mas)
        dicho = {"defaultBranchRef": {"name": "main"}} if orden[1] == "repo" else self.normas if "/rules/" in orden[2] else self.rama
        return servicios.Resultado(*dicho) if isinstance(dicho, tuple) else servicios.Resultado(0, json.dumps(dicho), "")

    def caso(self):
        return self.controles.situacion().caso

    def activar(self):
        super().activar()
        return self.controles.puerta(REPO)

    def confirmar_algo(self, texto):
        self.confirmar(texto)
        return self.git("rev-parse", "HEAD").strip()


class LaSituacion(ConGitHub):
    def test_la_dice_github(self):
        self.assertEqual(self.caso(), puerta.LOCAL)
        for self.normas in ([], [{"type": "pull_request"}]):
            self.assertEqual(self.caso(), puerta.DISPONIBLE)
        self.normas = [{"type": "pull_request"}, {"type": "required_status_checks"}]
        self.assertEqual(self.caso(), puerta.SERVIDOR)
        self.normas, self.rama = [], PROTEGIDA
        self.assertEqual(self.caso(), puerta.SERVIDOR)
        self.rama = (1, "", "HTTP 401: Bad credentials")
        self.assertEqual(self.caso(), puerta.NO_SE_SABE)
        self.git("remote", "set-url", "origin", "git@gitlab.com:yo/demo.git")
        self.assertEqual(self.caso(), puerta.SIN_GITHUB)

    def test_solo_se_pone_donde_github_no_puede(self):
        self.activar()
        self.assertTrue(self.controles.con_puerta(REPO))
        self.rama = (1, "", "HTTP 401")
        self.activar()
        self.assertTrue(self.controles.con_puerta(REPO), "si no contesta, se queda como estaba")
        self.rama = PROTEGIDA
        self.activar()
        self.assertFalse(self.controles.con_puerta(REPO))
        self.assertTrue(self.controles.en_git())

    def test_al_quitarla_no_queda_nada_en_git_y_recuerda_las_pruebas(self):
        antes = (self.repo / ".git" / "config").read_text()
        self.activar().guardar(ordenes=["true"])
        self.controles.desactivar()
        self.assertEqual((self.repo / ".git" / "config").read_text(), antes)
        self.assertFalse(self.controles.puerta(REPO).activa)
        self.assertEqual(self.activar().ordenes, ["true"])


class AlSubir(ConGitHub):
    """Con el guion instalado y git lanzándolo; sube a una copia local, nunca a GitHub."""

    def setUp(self):
        super().setUp()
        self.confirmar_algo("uno")
        self.git("push", "-q", "copia", "main")
        self.activar()
        self.confirmar_algo("dos")

    def subir(self, *orden, bien=False):
        hecho = subprocess.run(["git", "push", "-q", "copia", *orden], cwd=self.repo, capture_output=True, text=True)
        self.assertEqual(hecho.returncode == 0, bien, hecho.stderr)
        return hecho.stderr

    def test_a_la_principal_no_y_a_otra_rama_si(self):
        for orden in (["main"], ["HEAD:refs/heads/main"], ["+HEAD:main"], [":main"], ["--all"]):
            with self.subTest(orden):
                self.assertIn("«main» no se sube directamente", self.subir(*orden))
        self.subir("HEAD:rama", bien=True)
        self.confirmar_algo("tres")
        self.subir("HEAD:rama", bien=True)

    def test_desde_un_worktree_tampoco_y_convive_con_el_gancho_del_proyecto(self):
        propio = self.repo / ".githooks" / "pre-push"
        propio.parent.mkdir()
        propio.write_text(f"#!/bin/sh\ntouch '{self.raiz}/propio'\n")
        propio.chmod(0o755)
        self.git("config", "core.hooksPath", str(propio.parent))
        self.subir("HEAD:rama", bien=True)
        self.assertTrue((self.raiz / "propio").exists())
        self.git("worktree", "add", "-q", "../wt")
        hecho = subprocess.run(["git", "push", "copia", "HEAD:main"], cwd=self.repo.parent / "wt", capture_output=True, text=True)
        self.assertIn("no se sube directamente", hecho.stderr)

    def test_estrenar_la_principal_en_un_remoto_vacio_si(self):
        subprocess.run(["git", "init", "-q", "--bare", str(self.raiz / "vacio.git")], check=True)
        self.git("push", "-q", str(self.raiz / "vacio.git"), "main")

    def test_una_excepcion_vale_una_vez(self):
        guardian.Memoria(reglas.carpeta(self.conf)).permitir("puerta-subida")
        self.subir("main", bien=True)
        self.confirmar_algo("tres")
        self.subir("main")

    def test_si_falta_su_fichero_no_se_sube_nada(self):
        self.controles.puerta(REPO).fichero.unlink()
        self.assertIn("managents reglas activar", self.subir("HEAD:rama"))


class ElPaseLocal(ConGitHub):
    def setUp(self):
        super().setUp()
        self.puerta = self.activar()
        self.commit = self.confirmar_algo("uno")
        self.dicho = []

    def probar(self, *ordenes, **mas):
        if ordenes:
            self.puerta.guardar(ordenes=list(ordenes))
        return puerta.probar(self.puerta, self.repo, decir=self.dicho.append, **mas)

    def test_apunta_el_commit_cuando_todas_acaban_con_cero(self):
        self.assertTrue(self.probar("test -f a.txt", "true"))
        self.assertEqual(self.puerta.faltan(self.commit), [])
        otro = self.confirmar_algo("dos")
        self.assertEqual(len(self.puerta.faltan(otro)), 2)

    def test_se_para_en_la_que_falla_y_luego_sigue_por_ella(self):
        marca = self.raiz / "marca"
        cuenta = f"echo x >> '{self.raiz}/veces'"
        self.assertFalse(self.probar(cuenta, f"test -f '{marca}'", "true"))
        self.assertIn("código 1", self.dicho[-1])
        self.assertEqual(len(self.puerta.faltan(self.commit)), 2)
        marca.touch()
        self.assertTrue(self.probar())
        self.assertEqual((self.raiz / "veces").read_text(), "x\n", "la que ya pasó no se repite")

    def test_por_tandas_cuenta_la_suya_y_el_pase_sigue_incompleto(self):
        self.assertTrue(self.probar("true", ":", solo=2))
        self.assertEqual(self.puerta.faltan(self.commit), ["true"], "la puerta sigue pidiendo la otra")
        self.assertTrue(self.probar(solo=2), "la suya ya consta, aunque no se repita")
        self.assertTrue(self.probar(solo=1))
        self.assertEqual(self.puerta.faltan(self.commit), [])

    def test_por_tandas_si_la_suya_falla_no_vale_aunque_la_otra_pasara(self):
        self.assertTrue(self.probar("true", "false", solo=1))
        self.assertFalse(self.probar(solo=2))
        self.assertEqual(self.puerta.faltan(self.commit), ["false"])

    def test_con_cambios_sin_confirmar_ni_se_lanza(self):
        (self.repo / "nuevo.txt").touch()
        self.assertFalse(self.probar("true", lanzar=lambda *_: self.fail("se lanzó")))
        self.assertEqual(self.puerta.faltan(self.commit), ["true"])

    def test_si_la_prueba_cambia_los_ficheros_no_se_apunta(self):
        self.assertFalse(self.probar("echo x > a.txt"))
        self.assertIn("han cambiado", self.dicho[-1])
        self.assertEqual(len(self.puerta.faltan(self.commit)), 1)


class LaOrden(ConGitHub):
    def correr(self, *argumentos):
        with contextlib.redirect_stdout(io.StringIO()) as salida, contextlib.redirect_stderr(io.StringIO()) as error:
            with mock.patch.object(reglas.Controles.__init__, "__defaults__", (self.ejecutar, "claude")):
                codigo = reglas.main(list(argumentos), self.conf, claude=str(self.claude))
        return codigo, salida.getvalue() + error.getvalue()

    def desde(self, carpeta):
        antes = Path.cwd()
        self.addCleanup(os.chdir, antes)
        os.chdir(carpeta)

    def test_el_camino_entero(self):
        self.confirmar_algo("uno")
        self.assertIn("cerrada hasta que digas qué pruebas valen", self.correr("activar", "Demo")[1])
        self.assertEqual(self.correr("estado", "Demo")[0], 1)
        self.assertEqual(self.correr("pruebas", "Demo", "--ci", "CI", "--orden", "true", "--orden", ":")[0], 0)
        codigo, dicho = self.correr("estado", "Demo")
        self.assertEqual(codigo, 0, dicho)
        self.assertIn("Vale: el flujo «CI» de GitHub o 2 órdenes de prueba aquí", dicho)
        self.git("worktree", "add", "-q", "../wt")
        self.desde(self.repo.parent / "wt")
        self.assertEqual(self.correr("probar", "--solo", "3")[0], 1)
        self.assertEqual(self.correr("probar")[0], 0)
        self.correr("pruebas", "Demo", "--orden", "true")
        self.assertEqual(self.controles.puerta(REPO).ci, [])

    def test_por_tandas_sale_con_0_si_pasa_la_suya(self):
        self.confirmar_algo("uno")
        self.correr("activar", "Demo")
        self.correr("pruebas", "Demo", "--orden", "true", "--orden", "false")
        self.desde(self.repo)
        codigo, dicho = self.correr("probar", "--solo", "1")
        self.assertEqual(codigo, 0)
        self.assertIn("faltan 1 de 2", dicho, "el 0 no esconde que falta la otra")
        self.assertEqual(self.correr("probar", "--solo", "2")[0], 1)
        self.assertEqual(self.correr("probar")[0], 1, "sin --solo cuentan todas")

    def test_la_ayuda_de_probar_dice_con_que_codigo_sale(self):
        with contextlib.redirect_stdout(io.StringIO()) as salida, self.assertRaises(SystemExit):
            reglas.main(["probar", "--help"], self.conf)
        self.assertIn("Con --solo N, si esa ha pasado, aunque falten otras", " ".join(salida.getvalue().split()))

    def test_el_estado_ve_que_la_han_apagado(self):
        self.activar().guardar(ci=["CI"])
        self.git("config", f"{guardian.PUERTA}.enabled", "false")
        codigo, dicho = self.correr("estado", "Demo")
        self.assertEqual(codigo, 1)
        self.assertIn("falta la puerta local", dicho)

    def test_sin_puerta_no_hay_pruebas_que_decir(self):
        self.rama = PROTEGIDA
        self.activar()
        self.assertEqual(self.correr("pruebas", "Demo", "--ci", "CI")[0], 1)
        self.assertIn("GitHub exige las pruebas en «main»", self.correr("estado", "Demo")[1])
        self.desde(self.repo)
        self.assertEqual(self.correr("probar")[0], 1)


if __name__ == "__main__":
    unittest.main()
