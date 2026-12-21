"""Agente autónomo: una sesión de Claude Code en segundo plano que toma una tarea `#auto`.

Trabaja en su propio worktree (`claude --bg -w`), con las reglas del agente añadidas al resumen
de arranque y un tope de tiempo que vigila systemd aunque se cierre el panel. El panel lanza,
lista, para, enseña lo que hizo (el registro y el informe de `gestor/informe.py`, para el que el
agente deja sus afirmaciones con su prueba) y borra (`claude rm`, sin perder commits que no estén ya
en otra rama): revisar y mezclar la rama queda a mano.
"""

import json
import os
import re
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from gestor import boveda, informe, servicios, sesiones
from gestor.herramientas.base import FalloDeHerramienta

LARGO_DEL_TITULO = 60
ESPERA_DE_LANZAMIENTO = 30  # segundos; `claude --bg` vuelve en uno o dos
VENTANA_DE_REGISTRO = 8 * sesiones.VENTANA  # las transcripciones llevan líneas muy largas
# Lo que `claude agents` llama `state`. «stopped» es una sesión parada (a mano o por el tope); a
# veces también una que ya había acabado su turno: el servidor lo distingue con la transcripción
# (`Panel._agentes`, `informe.Transcripcion.turno_acabado`).
ESTADOS = {"working": "trabajando", "blocked": "esperando", "done": "terminado", "stopped": "parado"}
# Entre qué modelos se elige al lanzar: el nombre corto que entiende `claude --model` (siempre
# el último de cada familia), cómo se enseña y para qué sirve. Lista cerrada: del navegador
# solo llega una de estas claves.
MODELOS = {
    "fable": ("Fable", "El más capaz, y el que más gasta"),
    "opus": ("Opus", "Muy capaz, para tareas difíciles"),
    "sonnet": ("Sonnet", "Equilibrado: basta para la mayoría de las tareas"),
    "haiku": ("Haiku", "El más rápido y barato, para tareas sencillas"),
}

_ID = re.compile(r"[0-9a-f]{8}")
_DESCARTAR = re.compile(r"--discard-unpushed ([0-9a-f]{7,64}@[0-9A-Za-z_-]{1,128})")
_LANZADO = re.compile(r"^backgrounded · ([0-9a-f]{8})\b", re.MULTILINE)
_ETIQUETA = re.compile(r"(^|\s)#(auto|revisar)\b")
_CLAVES_DE_RESUMEN = ("command", "file_path", "path", "pattern", "url", "description", "prompt")

REGLAS = """## Agente autónomo

Esta sesión la ha lanzado el gestor, sin nadie delante, para una sola tarea de `{tareas}`.
Tienes {tope} minutos: pasado ese tiempo la sesión se para sola. Reglas:

1. Trabaja solo dentro de tu worktree, en la rama `{rama}`. No cambies de rama ni toques la
   copia principal del repo.
2. No hagas `git push`, ni merge, ni abras una PR.
3. No preguntes: nadie va a contestar. Si la tarea toca un área que el proyecto manda revisar
   a mano, o falta una decisión que no te corresponde, no sigas: deja la pregunta en la
   bitácora y termina.
4. Antes de escribir código, carga la skill `escribir-y-verificar-codigo` con la herramienta Skill,
   y vuelve a cargarla antes de hacer el commit: dice cómo probar y verificar lo que afirmes. Si la
   tarea toca una herramienta con su propia skill (`servidores-http`, `postgresql`…), cárgala también.
5. Al acabar, haz commit en tu rama. Después escribe en `{afirmaciones}` lo que has conseguido,
   en JSON: `{{"afirmaciones": [{{"afirmacion": "…", "orden": "…"}}, {{"afirmacion": "…", "commit": "…"}}],
   "pendiente": ["…"]}}`. Cada afirmación es un hecho que se puede comprobar y lleva su prueba: en
   `orden`, una orden que ejecutaste en esta sesión, copiada tal cual, cuya salida lo demuestra
   (cuenta la última vez que la ejecutaste), o en `commit`, el commit de tu rama que lo contiene.
   Una orden que vayas a dar como prueba ejecútala sola, en su propia llamada: si va junto a
   otras (con `;`, `&&` o en varias líneas), su resultado es el de todas y no le vale de prueba.
   El gestor busca cada prueba en tu sesión y en git y escribe con eso el informe: lo que no tenga
   prueba saldrá como «sin prueba». Lo que no hayas comprobado no lo afirmes: va en `pendiente`.
6. Después añade en `{bitacora}`, encima de la entrada más reciente, una entrada
   `## AAAA-MM-DD · Agente · <tarea>` de cuatro líneas como mucho: «Hecho» (una línea), «Pregunta»
   (si la hay), «Informe → `{informe}`» y «Rama y commit». Por último, en `{tareas}` cambia
   `#auto` por `#revisar` en la línea de la tarea, sin marcar su casilla.
7. No escribas en la bóveda secretos, credenciales ni datos personales.
"""


class Fallo(FalloDeHerramienta):
    """Algo que no ha salido, con el motivo en palabras para quien mira el panel."""


_CARPETA_SIN_CONFIANZA = re.compile(r"Added folder not trusted: (\S+?)\.? ")


def explicar(resultado):
    """El motivo de un lanzamiento fallido; los que tienen arreglo conocido, en español y con la indicación."""
    texto = " ".join(f"{resultado.error or ''} {resultado.salida or ''}".split())
    sin_confianza = _CARPETA_SIN_CONFIANZA.search(texto)
    if sin_confianza:
        carpeta = sin_confianza.group(1)
        return (
            f"Claude Code no se fía todavía de la carpeta {carpeta}, y el agente la necesita para escribir la "
            f"bitácora y las tareas. Ábrela una vez a mano y acepta el aviso de confianza: "
            f"`cd {carpeta} && claude`, acepta, sal con /exit y vuelve a lanzar el agente."
        )
    return servicios.motivo(resultado)


def titulo(texto):
    """La tarea sin etiquetas ni puntero al repo, recortada para nombrar la sesión."""
    limpio = " ".join(_ETIQUETA.sub("", texto.split(" → ")[0]).replace("`", "").split())
    if len(limpio) > LARGO_DEL_TITULO:
        limpio = limpio[: LARGO_DEL_TITULO - 1].rstrip() + "…"
    return limpio


def worktree(texto):
    """Nombre del worktree de una tarea. Sale del título, así que se deduce del nombre de la sesión."""
    llano = unicodedata.normalize("NFKD", titulo(texto)).encode("ascii", "ignore").decode()
    trozo = re.sub(r"[^a-z0-9]+", "-", llano.lower()).strip("-")[:40].strip("-")
    return f"auto-{trozo or 'tarea'}"


def _prefijo(proyecto):
    return f"auto · {proyecto} · "


def nombre_de_sesion(proyecto, texto):
    return _prefijo(proyecto) + titulo(texto)


def rama_de(nombre, proyecto):
    """Rama en la que trabaja una sesión lanzada por el gestor; None si la sesión no es suya."""
    if not nombre.startswith(_prefijo(proyecto)):
        return None
    return f"worktree-{worktree(nombre[len(_prefijo(proyecto)) :])}"


def instrucciones(proyecto, configuracion, tarea, rutas=None):
    """Lo que se añade a las instrucciones de la sesión: el resumen de arranque y las reglas.
    `rutas` son las de sus afirmaciones y su informe (`informe.rutas`); si no se dan, las de ahora."""
    afirmaciones, guardado = rutas or informe.rutas(
        proyecto.notas, configuracion.datos, proyecto.nombre, worktree(tarea.texto), datetime.now()
    )
    reglas = boveda.leer(configuracion.boveda / "Agente" / "Reglas.md")
    lecciones = boveda.lecciones_de(configuracion.boveda)
    resumen = boveda.construir_resumen(proyecto.nombre, proyecto.notas, reglas, configuracion.tope_resumen, lecciones)
    return (
        resumen.rstrip()
        + "\n\n"
        + REGLAS.format(
            tareas=proyecto.notas / "Tareas.md",
            bitacora=proyecto.notas / "Bitacora.md",
            rama=f"worktree-{worktree(tarea.texto)}",
            tope=configuracion.tope_agente,
            afirmaciones=afirmaciones,
            informe=guardado,
        )
    )


def opciones_de_modelo(configuracion):
    """Lo que el panel ofrece al lanzar; `id` None es «no decirle modelo a claude» o el de la configuración."""
    fijado = configuracion.modelo_agente
    opciones = [
        {"id": clave, "nombre": nombre, "nota": nota, "defecto": clave == fijado}
        for clave, (nombre, nota) in MODELOS.items()
    ]
    if fijado is None:
        nota = "El modelo que usa Claude Code cuando no se le dice otro"
        opciones.insert(0, {"id": None, "nombre": "El de siempre", "nota": nota, "defecto": True})
    elif fijado not in MODELOS:
        nota = "El que fija «modelo_agente» en la configuración"
        opciones.insert(0, {"id": None, "nombre": fijado, "nota": nota, "defecto": True})
    return opciones


def _modelo(configuracion, elegido):
    """El modelo que se le pasa a claude: el elegido al lanzar o, si no, el de la configuración."""
    if elegido is None:
        return configuracion.modelo_agente
    if not isinstance(elegido, str) or elegido not in MODELOS:
        raise Fallo("Ese modelo no está entre los que puede usar el agente.")
    return elegido


def orden_de_lanzamiento(proyecto, configuracion, tarea, fichero, claude="claude", modelo=None):
    orden = [
        claude,
        "--bg",
        "-w",
        worktree(tarea.texto),
        "-n",
        nombre_de_sesion(proyecto.nombre, tarea.texto),
        "--permission-mode",
        "auto",
        "--add-dir",
        str(configuracion.boveda),
        "--append-system-prompt-file",
        str(fichero),
    ]
    modelo = _modelo(configuracion, modelo)
    if modelo:
        orden += ["--model", modelo]
    return [*orden, encargo(proyecto, tarea)]


def encargo(proyecto, tarea):
    """El mensaje con el que empieza la sesión del agente, sea de la herramienta que sea."""
    return (
        f"Tarea de {proyecto.notas / 'Tareas.md'}: «{tarea.texto}». "
        "Hazla siguiendo las reglas del agente autónomo de tus instrucciones."
    )


def id_lanzado(salida):
    """Identificador corto de la sesión, de la línea «backgrounded · <id> · <nombre>»."""
    hallado = _LANZADO.search(salida)
    return hallado.group(1) if hallado else None


def _exigir_id(identificador):
    if not (isinstance(identificador, str) and _ID.fullmatch(identificador)):
        raise Fallo("Eso no es el identificador de una sesión en segundo plano.")


def es_del_proyecto(carpeta, ruta):
    """Si una sesión en segundo plano es del proyecto: abierta en su carpeta o en uno de los worktrees
    de sus agentes (`<repo>/.claude/worktrees/…`)."""
    if not isinstance(carpeta, str) or not carpeta:
        return False
    carpeta, ruta = os.path.realpath(carpeta), os.path.realpath(ruta)
    worktrees = os.path.join(ruta, ".claude", "worktrees")
    return carpeta == ruta or os.path.commonpath([carpeta, worktrees]) == worktrees


def unidad_de_tope(identificador):
    return f"gestor-tope-{identificador}"


def orden_de_tope(identificador, minutos, claude, camino):
    """Temporizador de systemd de usuario que para la sesión cuando se le acaba el tiempo."""
    return [
        "systemd-run",
        "--user",
        "--quiet",
        "--collect",
        f"--unit={unidad_de_tope(identificador)}",
        f"--description=Gestor · tope de tiempo del agente {identificador}",
        f"--on-active={minutos * 60}",
        "--timer-property=AccuracySec=1s",
        *([f"--setenv=PATH={camino}"] if camino else []),
        "--",
        claude,
        "stop",
        identificador,
    ]


# Claude Code (2.1.353) no arranca su servicio de fondo para `stop` ni `rm`, y sin él no para ni quita
# una sesión que se pasó a segundo plano desde una conversación interactiva y se quedó esperando sin
# proceso (una de 2.1.304, el 2026-12-21): contesta esto. Con el servicio en marcha, `stop` sí la para.
_SIN_SERVICIO = re.compile(r"background service may be restarting")
UNIDAD_DEL_SERVICIO = "gestor-servicio-de-claude"
ESPERA_DEL_SERVICIO = 10  # segundos que se le dan para arrancar
_PAUSA_DEL_SERVICIO = 0.25


def orden_del_servicio(claude, camino):
    """El servicio de fondo de Claude Code, arrancado como lo arranca `claude --bg` (`--origin transient`:
    se va solo cuando no le quedan sesiones ni clientes; visto a los 50 s), en su propia unidad de systemd
    para que no dependa del gestor ni de quien lo reinicie."""
    return [
        "systemd-run",
        "--user",
        "--quiet",
        "--collect",
        f"--unit={UNIDAD_DEL_SERVICIO}",
        "--description=Gestor · servicio de fondo de Claude Code",
        *([f"--setenv=PATH={camino}"] if camino else []),
        "--",
        claude,
        "daemon",
        "run",
        "--origin",
        "transient",
    ]


def orden_de_adjuntar(identificador, claude="claude"):
    _exigir_id(identificador)
    return [claude, "attach", identificador]


def _fecha(milisegundos):
    if not isinstance(milisegundos, (int, float)) or isinstance(milisegundos, bool):
        return ""
    momento = datetime.fromtimestamp(milisegundos / 1000, timezone.utc)
    return momento.strftime("%Y-%m-%dT%H:%M:%S.") + f"{int(milisegundos) % 1000:03d}Z"


def _agente(dato, proyecto):
    nombre = str(dato.get("name") or "")
    auto = nombre.startswith(_prefijo(proyecto))
    return {
        "id": dato["id"],
        "nombre": nombre,
        "tarea": nombre[len(_prefijo(proyecto)) :] if auto else nombre,
        "auto": auto,
        "estado": ESTADOS.get(dato.get("state"), "desconocido"),
        # Sin proceso, la sesión está parada: `claude attach` la despierta. La recién lanzada
        # trabaja ya, aunque claude tarde un segundo en apuntar su proceso.
        "vivo": "pid" in dato or dato.get("state") == "working",
        "desde": _fecha(dato.get("startedAt")),
        "rama": rama_de(nombre, proyecto),
        "sesion": dato.get("sessionId") if sesiones.es_id(dato.get("sessionId")) else None,
    }


def _una_linea(texto, largo=300):
    return " ".join(str(texto).split())[:largo]


def _texto_de(contenido):
    if isinstance(contenido, list):
        return " ".join(str(bloque.get("text", "")) for bloque in contenido if isinstance(bloque, dict))
    return "" if contenido is None else str(contenido)


def _resumen(entrada):
    """De la llamada a una herramienta, lo que dice qué hizo: la orden, el fichero…"""
    if isinstance(entrada, dict):
        for clave in _CLAVES_DE_RESUMEN:
            if isinstance(entrada.get(clave), str):
                return _una_linea(entrada[clave], 200)
    return _una_linea(json.dumps(entrada, ensure_ascii=False), 200)


def _hora(marca):
    try:
        return datetime.fromisoformat(marca.replace("Z", "+00:00")).astimezone().strftime("[%H:%M:%S] ")
    except (AttributeError, ValueError):
        return ""


def _lineas(entrada):
    """Lo que una entrada de la transcripción aporta al registro: encargos, texto y herramientas."""
    tipo = entrada.get("type")
    if tipo not in ("user", "assistant") or entrada.get("isSidechain"):
        return
    mensaje = entrada.get("message")
    contenido = mensaje.get("content") if isinstance(mensaje, dict) else None
    hora = _hora(entrada.get("timestamp"))
    if isinstance(contenido, str):
        contenido = [{"type": "text", "text": contenido}]
    for bloque in contenido if isinstance(contenido, list) else []:
        if not isinstance(bloque, dict):
            continue
        clase = bloque.get("type")
        if clase == "text" and str(bloque.get("text", "")).strip():
            if tipo == "user":
                yield f"{hora}Encargo: {_una_linea(bloque['text'], 600)}"
            else:
                yield f"{hora}{str(bloque['text']).strip()}"
        elif clase == "tool_use":
            yield f"{hora}▸ {bloque.get('name')}: {_resumen(bloque.get('input'))}"
        elif clase == "tool_result" and bloque.get("is_error"):
            yield f"{hora}✗ {_una_linea(_texto_de(bloque.get('content')))}"


class Agentes:
    """Lanza, lista y para las sesiones en segundo plano de un proyecto, y lee lo que hicieron."""

    def __init__(self, ejecutar=servicios.ejecutar, claude="claude", camino=None, ahora=datetime.now, dormir=time.sleep):
        self.ejecutar = ejecutar
        self.dormir = dormir
        self.claude = claude
        self.camino = servicios.camino_heredado() if camino is None else camino
        self.ahora = ahora  # hora local, para nombrar las afirmaciones y el informe de cada lanzamiento
        self._transcripciones = {}  # ruta → ((tamaño, modificada), informe.Transcripcion)

    def _correr(self, orden, directorio=None, espera=servicios.ESPERA_DE_CONSULTA):
        try:
            resultado = self.ejecutar(orden, directorio=directorio, espera=espera)
        except OSError as error:
            raise Fallo(f"No se pudo ejecutar «{orden[0]}»: {error.strerror or error}.") from error
        if resultado.codigo is None:
            raise Fallo(f"«{Path(orden[0]).name} {orden[1]}» no ha contestado a tiempo.")
        return resultado

    def listar(self, proyecto):
        """Sesiones en segundo plano del proyecto, también las terminadas; la más reciente, primero.

        Se piden todas y se filtran aquí: desde Claude Code 2.1.353 la sesión de un agente lanzado con
        `-w` tiene por carpeta su worktree, no la del repo, y `--cwd <repo>` ya no la devuelve."""
        resultado = self._correr([self.claude, "agents", "--json", "--all"])
        if resultado.codigo != 0:
            raise Fallo(servicios.motivo(resultado))
        try:
            datos = json.loads(resultado.salida)
        except ValueError:
            datos = None
        if not isinstance(datos, list):
            raise Fallo("claude no ha devuelto la lista de sesiones en segundo plano.")
        agentes = [
            _agente(dato, proyecto.nombre)
            for dato in datos
            if isinstance(dato, dict)
            and dato.get("kind") == "background"
            and _ID.fullmatch(str(dato.get("id")))
            and es_del_proyecto(dato.get("cwd"), proyecto.ruta)
        ]
        return sorted(agentes, key=lambda agente: agente["desde"], reverse=True)

    def lanzar(self, proyecto, configuracion, tarea, modelo=None):
        if tarea.hecha or not tarea.auto:
            raise Fallo("El agente solo toma tareas abiertas marcadas con #auto.")
        modelo = _modelo(configuracion, modelo)
        nombre = worktree(tarea.texto)
        carpeta = Path(proyecto.ruta) / ".claude" / "worktrees" / nombre
        if carpeta.exists():
            raise Fallo(
                f"Esa tarea ya tiene el worktree de un agente anterior ({carpeta}). "
                "Revisa su rama y bórralo con `claude rm` antes de lanzar otro."
            )
        afirmaciones, guardado = informe.rutas(proyecto.notas, configuracion.datos, proyecto.nombre, nombre, self.ahora())
        afirmaciones.parent.mkdir(parents=True, exist_ok=True)
        fichero = Path(configuracion.cache) / "agente" / f"{proyecto.nombre}-{nombre}.md"
        fichero.parent.mkdir(parents=True, exist_ok=True)
        texto = instrucciones(proyecto, configuracion, tarea, rutas=(afirmaciones, guardado))
        fichero.write_text(texto, encoding="utf-8")

        orden = orden_de_lanzamiento(proyecto, configuracion, tarea, fichero, claude=self.claude, modelo=modelo)
        resultado = self._correr(orden, directorio=proyecto.ruta, espera=ESPERA_DE_LANZAMIENTO)
        if resultado.codigo != 0:
            raise Fallo(explicar(resultado))
        identificador = id_lanzado(resultado.salida)
        if not identificador:
            motivo = explicar(resultado)
            # Claude puede negarse sin fallar (código 0): entonces el motivo ya es la explicación.
            raise Fallo(motivo if motivo != servicios.motivo(resultado) else f"claude no ha dicho qué sesión ha abierto: {motivo}")

        minutos = configuracion.tope_agente
        tope = self._correr(orden_de_tope(identificador, minutos, self.claude, self.camino))
        if tope.codigo != 0:
            # Sin tope no hay agente: nada lo pararía si se queda dando vueltas.
            self._correr([self.claude, "stop", identificador], directorio=proyecto.ruta)
            raise Fallo(f"No se pudo poner el tope de tiempo ({servicios.motivo(tope)}), así que el agente se ha parado.")
        return {
            "id": identificador,
            "tope": minutos,
            "modelo": modelo,
            "afirmaciones": str(afirmaciones),
            "informe": str(guardado),
        }

    def parar(self, proyecto, identificador):
        _exigir_id(identificador)
        resultado = self._correr([self.claude, "stop", identificador], directorio=proyecto.ruta)
        if resultado.codigo != 0:
            raise Fallo(servicios.motivo(resultado))
        try:
            # El tope ya no hace falta; que no exista (saltó o nunca lo hubo) no es un error.
            self._correr(["systemctl", "--user", "stop", f"{unidad_de_tope(identificador)}.timer"])
        except Fallo:
            pass

    def borrar(self, proyecto, identificador, rama):
        """Quita la sesión en segundo plano y su worktree con `claude rm`. Sin remoto, claude se niega
        siempre que la rama tenga commits (aunque ya estén mezclados) y dice con qué valor descartarlos;
        solo se descartan si están todos en otra rama y el worktree no tiene cambios sin commit, porque
        con ese valor claude borra el worktree y la rama. Lo que git no sigue del worktree se pierde."""
        _exigir_id(identificador)
        resultado = self._correr([self.claude, "rm", identificador], directorio=proyecto.ruta)
        if resultado.codigo != 0 and _SIN_SERVICIO.search(f"{resultado.salida or ''}\n{resultado.error or ''}"):
            self._arrancar_servicio()
            parada = self._correr([self.claude, "stop", identificador], directorio=proyecto.ruta)
            if parada.codigo != 0:
                raise Fallo(servicios.motivo(parada))
            resultado = self._correr([self.claude, "rm", identificador], directorio=proyecto.ruta)
        if resultado.codigo == 0:
            return
        descartar = _DESCARTAR.search(f"{resultado.salida or ''}\n{resultado.error or ''}")
        if not (descartar and rama):
            raise Fallo(servicios.motivo(resultado))
        otras = self._correr(
            ["git", "-C", str(proyecto.ruta), "for-each-ref", "--contains", rama, "--format=%(refname)", "refs/heads", "refs/remotes"]
        )
        if otras.codigo != 0 or not [ref for ref in otras.salida.split() if ref != f"refs/heads/{rama}"]:
            raise Fallo(
                f"Su rama `{rama}` tiene commits que no están en ninguna otra rama: mézclala (o bórrala a mano) "
                "antes de borrar el agente, o se perderían."
            )
        carpeta = Path(proyecto.ruta) / ".claude" / "worktrees" / rama.removeprefix("worktree-")
        # Si su worktree ya no está, no queda nada sin commit que perder.
        cambios = self._correr(["git", "-C", str(carpeta), "status", "--porcelain", "--untracked-files=all"]) if carpeta.is_dir() else None
        if cambios and (cambios.codigo != 0 or cambios.salida.strip()):
            raise Fallo(f"Su worktree ({carpeta}) tiene cambios sin commit: haz commit o descártalos a mano antes de borrarlo.")
        resultado = self._correr([self.claude, "rm", identificador, "--discard-unpushed", descartar.group(1)], directorio=proyecto.ruta)
        if resultado.codigo != 0:
            raise Fallo(servicios.motivo(resultado))

    def _servicio_en_marcha(self):
        return self._correr([self.claude, "daemon", "status"]).salida.startswith("pid:")

    def _arrancar_servicio(self):
        if self._servicio_en_marcha():
            return
        # Si la unidad ya existe (otro borrado la acaba de lanzar), systemd-run falla: basta con esperar.
        self._correr(orden_del_servicio(self.claude, self.camino))
        for _ in range(int(ESPERA_DEL_SERVICIO / _PAUSA_DEL_SERVICIO)):
            self.dormir(_PAUSA_DEL_SERVICIO)
            if self._servicio_en_marcha():
                return
        raise Fallo(
            "Claude Code no la quita sin su servicio de fondo, y su servicio de fondo no arrancó a tiempo. "
            "Vuelve a intentarlo en un momento."
        )

    def _transcripcion_de(self, configuracion, sesion):
        if not sesiones.es_id(sesion):
            raise Fallo("Eso no es el identificador de una sesión.")
        rutas = sorted(Path(configuracion.sesiones).glob(f"*/{sesion}.jsonl"))
        return rutas[0] if rutas else None

    def registro(self, configuracion, sesion):
        """Lo que se le encargó a la sesión, lo que fue diciendo y las herramientas que usó."""
        ruta = self._transcripcion_de(configuracion, sesion)
        if ruta is None:
            return ""
        entradas = sesiones.ultimas_entradas(ruta, VENTANA_DE_REGISTRO)
        texto = "".join(linea + "\n" for entrada in entradas for linea in _lineas(entrada))
        return servicios.recortar(texto)

    def transcripcion(self, configuracion, sesion):
        """Lo que dejó apuntado la sesión para su informe (`informe.Transcripcion`), o None si ya no
        está. Se vuelve a leer solo si el fichero ha cambiado."""
        ruta = self._transcripcion_de(configuracion, sesion)
        if ruta is None:
            return None
        estado = ruta.stat()
        clave = (estado.st_size, estado.st_mtime_ns)
        guardada = self._transcripciones.get(ruta)
        if not guardada or guardada[0] != clave:
            entradas = sesiones.ultimas_entradas(ruta, informe.LECTURA_DE_TRANSCRIPCION)
            guardada = (clave, informe.de_claude_code(entradas))
            self._transcripciones[ruta] = guardada
        return guardada[1]
