"""El guardián: qué rechaza, qué deja pasar y que, si se rompe, rechaza."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from managents import guardian

SESION = "11111111-1111-4111-8111-111111111111"
FUSION = {
    "id": "fusion", "tipo": "orden", "patron": "^gh pr merge(?!.*--match-head-commit)", "motivo": "Pasa el commit.",
    "salta": ["gh pr merge 31 --squash"], "no_salta": ["gh pr merge 31 --match-head-commit c3f41cd"],
}
VETADO = {
    "id": "vetado", "tipo": "contenido", "patron": r"has_table_privilege\(", "ficheros": ["*.sql"], "motivo": "Usa la otra.",
    "salta": ["select has_table_privilege('t')"], "no_salta": ["select has_any_column_privilege('t')"],
}


def textos(linea):
    return [orden.texto for orden in guardian.ordenes(linea)]


class LasOrdenes(unittest.TestCase):
    def test_encuentra_la_orden_se_escriba_como_se_escriba(self):
        for linea in (
            "gh pr merge 3",
            "cd /x && gh pr merge 3",
            "true; gh pr merge 3 | cat",
            "echo a\ngh pr merge 3",
            "GH_TOKEN=x gh pr merge 3",
            "/usr/bin/gh pr merge 3",
            "gh -R yo/repo pr merge 3",
            "sudo -u otro env -u X A=1 timeout 5 gh pr merge 3",
            "if true; then gh pr merge 3; fi",
            "bash -lc 'cd /x && gh pr merge 3'",
            'echo "$(gh pr merge 3)"',
            "x=`gh pr merge 3`",
            "(gh pr merge 3)",
            "gh pr \\\n merge 3",
            "bash <<'FIN'\ngh pr merge 3\nFIN",
            "echo 3 | xargs -n 1 gh pr merge 3",
            "cat <<< hola\ngh pr merge 3",
            "echo $((1<<2))\ngh pr merge 3",
            "echo it's; gh pr merge 3",
            "eval 'gh pr merge 3'",
            "gh pr merge 3 2>&1 > salida",
        ):
            with self.subTest(linea):
                self.assertIn("gh pr merge 3", [t.removesuffix(" 1") for t in textos(linea)])

    def test_no_la_ve_donde_solo_se_nombra(self):
        for linea in (
            "git commit -m 'explica gh pr merge 3'",
            "git commit -F - <<'FIN'\ngh pr merge 3\nno es' una orden\nFIN",
            'git commit -m "$(cat <<\'FIN\'\ngh pr merge 3\nFIN\n)"',
            "grep -r 'gh pr merge 3' docs",
        ):
            with self.subTest(linea):
                self.assertFalse([t for t in textos(linea) if t.startswith("gh pr merge")])

    def test_una_comilla_invertida_escapada_es_texto(self):
        for linea in (
            r'gh pr create --title "Explica \`gh pr merge 3\` y mas"',
            r'echo "a \\\`gh pr merge 3\\\` b"',
            "bash <<'FIN'\necho \\`gh pr merge 3\\`\nFIN",
            "cat <<FIN\n\\`gh pr merge 3\\`\nFIN",
            "git commit -F - <<'FIN'\nExplica `gh pr merge 3`\nFIN",
        ):
            with self.subTest(linea):
                self.assertFalse([t for t in textos(linea) if t.startswith("gh pr merge")])

    def test_la_escapada_que_si_se_ejecuta_se_ve(self):
        """Comprobado con bash: en todas estas, lo de dentro llega a ejecutarse."""
        for linea in (
            r'echo "a \\`gh pr merge 3` b"',  # la barra es la escapada, no la comilla
            r'echo "\` `gh pr merge 3` \`"',
            r"echo '\`'`gh pr merge 3`",
            r"echo '\'`gh pr merge 3`",
            r"echo `echo \`gh pr merge 3\``",
            r'bash -c "echo \`gh pr merge 3\`"',
            r'bash -c "bash -c \"echo \\\`gh pr merge 3\\\`\""',
            r'eval "echo \`gh pr merge 3\`"',
            "bash <<FIN\necho \\`gh pr merge 3\\`\nFIN",
            "bash <<FIN\necho \\\\`gh pr merge 3`\nFIN",  # la ejecuta el de fuera, al preparar el documento
            "cat <<FIN\n`gh pr merge 3`\nFIN",
            "git commit -F - <<FIN\n$(gh pr merge 3)\nFIN",
            r'echo "`\gh pr merge 3 \\`"',  # no se puede partir: acaba en una barra suelta
        ):
            with self.subTest(linea):
                self.assertIn("gh pr merge 3", textos(linea))

    def test_entre_comillas_simples_o_con_el_dolar_escapado_es_texto(self):
        """Comprobado con bash: en ninguna de estas se ejecuta."""
        for linea in (
            "echo 'usa `gh pr merge 3` y ya'",
            "echo 'usa $(gh pr merge 3) y ya'",
            r'echo "usa \$(gh pr merge 3) y ya"',
            "cat <<FIN\n\\$(gh pr merge 3)\nFIN",
            r"echo $'it\'s `gh pr merge 3`'",
            "echo hola # it's `gh pr merge 3`",
        ):
            with self.subTest(linea):
                self.assertFalse([t for t in textos(linea) if t.startswith("gh pr merge")])

    def test_una_comilla_simple_que_no_abre_nada_no_esconde_lo_que_se_ejecuta(self):
        """Comprobado con bash: en todas estas, lo de dentro llega a ejecutarse."""
        for linea in (
            '''echo "it's `gh pr merge 3` it's"''',
            r"echo \'`gh pr merge 3`\'",
            "# it's\necho \"`gh pr merge 3`\" # it's",
            "cat <<FIN\nit's $(gh pr merge 3) it's\nFIN",
            '''echo "${x:-'$(gh pr merge 3)'}"''',
            "f() {\necho ${x:- #} \"`gh pr merge 3`\"\n}; f",
            '''echo "$(case a in a) echo "it's `gh pr merge 3`";; esac)"''',  # no se sabe seguir: se mira todo
            r'''echo "`echo \"'\" \`gh pr merge 3\` \"'\"`"''',
            r'bash -c "echo \$(gh pr merge 3)"',
            "bash -c 'echo \"$(gh pr merge 3)\"'",
            r"bash -c '\``gh pr merge 3`\`'",
            r"eval 'echo \\`gh pr merge 3`'",
            "bash <<FIN\necho \\$(gh pr merge 3)\nFIN",
            "echo $((1+'$(gh pr merge 3)'))",  # en la aritmética, las simples no hacen texto
        ):
            with self.subTest(linea):
                self.assertIn("gh pr merge 3", textos(linea))

    def test_un_comentario_no_esconde_la_orden_de_otra_linea(self):
        """Comprobado con bash: en todas estas se ejecuta."""
        for linea in (
            "# don't wait\ngh pr merge 3\n# can't fail",
            'echo a # di "hola\ngh pr merge 3\n# y "adiós',
            "x=$(echo a # don't\n)\ngh pr merge 3\ny=$(echo b # can't\n)",
            "# una barra al final no lo alarga \\\ngh pr merge 3",
            "# don't\ngh pr merge 3\necho it's",  # bash ejecuta lo anterior antes de quejarse de la comilla
            "echo a # nota\ngh pr merge 3\necho it's",
            "bash -c '# nota \\\ngh pr merge 3'",  # entre comillas simples no se unen las líneas
            "bash <<'FIN'\n# don't\ngh pr merge 3\n# can't\nFIN",
        ):
            with self.subTest(linea):
                self.assertIn("gh pr merge 3", textos(linea))

    def test_una_almohadilla_que_no_abre_comentario_no_esconde_nada(self):
        """Comprobado con bash: en todas estas se ejecuta."""
        for linea in (
            r"echo \ #a; gh pr merge 3",
            "echo $(echo x)#a; gh pr merge 3",
            "echo a\\\n#b; gh pr merge 3",
            "echo ${x:- #}; gh pr merge 3",
            "echo 'a # b'; gh pr merge 3",
            'echo "$(echo "a # b")"; gh pr merge 3',
            "echo $#; gh pr merge 3",
            r'echo \ #"`gh pr merge 3`"',
            'echo $(echo x)#"`gh pr merge 3`"',
        ):
            with self.subTest(linea):
                self.assertIn("gh pr merge 3", textos(linea))

    def test_lo_que_hay_en_un_comentario_no_es_una_orden(self):
        self.assertEqual(textos("echo a # b; gh pr merge 3 > x.sql"), ["echo a"])

    def test_lo_que_no_abre_un_documento_no_esconde_las_lineas_de_despues(self):
        """Comprobado con bash: en todas estas se ejecuta."""
        for linea in (
            "# usa cat <<FIN\ngh pr merge 3\nFIN",
            "echo a # usa cat <<FIN\ngh pr merge 3\nFIN",
            "echo $(echo a # <<FIN\n)\ngh pr merge 3\nFIN",
            "echo 'usa <<FIN'\ngh pr merge 3\nFIN",
            'echo "usa <<FIN"\ngh pr merge 3\nFIN',
            "cat \\<<FIN\ngh pr merge 3\nFIN",
            "echo ${x:-<<FIN}\ngh pr merge 3\nFIN",
            "echo $((1<<FIN))\ngh pr merge 3\nFIN",
            "((x=1<<FIN))\ngh pr merge 3\nFIN",
            "cat <<<FIN\ngh pr merge 3\nFIN",
            "cat <<FIN\n<<B\nFIN\ngh pr merge 3\nB",  # nombrado dentro de otro documento
            "# <<FIN\ngh pr merge 3\nFIN\necho it's",  # bash ejecuta lo anterior antes de quejarse de la comilla
        ):
            with self.subTest(linea):
                self.assertIn("gh pr merge 3", textos(linea))

    def test_un_documento_acaba_donde_acaba_para_bash(self):
        """Comprobado con bash: en estas se ejecuta."""
        for linea in (
            "cat <<A <<B\na\nA\nit's\nB\ngh pr merge 3",
            "cat <<-FIN\nit's\n\tFIN\ngh pr merge 3",
            "cat <<'FIN'\nx \\\nFIN\ngh pr merge 3\nFIN",
            "cat <<FIN # don't\nit's\nFIN\ngh pr merge 3",
            "cat <<FIN\n)\"'\nFIN\ngh pr merge 3",
            "x=`cat <<FIN\nit's\nFIN\n`\ngh pr merge 3",
            "x=$(bash <<'FIN'\n# )\ngh pr merge 3\nFIN\n)",
            'echo "$(cat <<FIN\nit\'s\nFIN)"\ngh pr merge 3',
        ):
            with self.subTest(linea):
                self.assertIn("gh pr merge 3", textos(linea))
        # Y en estas, no.
        for linea in (
            "cat <<A <<B\na\nA\ngh pr merge 3\nB",
            "cat <<\\FIN\ngh pr merge 3\nFIN",
            "cat <<'F N'\ngh pr merge 3\nF N",
            "cat <<FIN\nx\n  FIN\ngh pr merge 3\nFIN",
            "cat <<FIN\nx \\\nFIN\ngh pr merge 3\nFIN",
            'cat <<FIN "a\nb"\ngh pr merge 3\nFIN',
            "x=`cat <<FIN\ngh pr merge 3\nit's\nFIN\n`",
            "cat <<-FIN\ngh pr merge 3\n\tFIN",
            "x=$(cat <<FIN\ngh pr merge 3\nFIN)",
            "cat <<FIN\nFIN)\ngh pr merge 3\nFIN",  # fuera de `$(…)`, `FIN)` no lo cierra
            "echo it's\ncat <<FIN\ngh pr merge 3\nFIN",  # tampoco tras una comilla sin cerrar
        ):
            with self.subTest(linea):
                self.assertFalse([t for t in textos(linea) if t.startswith("gh pr merge")])

    def test_un_documento_que_llega_a_un_shell_por_una_tuberia(self):
        """Comprobado con bash: en todas estas se ejecuta."""
        cuerpo = "\ngh pr merge 3\nFIN"
        for linea in (
            "cat <<FIN | bash" + cuerpo,
            "cat <<'FIN' | bash" + cuerpo,
            "cat <<FIN |& bash" + cuerpo,
            "cat <<FIN |" + cuerpo + "\nbash",  # la tubería sigue después del documento
            "cat <<FIN \\\n| bash" + cuerpo,
            "cat <<FIN 2>/dev/null | tee x | env A=1 /bin/bash -s" + cuerpo,
            "cat <<A <<FIN | bash\na\nA" + cuerpo,
            "{ cat <<FIN" + cuerpo + "\n} | bash",
            "(cat <<FIN" + cuerpo + "\necho) | bash",
            "for i in 1; do cat <<FIN" + cuerpo + "\ndone | bash",
            "cat <<FIN | (cd /; bash)" + cuerpo,
            "cat <<FIN | while true; do bash; break; done" + cuerpo,
            "cat <<FIN > >(bash)" + cuerpo,
            "x=$(cat <<FIN | bash" + cuerpo + "\n)",
            "cat <<FIN | bash" + cuerpo + "\necho it's",  # ejecuta lo anterior antes de quejarse de la comilla
            'echo "$(case a in a) echo "it\'s";; esac)"\ncat <<FIN | bash' + cuerpo,  # no se sabe seguir: se mira todo
        ):
            with self.subTest(linea):
                self.assertIn("gh pr merge 3", textos(linea))

    def test_un_shell_que_no_recibe_el_documento_no_lo_hace_orden(self):
        """Comprobado con bash: en ninguna de estas se ejecuta."""
        cuerpo = "\ngh pr merge 3\nFIN"
        for linea in (
            "git commit -F - <<'FIN' && bash pruebas.sh" + cuerpo,
            "git commit -F - <<'FIN' | tail -1" + cuerpo + "\nbash pruebas.sh",
            "cat <<FIN || bash" + cuerpo,
            "cat <<FIN" + cuerpo + "\necho x | bash",
            "{ cat <<FIN" + cuerpo + "\n}; echo x | bash",
            "cat <<FIN | grep 'a | bash'" + cuerpo,
            "cat <<FIN # | bash" + cuerpo,
            "cat <<FIN | (cat); bash pruebas.sh" + cuerpo,
        ):
            with self.subTest(linea):
                self.assertFalse([t for t in textos(linea) if t.startswith("gh pr merge")])

    def test_un_texto_que_llega_a_un_shell(self):
        """Comprobado con bash: en todas estas se ejecuta."""
        for linea in (
            "echo 'gh pr merge 3' | bash",
            "echo gh pr merge 3 |\nbash",
            "echo -n 'gh pr merge 3' | bash",
            r"echo -e 'true\ngh pr merge 3' | bash",
            r"printf '%s\n' true 'gh pr merge 3' | bash",
            r"printf '%s %s\n' gh 'pr merge 3' | tee x | sh",
            "{ echo true; echo 'gh pr merge 3'; } | bash",
            "echo 'gh pr merge 3' | (cd /; bash)",
            "echo 'gh pr merge 3' > >(bash)",
            "{ echo 'gh pr merge 3'; } > >(bash)",
            "cat <(echo 'gh pr merge 3') > >(bash)",
            "cat > >(bash) <(echo 'gh pr merge 3')",
            "echo 'gh pr merge 3' | source /dev/stdin",
            "echo 'gh pr merge 3' | xargs -I{} bash -c '{}'",
            "bash <<< 'gh pr merge 3'",
            "cat <<< 'gh pr merge 3' | bash",
            "(bash) <<< 'gh pr merge 3'",
            "bash <(echo 'gh pr merge 3')",
            "source <(echo 'gh pr merge 3')",
        ):
            with self.subTest(linea):
                self.assertIn("gh pr merge 3", textos(linea))

    def test_lo_que_escribe_una_sustitucion_que_se_da_a_un_shell(self):
        """Comprobado con bash: en todas estas se ejecuta."""
        escribe = "cat <<'FIN'\ngh pr merge 3\nFIN\n"
        for linea in (
            f'bash -c "$({escribe})"',
            f'bash -c "cd /; $({escribe})"',
            f'bash -c "`{escribe}`"',
            f'eval "$({escribe})"',
            f"eval $({escribe})",
            f"eval `{escribe}`",
            f'echo "$({escribe})" | bash',
            f'bash <<< "$({escribe})"',
            f". <({escribe})",
            "bash -c \"$(echo 'gh pr merge 3')\"",
        ):
            with self.subTest(linea):
                self.assertIn("gh pr merge 3", textos(linea))

    def test_un_documento_que_lee_un_shell_que_no_esta_en_su_linea(self):
        """Comprobado con bash: en todas estas se ejecuta."""
        for linea in (
            "bash \\\n -s \\\n <<'FIN'\ngh pr merge 3\nFIN",
            "{\nbash\n} <<FIN\ngh pr merge 3\nFIN",
            "(\nbash\n)<<FIN\ngh pr merge 3\nFIN",
            "while true; do\nbash; break\ndone 0<<FIN\ngh pr merge 3\nFIN",
            "source /dev/stdin <<FIN\ngh pr merge 3\nFIN",
            "cat <<FIN | . /dev/fd/0\ngh pr merge 3\nFIN",
        ):
            with self.subTest(linea):
                self.assertIn("gh pr merge 3", textos(linea))

    def test_la_marca_de_un_documento_no_es_un_argumento(self):
        self.assertEqual(textos("gh pr merge 3 0<<FIN --admin\nx\nFIN"), ["gh pr merge 3 --admin"])

    def test_un_texto_que_no_llega_a_un_shell_no_es_una_orden(self):
        """Comprobado con bash: en ninguna de estas se ejecuta."""
        escribe = "cat <<'FIN'\ngh pr merge 3\nFIN\n"
        for linea in (
            "echo 'gh pr merge 3' | grep bash",
            "echo 'gh pr merge 3' > x; bash pruebas.sh",
            "echo 'gh pr merge 3' && bash pruebas.sh",
            "echo 'gh pr merge 3'; echo x | bash",
            "echo x | bash; echo 'gh pr merge 3'",
            "echo 'usa gh pr merge 3' | bash",
            "cat <<< 'gh pr merge 3'",
            "cat <(echo 'gh pr merge 3')",
            f'git commit -m "$({escribe})"',
            f'bash pruebas.sh; git commit -m "$({escribe})"',
            f"bash -c true x \"$({escribe})\"",
            ". ./entorno <<FIN\ngh pr merge 3\nFIN",
        ):
            with self.subTest(linea):
                self.assertFalse([t for t in textos(linea) if t.startswith("gh pr merge")])

    def test_ve_las_ordenes_de_una_sustitucion_de_proceso(self):
        for linea in ("cat <(gh pr merge 3)", "true > >(gh pr merge 3)"):
            with self.subTest(linea):
                self.assertIn("gh pr merge 3", textos(linea))
        self.assertIn("gh pr merge $ --admin", textos("gh pr merge $(echo 3) --admin"))  # sigue siendo una sola orden

    def test_una_comilla_sin_cerrar_no_esconde_lo_que_hay_antes_entre_comillas(self):
        """Comprobado con bash: ejecuta lo anterior antes de quejarse de la comilla."""
        for linea in (
            "bash -c 'gh pr merge 3'\necho it's",
            "eval \"gh pr merge 3\"\necho \"a",
            "bash -c 'gh pr merge 3'; x=\"$(case a in a) echo \"it's\";; esac)\"",  # se pierde, pero bash no
        ):
            with self.subTest(linea):
                self.assertIn("gh pr merge 3", textos(linea))

    def test_lo_que_no_se_sabe_seguir_no_se_come_la_orden_de_despues(self):
        """Bash rechaza esta línea entera; aquí, ante la duda, se mira."""
        self.assertIn("gh pr merge 3", textos("echo $(echo a # <<B\nB\ngh pr merge 3"))

    def test_ve_la_sustitucion_con_parentesis_dentro(self):
        for linea in (
            'echo "$(gh pr merge 3 $(echo x))"',
            'echo "$(gh pr merge 3 "(a)")"',
            'echo "$(gh pr merge 3 \')\')"',
            'echo "$(echo "$(echo "$(echo "$(echo "$(gh pr merge 3)")")")")"',
        ):
            with self.subTest(linea):
                self.assertTrue([t for t in textos(linea) if t.startswith("gh pr merge 3")])

    def test_muy_anidada_no_lo_atasca(self):
        orden = "from managents import guardian; guardian.ordenes('echo ' + '$((1+' * 30 + '1' + '))' * 30)"
        subprocess.run([sys.executable, "-c", orden], cwd=Path(__file__).parents[1], timeout=20, check=True)

    def test_en_que_ficheros_escribe(self):
        for linea, ruta in (
            ("cat > A.java <<'FIN'\nclass A {}\nFIN", "A.java"),
            ("echo x >> A.java", "A.java"),
            ("echo x | tee -a A.java", "A.java"),
            ("sed -i s/a/b/ A.java", "A.java"),
            ("cp /tmp/x A.java", "A.java"),
        ):
            with self.subTest(linea):
                self.assertIn(ruta, [r for orden in guardian.ordenes(linea) for r in guardian.escritos(orden)])
        self.assertEqual([r for orden in guardian.ordenes("cat A.java | sed s/a/b/") for r in guardian.escritos(orden)], [])


class ConSkills(unittest.TestCase):
    MODO = "claude"

    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name).resolve()
        self.skills, self.propia, self.repo = (self.raiz / n for n in ("Skills", "propia", "repo"))
        for carpeta in (self.skills, self.propia, self.repo):
            carpeta.mkdir()
        self.skill("git-github", reglas=[FUSION])
        self.skill("postgresql", lectura=["*.sql"], reglas=[VETADO])
        (self.propia / "ajustes.json").write_text(json.dumps({"skills": str(self.skills), "idioma": "es"}))
        self.memoria = guardian.Memoria(self.propia)

    def skill(self, nombre, **datos):
        (self.skills / nombre).mkdir(exist_ok=True)
        (self.skills / nombre / "SKILL.md").write_text("x")
        (self.skills / nombre / "reglas.json").write_text(json.dumps(datos))

    def aviso(self, suceso, herramienta=None, modo=None, sesion=SESION, agente=None, **mas):
        entrada = {k: mas.pop(k) for k in ("command", "file_path", "content", "old_string", "new_string", "skill", "offset") if k in mas}
        aviso = {"hook_event_name": suceso, "session_id": sesion, "cwd": str(self.repo), "tool_name": herramienta, "tool_input": entrada, **mas}
        if agente:
            aviso["agent_id"] = agente
        salida = io.StringIO()
        codigo = guardian.main([modo or self.MODO], io.StringIO(json.dumps(aviso)), salida, self.propia)
        self.assertEqual(codigo, 0)
        if not salida.getvalue():
            return None, ""
        dicho = json.loads(salida.getvalue())["hookSpecificOutput"]
        return dicho["permissionDecision"], dicho["permissionDecisionReason"]

    def bash(self, orden, **mas):
        return self.aviso("PreToolUse", "Bash", command=orden, **mas)

    def escribir(self, ruta, contenido="", **mas):
        return self.aviso("PreToolUse", "Write", file_path=str(self.repo / ruta), content=contenido, **mas)


class LaLectura(ConSkills):
    def test_no_deja_tocar_el_fichero_hasta_cargar_su_skill(self):
        decision, motivo = self.escribir("V1.sql")
        self.assertEqual(decision, "deny")
        self.assertIn("«postgresql»", motivo)
        self.aviso("PostToolUse", "Skill", skill="git-github")
        self.assertEqual(self.escribir("V1.sql")[0], "deny")
        self.aviso("PostToolUse", "Skill", skill="postgresql")
        self.assertEqual(self.escribir("V1.sql"), (None, ""))

    def test_tampoco_desde_la_terminal(self):
        self.assertIn("«postgresql»", self.bash("echo 'select 1' > V1.sql")[1])
        self.assertEqual(self.bash("cat V1.sql"), (None, ""))

    def test_los_demas_ficheros_no_la_piden(self):
        self.assertEqual(self.escribir("a.txt"), (None, ""))

    def test_leerlos_no_la_pide(self):
        for herramienta in ("Read", "Grep"):
            self.assertEqual(self.aviso("PreToolUse", herramienta, file_path=str(self.repo / "V1.sql")), (None, ""))

    def test_vale_si_la_escribe_la_persona_o_si_se_lee_entera(self):
        self.aviso("UserPromptExpansion", command_name="postgresql")
        self.assertEqual(self.escribir("V1.sql"), (None, ""))
        fichero = str(self.skills / "postgresql" / "SKILL.md")
        self.aviso("PostToolUse", "Read", sesion="otra", file_path=fichero, offset=3)
        self.assertEqual(self.escribir("V1.sql", sesion="otra")[0], "deny")
        self.aviso("PostToolUse", "Read", sesion="otra", file_path=fichero)
        self.assertEqual(self.escribir("V1.sql", sesion="otra"), (None, ""))

    def test_un_subagente_tiene_que_cargar_la_suya(self):
        self.aviso("PostToolUse", "Skill", skill="postgresql")
        self.assertEqual(self.escribir("V1.sql", agente="a1")[0], "deny")
        self.aviso("PostToolUse", "Skill", skill="postgresql", agente="a1")
        self.assertEqual(self.escribir("V1.sql", agente="a1"), (None, ""))

    def test_se_olvida_al_compactar_y_no_al_reanudar(self):
        self.aviso("PostToolUse", "Skill", skill="postgresql")
        self.aviso("SessionStart", source="resume")
        self.assertEqual(self.escribir("V1.sql"), (None, ""))
        self.aviso("SessionStart", source="compact")
        self.assertEqual(self.escribir("V1.sql")[0], "deny")


class LasReglas(ConSkills):
    def test_rechaza_la_orden_y_dice_por_que(self):
        decision, motivo = self.bash("cd /x && gh pr merge 3 --squash")
        self.assertEqual(decision, "deny")
        self.assertIn("Regla «fusion» (git-github): Pasa el commit.", motivo)
        self.assertEqual(self.bash("gh pr merge 3 --match-head-commit abc"), (None, ""))

    def test_una_excepcion_vale_una_vez(self):
        self.memoria.permitir("fusion")
        self.assertEqual(self.bash("gh pr merge 3"), (None, ""))
        self.assertEqual(self.bash("gh pr merge 3")[0], "deny")

    def test_el_contenido_que_se_anade_salta_y_el_que_ya_estaba_no(self):
        self.aviso("PostToolUse", "Skill", skill="postgresql")
        mala = "select has_table_privilege('t');"
        self.assertIn("«vetado»", self.escribir("V1.sql", f"a\n{mala}\n")[1])
        (self.repo / "V1.sql").write_text(f"a\n{mala}\n")
        self.assertEqual(self.escribir("V1.sql", f"b\n{mala}\n"), (None, ""))
        editar = lambda antes, despues: self.aviso(  # noqa: E731
            "PreToolUse", "Edit", file_path=str(self.repo / "V1.sql"), old_string=antes, new_string=despues
        )
        self.assertIn("«vetado»", editar("a", mala)[1])
        self.assertEqual(editar(mala, f"{mala}\nb"), (None, ""))

    def test_una_regla_rota_lo_para_todo_y_dice_cual(self):
        rotas = {
            "no salta con su caso": {**FUSION, "salta": ["gh pr view"]},
            "salta con el que no debe": {**FUSION, "no_salta": ["gh pr merge 3"]},
            "sin casos": {**FUSION, "no_salta": []},
            "patrón": {**FUSION, "patron": "("},
            "comprobación": {**FUSION, "comprobacion": "nada"},
            "clave": {**FUSION, "patrón": "x"},
            "contenido sin ficheros": {**VETADO, "ficheros": []},
            "repetida": {**FUSION, "id": "vetado"},
        }
        for nombre, regla in rotas.items():
            with self.subTest(nombre):
                self.skill("git-github", reglas=[regla])
                decision, motivo = self.bash("ls")
                self.assertEqual(decision, "deny")
                self.assertIn("reglas.json", motivo)

    def test_sin_ajustes_o_sin_skills_rechaza(self):
        shutil.rmtree(self.skills)
        self.assertEqual(self.bash("ls")[0], "deny")
        (self.propia / "ajustes.json").unlink()
        self.assertEqual(self.bash("ls")[0], "deny")


class LosControles(ConSkills):
    def test_no_se_saltan_los_ganchos_de_git(self):
        for orden in (
            "git commit --no-verify -m x", "git commit -nm x", "git commit -qam x -n", "git push --no-verify", "git -C /x commit --no-veri",
            "git -c hook.managents.enabled=false commit -m x", "git -c core.hooksPath=/dev/null commit", "git config --unset core.hooksPath",
            "git config hook.managents.enabled false", "git config --local --remove-section hook.managents", "git config --edit",
            "GIT_CONFIG_COUNT=1 git commit", "export GIT_CONFIG_GLOBAL=/x",
            "managents reglas permitir fusion", "managents reglas desactivar repo",
        ):
            with self.subTest(orden):
                self.assertEqual(self.bash(orden)[0], "deny")

    def test_lo_normal_pasa(self):
        for orden in (
            "git commit -m 'sin --no-verify'", "git commit -am -n", "git commit -mn", "git push -n", "git config core.hooksPath",
            "git config --local --get hook.managents.command", "git config user.name x", "git hook list pre-commit",
            "managents reglas estado", "managents --demo", "cat .claude/settings.json", "git log --oneline", "npm test",
        ):
            with self.subTest(orden):
                self.assertEqual(self.bash(orden), (None, ""))

    def test_cambiar_los_controles_se_pregunta_y_al_agente_autonomo_se_le_rechaza(self):
        rutas = (
            self.repo / ".claude" / "settings.local.json", self.repo / ".git" / "config",
            self.skills / "git-github" / "reglas.json", self.propia / "guardian.py", Path.home() / ".claude" / "settings.json",
        )
        for modo, esperado in (("claude", "ask"), ("agente", "deny")):
            for ruta in rutas:
                with self.subTest(modo, ruta=ruta.name):
                    self.assertEqual(self.aviso("PreToolUse", "Write", modo=modo, file_path=str(ruta), content="")[0], esperado)
                    for orden in (f"echo x > {ruta}", f"rm {ruta}", f"python3 x.py {ruta}"):
                        self.assertEqual(self.bash(orden, modo=modo)[0], esperado, orden)

    def test_por_un_enlace_tambien_es_un_control(self):
        enlace = self.raiz / "enlace"
        enlace.symlink_to(self.skills / "git-github")
        self.assertEqual(self.bash(f"rm {enlace}/reglas.json")[0], "ask")

    def test_una_pregunta_no_tapa_un_rechazo_que_viene_despues(self):
        self.assertEqual(self.bash("rm .claude/settings.json; gh pr merge 3")[0], "deny")


class LasComprobaciones(ConSkills):
    def orden(self, linea):
        return guardian.ordenes(linea)[0]

    def git(self, *orden, carpeta=None):
        subprocess.run(["git", "-c", "user.name=p", "-c", "user.email=p@example.invalid", *orden], cwd=carpeta or self.repo, check=True, capture_output=True)

    def test_un_worktree_con_ficheros_ignorados(self):
        self.git("init", "-q")
        (self.repo / ".gitignore").write_text("progress.md\nnode_modules/\n")
        self.git("add", ".")
        self.git("commit", "-qm", "x")
        self.git("worktree", "add", "-q", "../wt")
        mirar = lambda: guardian.worktree_con_ignorados(self.orden("git worktree remove --force ../wt"), str(self.repo))  # noqa: E731
        (self.raiz / "wt" / "node_modules").mkdir()
        (self.raiz / "wt" / "node_modules" / "a").touch()
        self.assertFalse(mirar())
        (self.raiz / "wt" / "progress.md").touch()
        self.assertTrue(mirar())

    def test_npx_de_algo_que_no_es_del_proyecto(self):
        mirar = lambda linea: guardian.npx_sin_dependencia(self.orden(linea), str(self.repo))  # noqa: E731
        self.assertTrue(mirar("npx --yes prettier@3 --check ."))
        (self.repo / "package.json").write_text('{"devDependencies": {"prettier": "3"}}')
        self.assertFalse(mirar("npx --yes prettier@3 --check ."))
        self.assertTrue(mirar("npx eslint ."))

    def test_subir_a_la_rama_de_una_pr_fusionada(self):
        def respuestas(codigo, salida, error="", remoto="git@github.com:yo/r.git"):
            def ejecutar(orden, carpeta):
                if orden[0] == "gh":
                    return subprocess.CompletedProcess(orden, codigo, salida, error)
                return subprocess.CompletedProcess(orden, 0, remoto if "remote" in orden else "rama\n", "")
            return mock.patch.object(guardian, "_ejecutar", ejecutar)

        for respuesta, esperado in (
            (respuestas(0, "MERGED\n"), True), (respuestas(0, "OPEN\n"), False),
            (respuestas(1, "", 'no pull requests found for branch "rama"'), False), (respuestas(1, "", "HTTP 401"), True),
            (respuestas(1, "", "HTTP 401", remoto="git@gitlab.com:yo/r.git"), False),
        ):
            with respuesta:
                self.assertEqual(guardian.rama_ya_fusionada(self.orden("git push"), "/x"), esperado)


class LasApagadas(ConSkills):
    """Una regla apagada en un proyecto deja de aplicarse en él, y solo en él."""

    FUSIONAR = "gh pr merge 3 --squash"

    def setUp(self):
        super().setUp()
        limpio = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "CLAUDE_"))}
        entorno = mock.patch.dict(os.environ, {**limpio, "HOME": str(self.raiz), "GIT_CONFIG_NOSYSTEM": "1"}, clear=True)
        entorno.start()
        self.addCleanup(entorno.stop)
        self.otro = self.raiz / "otro"
        for repo in (self.repo, self.otro):
            subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
        self.sesion_en(self.repo)

    def sesion_en(self, carpeta):
        os.environ["CLAUDE_PROJECT_DIR"] = str(carpeta)

    def apagar(self, repo, *ids):
        guardian.Apagadas(self.propia, repo).guardar(ids)

    def test_solo_deja_pasar_la_suya_y_solo_en_su_proyecto(self):
        self.assertEqual(self.bash(self.FUSIONAR)[0], "deny")
        self.apagar(self.repo, FUSION["id"])
        self.assertEqual(self.bash(self.FUSIONAR)[0], None)
        self.assertEqual(self.escribir("V1.sql")[0], "deny")
        self.sesion_en(self.otro)
        self.assertEqual(self.bash(self.FUSIONAR)[0], "deny")

    def test_una_lectura_y_las_de_contenido_tambien(self):
        self.apagar(self.repo, "lectura:postgresql")
        self.assertIn("vetado", self.escribir("V1.sql", EnGit.MALA)[1])
        self.apagar(self.repo, "lectura:postgresql", "vetado")
        self.assertEqual(self.escribir("V1.sql", EnGit.MALA)[0], None)

    def test_irse_a_otra_carpeta_no_cambia_de_proyecto(self):
        self.apagar(self.otro, FUSION["id"])
        self.assertEqual(self.bash(self.FUSIONAR, cwd=str(self.otro))[0], "deny")
        self.assertEqual(self.bash(f"cd {self.otro} && {self.FUSIONAR}")[0], "deny")

    def test_vale_desde_una_subcarpeta_y_un_worktree(self):
        self.apagar(self.repo, FUSION["id"])
        (self.repo / "dentro").mkdir()
        git = ["git", "-C", str(self.repo), "-c", "user.name=p", "-c", "user.email=p@example.invalid"]
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "i"], check=True)
        subprocess.run([*git, "worktree", "add", "-q", str(self.raiz / "wt")], check=True, capture_output=True)
        for carpeta in (self.repo / "dentro", self.raiz / "wt"):
            with self.subTest(carpeta):
                self.sesion_en(carpeta)
                self.assertEqual(self.bash(self.FUSIONAR)[0], None)

    def test_si_no_se_sabe_el_proyecto_se_aplican_todas(self):
        self.apagar(self.repo, FUSION["id"])
        self.sesion_en(self.raiz)
        self.assertEqual(self.bash(self.FUSIONAR)[0], "deny")
        del os.environ["CLAUDE_PROJECT_DIR"]
        self.assertEqual(self.bash(self.FUSIONAR)[0], "deny")

    def test_con_la_lista_rota_se_rechaza_todo(self):
        self.apagar(self.repo, FUSION["id"])
        guardian.Apagadas(self.propia, self.repo).fichero.write_text("{")
        self.assertIn("ha fallado", self.bash("ls")[1])

    def test_el_agente_no_la_cambia(self):
        self.apagar(self.repo, "vetado")
        fichero = guardian.Apagadas(self.propia, self.repo).fichero
        for modo, decision in (("claude", "ask"), ("agente", "deny")):
            with self.subTest(modo):
                self.assertEqual(self.escribir(fichero, "{}", modo=modo)[0], decision)
                self.assertEqual(self.bash(f"rm {fichero}", modo=modo)[0], decision)
        for orden in ("managents reglas apagar vetado", "managents reglas encender vetado Demo"):
            self.assertIn("la persona desde su terminal", self.bash(orden)[1])


class EnGit(ConSkills):
    """Con git de verdad y el guion suelto, como se instala."""

    def setUp(self):
        super().setUp()
        self.entorno = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, "HOME": str(self.raiz), "GIT_CONFIG_NOSYSTEM": "1"}
        shutil.copy(guardian.__file__, self.propia / "guardian.py")
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "p")
        self.git("config", "user.email", "p@example.invalid")
        self.confirmar("i.txt", "i")
        self.git("config", "hook.managents.command", f"{sys.executable} -I -S {self.propia / 'guardian.py'} git")
        self.git("config", "hook.managents.event", "reference-transaction")
        if self.git("hook", "list", "reference-transaction", bien=None).stdout.strip() != "managents":
            self.skipTest("este git no admite ganchos en la configuración")

    def git(self, *orden, bien=True, carpeta=None):
        hecho = subprocess.run(["git", *orden], cwd=carpeta or self.repo, env=self.entorno, capture_output=True, text=True)
        if bien is not None:
            self.assertEqual(hecho.returncode == 0, bien, f"{orden}: {hecho.stderr}")
        return hecho

    def confirmar(self, ruta, texto, *opciones, bien=True):
        (self.repo / ruta).write_text(texto)
        self.git("add", ruta)
        return self.git("commit", "-qm", ruta, *opciones, bien=bien)

    MALA = "select has_table_privilege('t');\n"

    def test_rechaza_el_commit_que_incumple_aunque_pida_saltarse_los_ganchos(self):
        antes = self.git("rev-parse", "HEAD").stdout
        dicho = self.confirmar("V1.sql", f"a\n{self.MALA}", "--no-verify", bien=False)
        self.assertIn("«vetado»", dicho.stderr)
        self.assertIn("V1.sql", dicho.stderr)
        self.assertEqual(self.git("rev-parse", "HEAD").stdout, antes)

    def test_una_apagada_aqui_pasa_tambien_en_un_worktree_y_al_encenderla_vuelve(self):
        self.git("worktree", "add", "-q", str(self.raiz / "wt"))
        with mock.patch.dict(os.environ, self.entorno, clear=True):
            suyas = guardian.Apagadas(self.propia, self.repo)
        suyas.guardar({"vetado"})
        self.confirmar("V1.sql", self.MALA)
        (self.raiz / "wt" / "V2.sql").write_text(self.MALA)
        self.git("add", "V2.sql", carpeta=self.raiz / "wt")
        self.git("commit", "-qm", "x", carpeta=self.raiz / "wt")
        suyas.guardar(set())
        self.confirmar("V3.sql", self.MALA, bien=False)

    def test_el_mismo_texto_en_otro_fichero_o_uno_bueno_pasan(self):
        self.confirmar("notas.md", self.MALA)
        self.confirmar("V1.sql", "select 1;\n")

    def test_no_se_cuela_haciendo_el_commit_sin_rama(self):
        self.git("checkout", "-q", "--detach")
        self.confirmar("V1.sql", self.MALA)
        self.git("branch", "otra", bien=False)
        self.git("checkout", "-qb", "otra", bien=False)

    def test_una_excepcion_vale_para_un_commit(self):
        self.memoria.permitir("vetado")
        self.confirmar("V1.sql", self.MALA)
        self.confirmar("V2.sql", self.MALA, bien=False)

    def test_lo_que_viene_de_fuera_y_lo_que_ya_estaba_no_estorban(self):
        otro = self.raiz / "otro"
        self.git("clone", "-q", str(self.repo), str(otro))
        (otro / "V9.sql").write_text(self.MALA)
        self.git("add", ".", carpeta=otro)
        self.git("-c", "user.name=o", "-c", "user.email=o@example.invalid", "commit", "-qm", "ajeno", carpeta=otro)
        self.git("remote", "add", "o", str(otro))
        self.git("fetch", "-q", "o")
        self.confirmar("a.txt", "a")
        self.git("merge", "-q", "--no-edit", "o/main")
        self.confirmar("V9.sql", f"{self.MALA}select 1;\n")
        self.confirmar("b.txt", "b")
        self.git("commit", "-q", "--amend", "-m", "c")
        self.git("reset", "-q", "--hard", "HEAD~1")

    def test_ve_lo_que_mete_la_propia_fusion(self):
        self.git("checkout", "-qb", "rama")
        self.confirmar("V1.sql", "uno\n")
        self.git("checkout", "-q", "main")
        self.confirmar("V1.sql", "dos\n")
        self.git("merge", "rama", bien=False)
        (self.repo / "V1.sql").write_text(self.MALA)
        self.git("add", ".")
        self.assertIn("«vetado»", self.git("commit", "-qm", "fusión", bien=False).stderr)

    def test_si_el_guardian_falta_o_se_rompe_no_se_mueve_ninguna_rama(self):
        (self.skills / "git-github" / "reglas.json").write_text("{")
        self.assertIn("reglas.json", self.confirmar("a.txt", "a", bien=False).stderr)
        (self.propia / "guardian.py").unlink()
        self.confirmar("b.txt", "b", bien=False)


class LasFases(ConSkills):
    def test_solo_mira_en_la_que_se_puede_parar(self):
        (self.propia / "ajustes.json").unlink()
        with mock.patch("sys.stderr", io.StringIO()):
            codigos = {fase: guardian.main(["git", fase], io.StringIO(""), None, self.propia) for fase in ("preparing", "prepared", "committed", "aborted")}
        self.assertEqual(codigos, {"preparing": 0, "prepared": 1, "committed": 0, "aborted": 0})


class ElDiff(unittest.TestCase):
    def test_una_linea_que_parece_cabecera_no_cambia_de_fichero(self):
        diff = "diff --git a/a.sql b/a.sql\n--- a/a.sql\n+++ b/a.sql\n@@ -1 +1,2 @@\n-x\n+++ b/otro\n+y\ndiff --git a/b b/b\n--- a/b\n+++ /dev/null\n@@ -1 +0,0 @@\n-z\n"
        self.assertEqual(list(guardian.anadidas(diff)), [("a.sql", "++ b/otro"), ("a.sql", "y")])


class LosMensajes(unittest.TestCase):
    def test_estan_en_todos_los_idiomas(self):
        self.assertEqual(guardian.MENSAJES["es"].keys(), guardian.MENSAJES["en"].keys())


if __name__ == "__main__":
    unittest.main()
