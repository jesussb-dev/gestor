"""OpenCode como segunda herramienta: su orden, su configuración y su paso por el panel."""

import contextlib
import json
import shutil
import sqlite3
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from managents import config, servicios, servidor, sesiones, vivo
from managents.herramientas import Capacidades, FalloDeHerramienta, opencode_base
from managents.herramientas.detectar import SIN_MODELO, Detectada
from managents.herramientas.opencode import FRENO, GANCHO, OpenCode
from managents.herramientas.opencode_agentes import AgentesDeOpenCode
from tests.test_config import CarpetaTemporal
from tests.test_precalentar import Lenta
from tests.test_servicios import Maquina
from tests.test_servidor import ID, ConServidor

PROYECTO = SimpleNamespace(nombre="Demo")
MODELO = "opencode/deepseek-v4.1-flash-free"
SES = "ses_d73bbef65ffeq3bCG7sgHzEyMd"  # un identificador como los de la 1.19.6

# Las dos tablas que lee ManAgents, tal como las crea OpenCode 1.19.6 (copiadas de una base real).
ESQUEMA_1_19_6 = """
CREATE TABLE `session` (
  `id` text PRIMARY KEY, `project_id` text NOT NULL, `workspace_id` text, `parent_id` text,
  `slug` text NOT NULL, `directory` text NOT NULL, `path` text, `title` text NOT NULL,
  `version` text NOT NULL, `share_url` text, `summary_additions` integer, `summary_deletions` integer,
  `summary_files` integer, `summary_diffs` text, `metadata` text, `cost` real DEFAULT 0 NOT NULL,
  `tokens_input` integer DEFAULT 0 NOT NULL, `tokens_output` integer DEFAULT 0 NOT NULL,
  `tokens_reasoning` integer DEFAULT 0 NOT NULL, `tokens_cache_read` integer DEFAULT 0 NOT NULL,
  `tokens_cache_write` integer DEFAULT 0 NOT NULL, `revert` text, `permission` text, `agent` text,
  `model` text, `time_created` integer NOT NULL, `time_updated` integer NOT NULL, `time_compacting` integer,
  `time_archived` integer,
  CONSTRAINT `fk_session_project_id_project_id_fk` FOREIGN KEY (`project_id`) REFERENCES `project`(`id`) ON DELETE CASCADE
);
CREATE TABLE `message` (
  `id` text PRIMARY KEY, `session_id` text NOT NULL, `time_created` integer NOT NULL,
  `time_updated` integer NOT NULL, `data` text NOT NULL,
  CONSTRAINT `fk_message_session_id_session_id_fk` FOREIGN KEY (`session_id`) REFERENCES `session`(`id`) ON DELETE CASCADE
);
"""


def crear_base(datos, sesiones=(), mensajes=(), esquema=ESQUEMA_1_19_6):
    """Una `opencode.db` en `datos` con esas sesiones (diccionarios con las columnas que cambian) y
    esos mensajes (`(sesion, data, creado_ms)`; `data` es un diccionario o el texto crudo)."""
    datos = Path(datos)
    datos.mkdir(parents=True, exist_ok=True)
    with contextlib.closing(sqlite3.connect(datos / "opencode.db")) as base, base:
        base.executescript(esquema)
        for sesion in sesiones:
            fila = {"project_id": "p", "slug": "s", "title": "", "version": "1.19.6", "time_created": 1, **sesion}
            fila.setdefault("time_updated", fila["time_created"])
            base.execute(
                f"INSERT INTO session ({', '.join(fila)}) VALUES ({', '.join('?' * len(fila))})", list(fila.values())
            )
        for numero, (sesion, data, creado) in enumerate(mensajes):
            crudo = data if isinstance(data, str) else json.dumps(data)
            base.execute(
                "INSERT INTO message (id, session_id, time_created, time_updated, data) VALUES (?, ?, ?, ?, ?)",
                (f"msg_{numero}", sesion, creado, creado, crudo),
            )


def respuesta(total, acabada=True, coste=0.0, creado=1):
    """El `data` de un mensaje del asistente, con la forma de la 1.19.6."""
    tiempo = {"created": creado, **({"completed": creado + 1} if acabada else {})}
    return {"role": "assistant", "cost": coste, "tokens": {"total": total}, "time": tiempo}


class LaBase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name)
        self.datos = self.raiz / "opencode"
        self.carpeta = self.raiz / "Projects" / "Demo"
        self.carpeta.mkdir(parents=True)

    def test_da_las_de_la_carpeta_con_titulo_fecha_contexto_y_coste(self):
        otra = self.raiz / "Projects" / "Otra"
        crear_base(self.datos, [
            {"id": "ses_vieja00000000", "directory": str(self.carpeta), "title": "La vieja", "cost": 0.5, "time_updated": 1_700_000_000_000},
            {"id": "ses_nueva00000000", "directory": str(self.carpeta), "title": "La nueva", "cost": 1.25, "time_updated": 1_800_000_000_000},
            {"id": "ses_ajena00000000", "directory": str(otra), "title": "Ajena", "time_updated": 1_900_000_000_000},
        ])
        lista = opencode_base.sesiones_de(self.datos, self.carpeta)
        self.assertEqual([s.id for s in lista], ["ses_nueva00000000", "ses_vieja00000000"])
        nueva = lista[0]
        self.assertEqual((nueva.titulo, nueva.coste, nueva.herramienta), ("La nueva", 1.25, "opencode"))
        self.assertEqual((nueva.fecha, nueva.rama), ("2027-01-15T08:00:00.000Z", ""))

    def test_el_contexto_es_el_del_ultimo_mensaje_acabado(self):
        crear_base(
            self.datos,
            [{"id": "ses_con000000000", "directory": str(self.carpeta), "time_updated": 2},
             {"id": "ses_sin000000000", "directory": str(self.carpeta), "time_updated": 1}],
            [("ses_con000000000", respuesta(100), 10), ("ses_con000000000", {"role": "user", "time": {"created": 15}}, 15),
             ("ses_con000000000", respuesta(300), 20), ("ses_con000000000", respuesta(900, acabada=False), 30)],
        )
        con, sin = opencode_base.sesiones_de(self.datos, self.carpeta)
        self.assertEqual((con.contexto, sin.contexto), (300, None))

    def test_sin_subagentes_ni_archivadas(self):
        crear_base(self.datos, [
            {"id": "ses_madre0000000", "directory": str(self.carpeta)},
            {"id": "ses_hija00000000", "directory": str(self.carpeta), "parent_id": "ses_madre0000000"},
            {"id": "ses_archivada000", "directory": str(self.carpeta), "time_archived": 5},
        ])
        self.assertEqual([s.id for s in opencode_base.sesiones_de(self.datos, self.carpeta)], ["ses_madre0000000"])

    def test_una_respuesta_acabada_sin_contexto_no_borra_el_anterior(self):
        sesion = "ses_cero00000000"
        crear_base(
            self.datos,
            [{"id": sesion, "directory": str(self.carpeta)}],
            [(sesion, respuesta(400), 10), (sesion, respuesta(0), 20), (sesion, respuesta(None), 30), (sesion, respuesta(True), 40), (sesion, respuesta("9"), 50)],
        )
        self.assertEqual([s.contexto for s in opencode_base.sesiones_de(self.datos, self.carpeta)], [400])

    def test_un_mensaje_roto_no_estropea_la_lista(self):
        crear_base(
            self.datos,
            [{"id": "ses_rota00000000", "directory": str(self.carpeta)}],
            [("ses_rota00000000", respuesta(400), 10), ("ses_rota00000000", "no es json", 20)],
        )
        (sesion,) = opencode_base.sesiones_de(self.datos, self.carpeta)
        self.assertEqual(sesion.contexto, 400)

    def test_la_carpeta_por_enlace_simbolico(self):
        enlace = self.raiz / "enlace"
        enlace.symlink_to(self.carpeta)
        crear_base(self.datos, [{"id": "ses_real00000000", "directory": str(self.carpeta)}])
        self.assertEqual([s.id for s in opencode_base.sesiones_de(self.datos, enlace)], ["ses_real00000000"])

    def test_sin_base_es_lista_vacia(self):
        self.assertEqual(opencode_base.sesiones_de(self.datos, self.carpeta), [])
        self.assertFalse((self.datos / "opencode.db").exists())  # leer no la crea

    def test_otro_esquema_avisa(self):
        crear_base(self.datos, esquema="CREATE TABLE session (id text, directory text, title text);")
        with self.assertRaisesRegex(FalloDeHerramienta, "No se pudieron leer las sesiones de OpenCode"):
            opencode_base.sesiones_de(self.datos, self.carpeta)

    def test_el_coste_suma_el_de_sus_subagentes(self):
        aqui, fuera = str(self.carpeta), str(self.raiz / "otra")
        crear_base(self.datos, [
            {"id": "ses_madre0000000", "directory": aqui, "cost": 0.5},
            {"id": "ses_hija00000000", "directory": aqui, "cost": 2, "parent_id": "ses_madre0000000"},
            {"id": "ses_nieta0000000", "directory": fuera, "cost": 4, "parent_id": "ses_hija00000000", "time_archived": 1},
            {"id": "ses_ajena0000000", "directory": fuera, "cost": 8},
            {"id": "ses_sola00000000", "directory": aqui, "cost": 16},
        ])
        costes = {s.id: s.coste for s in opencode_base.sesiones_de(self.datos, self.carpeta)}
        self.assertEqual(costes, {"ses_madre0000000": 6.5, "ses_sola00000000": 16})

    def test_un_subagente_sin_un_coste_que_sumar_no_estropea_el_de_su_sesion(self):
        aqui = str(self.carpeta)
        crear_base(self.datos, [
            {"id": "ses_madre0000000", "directory": aqui, "cost": 0.5},
            {"id": "ses_hija00000000", "directory": aqui, "cost": "raro", "parent_id": "ses_madre0000000"},
        ])
        self.assertEqual([s.coste for s in opencode_base.sesiones_de(self.datos, self.carpeta)], [0.5])

    def test_una_columna_de_otro_tipo_avisa_y_no_tumba(self):
        crear_base(self.datos, [{"id": "ses_textual000000", "directory": str(self.carpeta), "time_updated": "2026-12-19T00:00:00Z"}])
        with self.assertRaisesRegex(FalloDeHerramienta, "No se pudieron leer las sesiones de OpenCode"):
            opencode_base.sesiones_de(self.datos, self.carpeta)

    def test_una_carpeta_de_datos_relativa(self):
        crear_base(self.datos, [{"id": "ses_relativa000000", "directory": str(self.carpeta)}])
        with contextlib.chdir(self.raiz):
            self.assertEqual([s.id for s in opencode_base.sesiones_de(Path("opencode"), self.carpeta)], ["ses_relativa000000"])
            self.assertEqual(opencode_base.uso_desde(Path("opencode"), 0, 3600, 2)["tramos"], [0, 0])

    def test_los_identificadores_de_opencode(self):
        self.assertTrue(sesiones.es_id_de_opencode("ses_d73bbef65ffeq3bCG7sgHzEyMd"))
        for malo in ("-s", "ses_", "ses_a b", ID, None, "ses_d73bbef65ffeq3bCG7sgHzEyMd\n"):
            with self.subTest(malo=malo):
                self.assertFalse(sesiones.es_id_de_opencode(malo))


class Adaptador(unittest.TestCase):
    def test_declara_lo_que_ofrece(self):
        self.assertEqual(
            OpenCode(MODELO).capacidades,
            Capacidades(
                reanudar=True, nombrar=False, listar_sesiones=True, uso=True, en_vivo=True, agente=True,
                continuar_ultima=True, borrar=True,
            ),
        )

    def test_no_lista_lo_que_no_se_podria_reanudar(self):
        with tempfile.TemporaryDirectory() as tmp:
            crear_base(tmp, [{"id": SES, "directory": "/p/demo"}, {"id": "--help", "directory": "/p/demo"}])
            lista = OpenCode(MODELO, datos=tmp).listar_sesiones(SimpleNamespace(ruta=Path("/p/demo")), None)
        self.assertEqual([s.id for s in lista], [SES])

    def test_reanudar_pide_esa_sesion_y_rechaza_lo_que_no_es_un_id(self):
        orden = OpenCode(MODELO).orden_de_sesion(PROYECTO, None, Path("/r.md"), "hoy", reanudar=SES)
        self.assertEqual(orden[-2:], ["-s", SES])
        self.assertNotIn("--continue", orden)
        with self.assertRaises(ValueError):
            OpenCode(MODELO).orden_de_sesion(PROYECTO, None, Path("/r.md"), "hoy", reanudar="--help")

    def test_la_orden_fija_el_modelo_y_pasa_el_resumen_por_la_configuracion_de_la_sesion(self):
        orden = OpenCode(MODELO, ejecutable="/opt/opencode").orden_de_sesion(PROYECTO, None, Path("/c/r ä.md"), "hoy")
        self.assertEqual(orden[0], "env")
        variable, *resto = orden[1:]
        self.assertEqual(resto, ["/opt/opencode", "-m", MODELO])
        nombre, contenido = variable.split("=", 1)
        self.assertEqual(nombre, "OPENCODE_CONFIG_CONTENT")
        self.assertEqual(json.loads(contenido), {"instructions": ["/c/r ä.md"]})

    def test_con_avisos_la_sesion_carga_el_plugin_de_en_vivo_y_sabe_donde_apuntar(self):
        orden = OpenCode(MODELO).orden_de_sesion(PROYECTO, None, Path("/r.md"), "hoy", avisos=Path("/c/avisos.jsonl"))
        self.assertEqual(orden[0], "env")
        ajustes = json.loads(orden[1].split("=", 1)[1])
        self.assertEqual(ajustes["plugin"], [GANCHO.as_uri()])
        self.assertEqual(ajustes["instructions"], ["/r.md"])
        self.assertEqual(orden[2:4], ["MANAGENTS_AVISOS=/c/avisos.jsonl", f"MANAGENTS_MODELO={MODELO}"])
        self.assertEqual(orden[4], f"MANAGENTS_FRENO={FRENO}")
        self.assertTrue(GANCHO.is_file())
        sin = OpenCode(MODELO).orden_de_sesion(PROYECTO, None, Path("/r.md"), "hoy")
        self.assertNotIn("plugin", json.loads(sin[1].split("=", 1)[1]))
        self.assertFalse(any(parte.startswith("MANAGENTS_AVISOS") for parte in sin))

    def test_precalentar_carga_el_mismo_plugin_sin_abrir_la_interfaz(self):
        herramienta = OpenCode(MODELO, ejecutable="/opt/opencode")
        orden = herramienta.orden_de_precalentar()
        self.assertEqual(orden[0], "env")
        self.assertEqual(json.loads(orden[1].split("=", 1)[1]), {"plugin": [GANCHO.as_uri()]})
        self.assertEqual(orden[2:], ["/opt/opencode", "debug", "config"])
        sesion = herramienta.orden_de_sesion(PROYECTO, None, Path("/r.md"), "hoy", avisos=Path("/c/avisos.jsonl"))
        self.assertEqual(json.loads(sesion[1].split("=", 1)[1])["plugin"], [GANCHO.as_uri()])

    def test_preparar_deja_un_fichero_de_avisos_y_ningun_ajuste(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ajustes, avisos = OpenCode(MODELO).preparar_ganchos(SimpleNamespace(cache=Path(carpeta)))
            self.assertIsNone(ajustes)
            self.assertTrue(avisos.is_file())
            self.assertEqual(avisos.parent, Path(carpeta) / "vivo")

    def test_continuar_retoma_la_ultima_de_la_carpeta(self):
        orden = OpenCode(MODELO).orden_de_sesion(PROYECTO, None, Path("/r.md"), "hoy", continuar=True)
        self.assertEqual(orden[-1], "--continue")
        self.assertNotIn("--continue", OpenCode(MODELO).orden_de_sesion(PROYECTO, None, Path("/r.md"), "hoy"))


PRUEBA_DEL_PLUGIN = """
const { default: plugin } = await import(process.argv[1]);
const ganchos = await plugin.server();
const ruta = process.argv[2];
await ganchos.event?.({ event: { type: 'session.created', properties: { sessionID: 'ses_d73bbef65ffeq3bCG7sgHzEyMd', info: { id: 'ses_d73bbef65ffeq3bCG7sgHzEyMd' } } } });
await ganchos.event?.({ event: { type: 'session.created', properties: { info: { id: 'ses_hijadesubagente00', parentID: 'ses_d73bbef65ffeq3bCG7sgHzEyMd' } } } });
await ganchos['chat.message']?.({}, { parts: [] });
// Lo que manda el subagente, con su propio contexto y su modelo.
await ganchos['chat.message']?.({ sessionID: 'ses_hijadesubagente00' }, { parts: [] });
await ganchos.event?.({ event: { type: 'message.updated', properties: { info: { id: 'h1', sessionID: 'ses_hijadesubagente00', role: 'assistant', modelID: 'otro', tokens: { total: 9 }, time: { completed: 1 } } } } });
await ganchos.event?.({ event: { type: 'session.idle', properties: { sessionID: 'ses_hijadesubagente00' } } });
await ganchos['tool.execute.before']?.({ tool: 'read', callID: 'c1' }, { args: { filePath: ruta } });
await ganchos['tool.execute.after']?.({ tool: 'read', callID: 'c1', args: { filePath: ruta } }, {});
await ganchos['tool.execute.before']?.({ tool: 'write', callID: 'c2' }, { args: { filePath: ruta + '.nuevo', content: 'SECRETO' } });
await ganchos['tool.execute.before']?.({ tool: 'bash', callID: 'c3' }, { args: { command: 'ls' } });
const asistente = (id, total, completo) => ({ event: { type: 'message.updated', properties: { info: { id, role: 'assistant', modelID: 'm', tokens: { total }, time: completo ? { completed: 1 } : {} } } } });
await ganchos.event?.(asistente('m1', 500, false));
await ganchos.event?.(asistente('m1', 500, true));
await ganchos.event?.(asistente('m1', 500, true));
await ganchos.event?.(asistente('m2', 0, true));
await ganchos.event?.({ event: { type: 'session.idle', properties: {} } });
"""


# Cada mensaje, como lo manda OpenCode 1.19.6: `chat.message` y luego `chat.params` del título y de la
# respuesta. Imprime, por mensaje, el error de cada petición (null si sale).
PRUEBA_DEL_FRENO = """
const { default: plugin } = await import(process.argv[1]);
// 'retomada' es de un subagente de antes de abrir OpenCode: sin `session.created`, solo lo sabe OpenCode.
const get = async ({ path }) => {
  if (path.id === 'rota') throw new Error('no responde');
  return { data: { id: path.id, parentID: path.id === 'retomada' ? 'madre' : undefined } };
};
const ganchos = await plugin.server({ client: { session: { get } } });
await ganchos.event({ event: { type: 'session.created', properties: { info: { id: 'hija', parentID: 'madre' } } } });
const salidas = [];
for (const [sessionID, providerID, modelID] of JSON.parse(process.argv[2])) {
  await ganchos['chat.message']({ sessionID }, { message: { model: { providerID, modelID } }, parts: [] });
  const errores = [];
  for (const agent of ['title', 'build']) {
    try { await ganchos['chat.params']({ sessionID, agent }, {}); errores.push(null); } catch (e) { errores.push(e.message); }
  }
  salidas.push(errores);
}
console.log(JSON.stringify(salidas));
"""


@unittest.skipUnless(shutil.which("node"), "hace falta node")
class ElFrenoDelModelo(unittest.TestCase):
    def enviar(self, *mensajes, pedido="p/bueno"):
        with tempfile.TemporaryDirectory() as carpeta:
            entorno = {"PATH": "/usr/bin:/bin", "MANAGENTS_AVISOS": str(Path(carpeta) / "a.jsonl")}
            if pedido:
                entorno["MANAGENTS_MODELO"] = pedido
                entorno["MANAGENTS_FRENO"] = FRENO
            resultado = subprocess.run(
                [shutil.which("node"), "--input-type=module", "-e", PRUEBA_DEL_FRENO, GANCHO.as_uri(), json.dumps(mensajes)],
                env=entorno, capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(resultado.returncode, 0, resultado.stderr)
            return json.loads(resultado.stdout)

    def test_corta_el_primer_envio_a_otro_modelo_tambien_el_titulo_y_deja_pasar_el_segundo(self):
        primero, segundo = self.enviar(["madre", "p", "gratis"], ["madre", "p", "gratis"])
        for error in primero:
            self.assertRegex(error or "", "no se ha enviado. Iba a p/gratis y el panel pidió p/bueno")
        self.assertEqual(segundo, [None, None])

    def test_avisa_una_vez_por_cada_modelo_distinto(self):
        salidas = self.enviar(["madre", "p", "uno"], ["madre", "p", "uno"], ["madre", "p", "dos"])
        self.assertEqual([bool(s[1]) for s in salidas], [True, False, True])

    def test_el_modelo_pedido_pasa_aunque_lleve_barras(self):
        self.assertEqual(self.enviar(["madre", "p", "casa/bueno"], pedido="p/casa/bueno"), [[None, None]])

    def test_un_subagente_puede_tener_su_modelo(self):
        self.assertEqual(self.enviar(["hija", "p", "otro"]), [[None, None]])

    def test_un_subagente_retomado_tras_reabrir_opencode_tambien(self):
        self.assertEqual(self.enviar(["retomada", "p", "otro"]), [[None, None]])

    def test_si_no_se_sabe_de_quien_es_la_sesion_se_frena(self):
        self.assertEqual([bool(s[1]) for s in self.enviar(["rota", "p", "otro"])], [True])

    def test_sin_modelo_pedido_no_corta_nada(self):
        self.assertEqual(self.enviar(["madre", "p", "gratis"], pedido=None), [[None, None]])


@unittest.skipUnless(shutil.which("node"), "hace falta node")
class ElPluginDeEnVivo(unittest.TestCase):
    def ejecutar(self, entorno):
        with tempfile.TemporaryDirectory() as carpeta:
            avisos = Path(carpeta) / "avisos.jsonl"
            resultado = subprocess.run(
                [shutil.which("node"), "--input-type=module", "-e", PRUEBA_DEL_PLUGIN, GANCHO.as_uri(), str(Path(carpeta) / "a.txt")],
                env={"PATH": "/usr/bin:/bin", **entorno(avisos)},
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(resultado.returncode, 0, resultado.stderr)
            return [json.loads(linea) for linea in avisos.read_text(encoding="utf-8").splitlines()] if avisos.exists() else None

    def test_apunta_lo_que_vivo_py_entiende_y_nada_mas(self):
        lineas = self.ejecutar(lambda avisos: {"MANAGENTS_AVISOS": str(avisos)})
        self.assertEqual(
            [(l["s"], l.get("h"), l.get("id")) for l in lineas],
            [("inicio", None, None), ("peticion", None, None), ("antes", "Read", "c1"), ("despues", "Read", "c1"),
             ("antes", "Write", "c2"), ("uso", None, None), ("fin", None, None)],
        )
        self.assertEqual(lineas[0]["sesion"], SES)  # la hija (subagente) no apunta su turno, su contexto ni su fin
        self.assertTrue(lineas[4]["nuevo"])
        self.assertNotIn("nuevo", lineas[2])
        self.assertEqual((lineas[5]["contexto"], lineas[5]["modelo"]), (500, "m"))
        self.assertNotIn("SECRETO", json.dumps(lineas))
        # y las líneas son las que Seguimiento sabe leer
        seguimiento = vivo.Seguimiento("/")
        for linea in lineas:
            seguimiento.apuntar(linea)
        self.assertEqual((seguimiento.contexto, seguimiento.trabajando, seguimiento.sesion), (500, False, SES))
        self.assertEqual({a["estado"] for a in seguimiento.archivos(0)}, {"leido"})

    def test_una_sesion_creada_sin_sus_datos_se_le_pregunta_a_opencode(self):
        guion = """
        const { default: plugin } = await import(process.argv[1]);
        const get = async ({ path }) => {
          if (path.id === 'muda') throw new Error('no responde');
          return { data: { id: path.id, parentID: path.id === 'hija' ? 'madre' : undefined } };
        };
        const ganchos = await plugin.server({ client: { session: { get } } });
        for (const sessionID of ['madre', 'hija', 'muda'])
          await ganchos.event({ event: { type: 'session.created', properties: { sessionID } } });
        """
        with tempfile.TemporaryDirectory() as carpeta:
            avisos = Path(carpeta) / "a.jsonl"
            hecho = subprocess.run(
                [shutil.which("node"), "--input-type=module", "-e", guion, GANCHO.as_uri()],
                env={"PATH": "/usr/bin:/bin", "MANAGENTS_AVISOS": str(avisos)}, capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(hecho.returncode, 0, hecho.stderr)
            lineas = [json.loads(linea) for linea in avisos.read_text(encoding="utf-8").splitlines()] if avisos.exists() else []
        self.assertEqual([(l["s"], l["sesion"]) for l in lineas], [("inicio", "madre")])

    def test_sin_fichero_de_avisos_no_hace_nada(self):
        self.assertIsNone(self.ejecutar(lambda avisos: {}))


class Configuracion(CarpetaTemporal):
    def cargar(self, contenido):
        ruta = self.raiz / "config.json"
        ruta.write_text(json.dumps(contenido), encoding="utf-8")
        return config.cargar(ruta)

    def test_por_defecto_solo_esta_claude_code(self):
        c = config.cargar(self.raiz / "no-existe.json")
        self.assertEqual((c.herramientas, c.herramienta), ({}, "claude-code"))

    def test_se_define_opencode_con_su_modelo(self):
        c = self.cargar({"herramientas": {"opencode": {"modelo": MODELO}}, "herramienta": "opencode"})
        self.assertEqual(c.herramientas, {"opencode": {"modelo": MODELO}})
        self.assertEqual(c.herramienta, "opencode")

    def test_la_carpeta_de_datos_de_opencode(self):
        self.assertEqual(config.cargar(self.raiz / "no-existe.json").opencode, Path.home() / ".local" / "share" / "opencode")
        self.assertEqual(self.cargar({"opencode": "~/oc"}).opencode, Path.home() / "oc")

    def test_sin_modelo_se_admite_porque_lo_busca_la_deteccion(self):
        self.assertEqual(self.cargar({"herramientas": {"opencode": {"ejecutable": "/o/oc"}}}).herramientas, {"opencode": {"ejecutable": "/o/oc"}})
        self.assertEqual(self.cargar({"herramientas": {"opencode": {}}}).herramientas, {"opencode": {}})

    def test_la_de_siempre_puede_ser_una_que_solo_se_detecta(self):
        self.assertEqual(self.cargar({"herramienta": "opencode"}).herramienta, "opencode")

    def test_se_rechaza_lo_que_no_se_conoce(self):
        for malo, motivo in (
            ({"herramientas": {"codex": {"modelo": "x"}}}, "desconocida «codex»"),
            ({"herramientas": {"opencode": {"modelo": "x", "otra": 1}}}, "solo admite"),
            ({"herramientas": {"opencode": {"modelo": ""}}}, "opencode.modelo"),
            ({"herramientas": []}, "debe ser un objeto"),
            ({"herramienta": "codex"}, "«herramienta» es «codex», que no se conoce. Valen: claude-code, opencode"),
            ({"herramienta": 3}, "nombre de una herramienta"),
        ):
            with self.subTest(malo=malo), self.assertRaisesRegex(config.ConfiguracionInvalida, motivo):
                self.cargar(malo)


class ElPanelLasMontaDeLoDetectado(ConServidor):
    def test_las_otras_herramientas_salen_de_lo_detectado(self):
        panel = servidor.Panel(
            config.Configuracion(opencode=Path("/datos/oc"), datos=Path("/datos/managents")), detectadas=[Detectada("opencode", "/o/oc", MODELO)]
        )
        self.addCleanup(panel.vigia.parar)
        opencode = panel.otras["opencode"]
        self.assertEqual((opencode.modelo, opencode.ejecutable, opencode.datos), (MODELO, "/o/oc", Path("/datos/oc")))
        # Sus agentes, en los datos de ManAgents de esa configuración, y con ese `opencode` y esa base.
        encargado = opencode.encargado
        self.assertEqual(
            (encargado.carpeta, encargado.opencode, encargado.datos), (Path("/datos/managents/opencode-agentes"), "/o/oc", Path("/datos/oc"))
        )
        self.assertEqual(panel.no_disponibles, {})
        # Lo configurado no basta: tiene que estar en el equipo.
        solo_configurada = servidor.Panel(config.Configuracion(herramientas={"opencode": {"modelo": MODELO}}))
        self.addCleanup(solo_configurada.vigia.parar)
        self.assertEqual(solo_configurada.otras, {})

    def test_cada_herramienta_se_monta_con_su_adaptador(self):
        configuracion = config.Configuracion(datos=Path("/datos/managents"))
        codex, suya = Detectada("codex", "/o/codex", "gpt-x"), SimpleNamespace(nombre="codex")
        montadas = []

        def montar_codex(detectada, configuracion):
            montadas.append((detectada, configuracion))
            return suya

        with mock.patch.dict(servidor.ADAPTADORES, {"codex": montar_codex}):
            panel = servidor.Panel(configuracion, detectadas=[Detectada("opencode", "/o/oc", MODELO), codex])
        self.addCleanup(panel.vigia.parar)
        self.assertIsInstance(panel.otras["opencode"], OpenCode)
        self.assertIs(panel.otras["codex"], suya)
        self.assertEqual(montadas, [(codex, configuracion)])

    def test_una_sin_adaptador_no_se_monta_como_si_fuera_otra(self):
        with self.assertRaisesRegex(KeyError, "inventada"):
            servidor.Panel(config.Configuracion(), detectadas=[Detectada("inventada", "/o/inventada", MODELO)])

    def test_una_que_no_se_puede_usar_no_se_monta_ni_se_precalienta(self):
        panel = servidor.Panel(config.Configuracion(), detectadas=[Detectada("opencode", "/o/oc", None, SIN_MODELO)])
        self.addCleanup(panel.vigia.parar)
        self.assertEqual(panel.otras, {})
        self.assertEqual(panel.no_disponibles, {"opencode": SIN_MODELO})
        panel.precalentar(ejecutar=lambda *_, **__: self.fail("no se precalienta"))
        self.assertEqual(panel.precalentados, {})


class ConOpenCode(ConServidor):
    def setUp(self):
        super().setUp()
        self.datos_opencode = self.configuracion.datos.parent / "opencode"
        crear_base(
            self.datos_opencode,
            [{"id": SES, "directory": str(self.repo), "title": "Con OpenCode", "cost": 0.42, "time_updated": 1_796_000_000_000},
             {"id": "ses_deotracarpeta0000", "directory": str(self.repo.parent / "SinFicha"), "title": "De otra carpeta"}],
            [(SES, respuesta(8298), 1_796_000_000_000)],
        )
        self.maquina = Maquina()
        encargado = AgentesDeOpenCode(
            self.configuracion.datos / "opencode-agentes", datos=self.datos_opencode, ejecutar=self.maquina.ejecutar, camino="/usr/bin"
        )
        self.panel.otras = {"opencode": OpenCode(MODELO, datos=self.datos_opencode, encargado=encargado)}

    def test_el_detalle_mezcla_las_dos_herramientas_por_fecha(self):
        _, datos = self.pedir("GET", "/api/proyecto?nombre=Demo")
        self.assertEqual([(s["id"], s["herramienta"]) for s in datos["sesiones"]], [(SES, "opencode"), (ID, "claude-code")])
        self.assertEqual((datos["sesiones"][0]["contexto"], datos["sesiones"][0]["coste"]), (8298, 0.42))
        self.assertEqual(datos["aviso_sesiones"], [])

    def test_las_de_opencode_se_borran_con_opencode(self):
        # Comprobado con la 1.19.6: `opencode session delete` la quita de su base con todo lo suyo.
        _, datos = self.pedir("GET", "/api/proyecto?nombre=Demo")
        self.assertEqual([(s["id"], s["borrable"]) for s in datos["sesiones"]], [(SES, True), (ID, True)])
        estado, datos = self.pedir("POST", "/api/borrar", {"proyecto": "Demo", "sesion": SES})
        self.assertEqual((estado, datos), (200, {"borrada": SES}))
        self.assertEqual([paso["orden"] for paso in self.maquina.lanzadas(["opencode"])], [["opencode", "session", "delete", SES]])

    def test_si_opencode_no_la_borra_se_cuenta(self):
        self.maquina.responder(["opencode", "session"], servicios.Resultado(1, "", "Error: database is locked"))
        estado, datos = self.pedir("POST", "/api/borrar", {"proyecto": "Demo", "sesion": SES})
        self.assertEqual((estado, datos["error"]), (500, "No se pudo borrar la conversación: Error: database is locked"))

    def test_la_lista_de_proyectos_cuenta_las_dos(self):
        _, datos = self.pedir("GET", "/api/proyectos")
        demo = next(p for p in datos["proyectos"] if p["nombre"] == "Demo")
        self.assertEqual((demo["sesiones"], demo["ultima_actividad"]), (2, "2026-11-30T00:53:20.000Z"))

    def test_el_coste_de_opencode_va_al_libro(self):
        self.pedir("GET", "/api/proyecto?nombre=Demo")
        libro = (self.configuracion.datos / "libro.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertIn(("Demo", "opencode", SES, 0.42), [(l["p"], l["h"], l["s"], l["c"]) for l in map(json.loads, libro)])

    def test_reanudar_una_de_opencode_dentro_y_fuera(self):
        estado, datos = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "reanudar": SES})
        self.assertEqual(estado, 200)
        (pedida,) = self.abiertas.pedidas
        self.assertEqual(pedida["orden"][-2:], ["-s", SES])
        self.assertEqual((pedida["sesion"], pedida["titulo"]), (SES, "Con OpenCode"))
        self.assertEqual(json.loads(pedida["orden"][1].split("=", 1)[1])["plugin"], [GANCHO.as_uri()])
        (seguida,) = self.panel.vigia._seguidas.values()
        self.assertEqual(seguida.sesion, SES)
        _, otra_vez = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "reanudar": SES})
        self.assertEqual(otra_vez["terminal"]["id"], datos["terminal"]["id"])
        self.assertEqual(len(self.abiertas.pedidas), 1)
        self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "reanudar": SES, "fuera": True})
        self.assertEqual(self.lanzamientos[0][1][-2:], ["-s", SES])

    def test_reanudar_una_de_claude_en_un_proyecto_de_opencode(self):
        ficha = self.notas / "Ficha.md"
        ficha.write_text(ficha.read_text(encoding="utf-8").replace("estado: activo", "estado: activo\nherramienta: opencode"), encoding="utf-8")
        estado, _ = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "reanudar": ID, "fuera": True})
        self.assertEqual(estado, 200)
        orden = self.lanzamientos[0][1]
        self.assertEqual(orden[-2:], ["--resume", ID])
        self.assertNotIn("opencode", orden)

    def test_una_base_ilegible_avisa_y_deja_las_de_claude(self):
        (self.datos_opencode / "opencode.db").unlink()
        crear_base(self.datos_opencode, esquema="CREATE TABLE session (id text);")
        _, datos = self.pedir("GET", "/api/proyecto?nombre=Demo")
        self.assertEqual([s["id"] for s in datos["sesiones"]], [ID])
        (aviso,) = datos["aviso_sesiones"]
        self.assertIn("No se pudieron leer las sesiones de OpenCode", aviso)
        self.assertEqual(self.pedir("GET", "/api/proyectos")[0], 200)

    def test_el_detalle_dice_con_que_se_puede_abrir_y_la_de_claude_por_defecto(self):
        _, datos = self.pedir("GET", "/api/proyecto?nombre=Demo")
        self.assertEqual(
            datos["herramientas"],
            [
                {"nombre": "claude-code", "continuar_ultima": False, "disponible": True, "motivo": None},
                {"nombre": "opencode", "continuar_ultima": True, "disponible": True, "motivo": None},
            ],
        )
        self.assertEqual(datos["herramienta"], "claude-code")

    def sin_modelo(self):
        self.panel.otras = {}
        self.panel.no_disponibles = {"opencode": SIN_MODELO}

    def test_una_detectada_sin_modelo_se_ve_con_su_motivo_pero_no_abre(self):
        self.sin_modelo()
        _, datos = self.pedir("GET", "/api/proyecto?nombre=Demo")
        self.assertEqual(
            datos["herramientas"][1], {"nombre": "opencode", "continuar_ultima": False, "disponible": False, "motivo": SIN_MODELO}
        )
        for cuerpo in ({}, {"fuera": True}, {"continuar": True}):
            with self.subTest(cuerpo=cuerpo):
                estado, datos = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "herramienta": "opencode", **cuerpo})
                self.assertEqual(estado, 409)
                self.assertEqual(datos["error"], f"opencode no se puede usar: {SIN_MODELO}")
        self.assertEqual((self.abiertas.pedidas, self.lanzamientos), ([], []))

    def test_si_la_de_la_ficha_no_se_puede_usar_se_abre_con_claude_code(self):
        self.sin_modelo()
        ficha = self.notas / "Ficha.md"
        ficha.write_text(ficha.read_text(encoding="utf-8").replace("estado: activo", "estado: activo\nherramienta: opencode"), encoding="utf-8")
        self.assertEqual(self.pedir("GET", "/api/proyecto?nombre=Demo")[1]["herramienta"], "claude-code")

    def test_una_que_no_esta_en_el_equipo_lo_dice(self):
        estado, datos = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "herramienta": "codex"})
        self.assertEqual(estado, 404)
        self.assertEqual(datos["error"], "No hay ninguna herramienta llamada «codex» en este equipo.")

    def test_la_ficha_del_proyecto_elige_su_herramienta(self):
        ficha = self.notas / "Ficha.md"
        ficha.write_text(ficha.read_text(encoding="utf-8").replace("estado: activo", "estado: activo\nherramienta: opencode"), encoding="utf-8")
        self.assertEqual(self.pedir("GET", "/api/proyecto?nombre=Demo")[1]["herramienta"], "opencode")
        ficha.write_text(ficha.read_text(encoding="utf-8").replace("herramienta: opencode", "herramienta: codex"), encoding="utf-8")
        self.assertEqual(self.pedir("GET", "/api/proyecto?nombre=Demo")[1]["herramienta"], "claude-code")

    def test_la_sesion_nueva_con_opencode_se_abre_dentro_con_su_plugin_de_en_vivo(self):
        estado, datos = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "herramienta": "opencode"})
        self.assertEqual(estado, 200)
        (pedida,) = self.abiertas.pedidas
        orden = pedida["orden"]
        self.assertEqual(orden[0], "env")
        self.assertEqual([orden[3], *orden[5:7]], [f"MANAGENTS_MODELO={MODELO}", "opencode", "-m"])
        instrucciones = json.loads(orden[1].split("=", 1)[1])["instructions"]
        self.assertIn("Una cosa de prueba.", Path(instrucciones[0]).read_text(encoding="utf-8"))
        self.assertEqual(pedida["directorio"], self.repo)
        self.assertEqual(pedida["titulo"], "Demo · 2026-11-12 · opencode")
        self.assertIsNone(pedida["sesion"])
        self.assertNotIn("--settings", orden)
        self.assertEqual(self.lanzamientos, [])
        ajustes = json.loads(orden[1].split("=", 1)[1])
        avisos = Path(orden[2].split("=", 1)[1])
        self.assertEqual(ajustes["plugin"], [GANCHO.as_uri()])
        self.assertTrue(avisos.is_file())
        self.assertEqual(len(self.panel.vigia._seguidas), 1)

    def test_continuar_dentro_abre_la_ultima_por_su_id_y_vuelve_a_ella(self):
        _, datos = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "herramienta": "opencode", "continuar": True})
        (pedida,) = self.abiertas.pedidas
        self.assertEqual((pedida["orden"][-2:], pedida["sesion"], pedida["titulo"]), (["-s", SES], SES, "Con OpenCode"))
        self.assertNotIn("--continue", pedida["orden"])
        _, otra_vez = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "reanudar": SES})
        self.assertEqual(otra_vez["terminal"]["id"], datos["terminal"]["id"])
        self.assertEqual(len(self.abiertas.pedidas), 1)

    def test_continuar_dentro_sin_nada_que_listar_usa_continue(self):
        def continuar():
            estado, _ = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "herramienta": "opencode", "continuar": True})
            self.assertEqual(estado, 200)
            self.assertEqual(self.abiertas.pedidas[-1]["orden"][-1], "--continue")

        (self.datos_opencode / "opencode.db").unlink()
        continuar()  # sin base
        crear_base(self.datos_opencode, esquema="CREATE TABLE session (id text);")
        continuar()  # con la base ilegible

    def test_continuar_y_abrir_fuera(self):
        estado, _ = self.pedir(
            "POST", "/api/sesion", {"proyecto": "Demo", "herramienta": "opencode", "continuar": True, "fuera": True}
        )
        self.assertEqual(estado, 200)
        ((directorio, orden),) = self.lanzamientos
        self.assertEqual((directorio, orden[-1]), (self.repo, "--continue"))
        self.assertEqual(self.abiertas.pedidas, [])

    def test_lo_que_apunta_el_plugin_llega_por_el_flujo_con_el_contexto(self):
        _, datos = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "herramienta": "opencode"})
        terminal = datos["terminal"]
        self.assertEqual(terminal["herramienta"], "opencode")  # la franja de cuota la sigue
        avisos = Path(self.abiertas.pedidas[-1]["orden"][2].split("=", 1)[1])
        respuesta = self.flujo()
        ahora = time.time()
        lineas = [
            {"s": "peticion", "t": ahora},
            {"s": "antes", "t": ahora, "h": "Read", "id": "c1", "ruta": str(self.repo / "LEEME.md")},
            {"s": "despues", "t": ahora, "h": "Read", "id": "c1", "ruta": str(self.repo / "LEEME.md")},
            {"s": "antes", "t": ahora, "h": "Write", "id": "c2", "ruta": str(self.repo / "nuevo.txt"), "nuevo": True},
            {"s": "despues", "t": ahora, "h": "Write", "id": "c2", "ruta": str(self.repo / "nuevo.txt")},
            {"s": "uso", "t": ahora, "contexto": 8298, "modelo": "deepseek-v4.1-flash-free"},
        ]
        with open(avisos, "a", encoding="utf-8") as fichero:
            fichero.write("".join(json.dumps(linea) + "\n" for linea in lineas))
        self.panel.vigia.paso()
        sucesos = self.hasta(respuesta, lambda s: s["t"] == "vivo" and s["id"] == terminal["id"] and s["vivo"]["contexto"])
        vivo = sucesos[-1]["vivo"]
        self.assertEqual((vivo["contexto"], vivo["modelo"], vivo["trabajando"]), (8298, "deepseek-v4.1-flash-free", True))
        self.assertEqual(vivo["archivos"]["leidos"], 1)
        self.assertEqual(vivo["archivos"]["editados"], 1)
        self.assertEqual({a["ruta"]: a["estado"] for a in vivo["archivos"]["lista"]}, {"LEEME.md": "leido", "nuevo.txt": "creado"})

    def test_la_sesion_nueva_toma_su_identificador_y_reanudarla_vuelve_a_su_terminal(self):
        _, datos = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "herramienta": "opencode"})
        avisos = Path(self.abiertas.pedidas[-1]["orden"][2].split("=", 1)[1])
        with open(avisos, "a", encoding="utf-8") as fichero:
            fichero.write(json.dumps({"s": "inicio", "origen": "startup", "sesion": SES, "t": time.time()}) + "\n")
        self.panel.vigia.paso()
        _, otra_vez = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "reanudar": SES})
        self.assertEqual(otra_vez["terminal"]["id"], datos["terminal"]["id"])
        self.assertEqual(len(self.abiertas.pedidas), 1)

    def precalentando(self):
        lenta = Lenta()
        self.addCleanup(lenta.soltar.set)
        self.panel.precalentar(ejecutar=lenta)
        return lenta

    def test_mientras_se_precalienta_el_plugin_no_se_abre_y_dice_cuanto_lleva(self):
        lenta = self.precalentando()
        estado, datos = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "herramienta": "opencode"})
        self.assertEqual(estado, 200)
        self.assertEqual(datos["cargando"]["herramienta"], "opencode")
        self.assertIsInstance(datos["cargando"]["segundos"], int)
        self.assertEqual(self.abiertas.pedidas, [])
        ((orden, _),) = lenta.ordenes
        self.assertEqual(orden, self.panel.otras["opencode"].orden_de_precalentar())
        lenta.soltar.set()
        self.assertTrue(self.panel.precalentados["opencode"].esperar(5))
        estado, datos = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "herramienta": "opencode"})
        self.assertIn("terminal", datos)
        self.assertEqual(len(self.abiertas.pedidas), 1)

    def test_reanudar_y_continuar_tambien_esperan(self):
        self.precalentando()
        for cuerpo in ({"reanudar": SES}, {"herramienta": "opencode", "continuar": True}):
            _, datos = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", **cuerpo})
            self.assertEqual(datos["cargando"]["herramienta"], "opencode")
        self.assertEqual(self.abiertas.pedidas, [])

    def test_en_konsole_y_con_claude_code_no_se_espera(self):
        self.precalentando()
        self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "herramienta": "opencode", "fuera": True})
        self.assertEqual(len(self.lanzamientos), 1)
        _, datos = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "herramienta": "claude-code"})
        self.assertIn("terminal", datos)

    def test_en_konsole_no_hay_plugin_ni_avisos(self):
        self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "herramienta": "opencode", "fuera": True})
        orden = self.lanzamientos[0][1]
        self.assertNotIn("plugin", json.loads(orden[1].split("=", 1)[1]))
        self.assertFalse(any(parte.startswith("MANAGENTS_AVISOS") for parte in orden))

    def test_sin_herramienta_se_usa_la_del_proyecto(self):
        self.configuracion.herramienta = "opencode"
        self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "fuera": True})
        self.assertIn("opencode", self.lanzamientos[0][1])

    def test_lo_que_opencode_no_hace_se_rechaza_con_su_motivo(self):
        for cuerpo, estado_esperado, motivo in (
            ({"herramienta": "codex"}, 404, "codex"),
            ({"herramienta": "opencode", "reanudar": ID}, 409, "Esa sesión es de claude-code"),
            ({"reanudar": "ses_deotracarpeta0000"}, 404, "no es de este proyecto"),
            ({"herramienta": "claude-code", "continuar": True}, 409, "no sabe continuar"),
        ):
            with self.subTest(cuerpo=cuerpo):
                estado, datos = self.pedir("POST", "/api/sesion", {"proyecto": "Demo", "fuera": True, **cuerpo})
                self.assertEqual(estado, estado_esperado)
                self.assertIn(motivo, str(datos))
        self.assertEqual(self.lanzamientos, [])

    def test_sin_ficha_no_se_abre(self):
        estado, _ = self.pedir("POST", "/api/sesion", {"proyecto": "SinFicha", "herramienta": "opencode"})
        self.assertEqual(estado, 409)


AHORA = 1_800_000_000.0


def ms(segundos):
    return int(segundos * 1000)


class ElUsoDeCincoHoras(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.datos = Path(tmp.name) / "opencode"

    def uso(self):
        return OpenCode(MODELO, datos=self.datos).uso_5h(AHORA)

    def test_reparte_los_tokens_en_tramos_de_media_hora_y_suma_el_coste(self):
        crear_base(
            self.datos,
            [{"id": "ses_aqui00000000", "directory": "/p/uno"}, {"id": "ses_alli00000000", "directory": "/p/dos"}],
            [("ses_aqui00000000", respuesta(100, coste=0.5), ms(AHORA - 5 * 3600)),  # el borde: primer tramo
             ("ses_aqui00000000", respuesta(40, coste=0.25), ms(AHORA - 3600)),  # hace 1 h: el noveno
             ("ses_alli00000000", respuesta(2, coste=0.25), ms(AHORA - 60)),  # de otra carpeta: el último
             ("ses_alli00000000", respuesta(3), ms(AHORA + 30)),  # un reloj adelantado: también el último
             ("ses_aqui00000000", respuesta(9000, coste=9.0), ms(AHORA - 5 * 3600 - 1))],  # fuera
        )
        self.assertEqual(self.uso(), {
            "desde": AHORA - 5 * 3600, "tramo": 1800,
            "tramos": [100, 0, 0, 0, 0, 0, 0, 0, 40, 5], "tokens": 145, "coste": 1.0,
        })

    def test_no_cuenta_lo_que_no_es_del_asistente_ni_valores_raros(self):
        crear_base(
            self.datos,
            [{"id": "ses_aqui00000000", "directory": "/p/uno"}],
            [("ses_aqui00000000", {"role": "user", "cost": 3.0, "tokens": {"total": 50}}, ms(AHORA)),
             ("ses_aqui00000000", {**respuesta(True), "cost": True}, ms(AHORA)),
             ("ses_aqui00000000", {**respuesta("4"), "cost": "4"}, ms(AHORA)),
             ("ses_aqui00000000", "no es json", ms(AHORA)),
             ("ses_aqui00000000", respuesta(7, coste=0.5), "ayer")],  # una fecha que no es un número
        )
        uso = self.uso()
        self.assertEqual((uso["tramos"], uso["tokens"], uso["coste"]), ([0] * 10, 0, 0.0))

    def test_sin_base_es_none(self):
        self.assertIsNone(self.uso())

    def test_base_ilegible_es_none(self):
        crear_base(self.datos, esquema="CREATE TABLE message (id text);")
        self.assertIsNone(self.uso())


if __name__ == "__main__":
    unittest.main()
