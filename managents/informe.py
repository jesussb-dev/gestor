"""Informe de un agente autónomo: lo que mide ManAgents y lo que afirma el agente, cotejado.

El informe no lo escribe el agente sino ManAgents, con lo que dejan tres fuentes que el agente no
puede maquillar: la transcripción de su sesión (cada orden con su resultado, los ficheros que
escribió, las skills que cargó, si acabó su turno), git (los commits de su rama, lo que dejó sin
commit) y la bóveda (la bitácora, la tarea). Lo único que pone el agente, en un JSON, son lo que cuenta
para su entrada en la bitácora, que también escribe ManAgents (`entrada`), y sus afirmaciones, y cada una lleva su prueba: la orden exacta que la demuestra o el commit que la contiene.
ManAgents busca esa prueba y marca la afirmación con lo que encontró; si no hay prueba, lo dice.

La transcripción llega como `Transcripcion`, que no depende de la herramienta: la de Claude Code
sale de su `.jsonl` (`de_claude_code`); otra herramienta puede rellenarla desde lo suyo.
"""

import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from managents import boveda, guardian, servicios
from managents.idioma import IDIOMAS, actual, marca, t

CARPETA = "Informes"  # dentro de la carpeta del proyecto en la bóveda
LINEAS_DE_SALIDA = 15
LARGO_DE_SALIDA = 1500
MAS_AFIRMACIONES = 40
LARGO_DE_AFIRMACION = 600
LECTURA_DE_TRANSCRIPCION = 64 * 1024 * 1024  # bytes: de una transcripción mayor, solo el final
HOLGURA_DEL_TOPE = 90  # segundos: una sesión que duró el tope menos esto la paró el tope

BIEN, FALLO, ERROR, FONDO = "bien", "fallo", "error", "fondo"
EN_CURSO = "en curso"  # pedida y sin resultado: seguía ejecutándose cuando acabó la transcripción
COMPROBADA, FALLIDA, SIN_PRUEBA = "✓", "✗", "—"

_CODIGO = re.compile(r"^\s*(?:Error:\s*)?Exit code (\d+)\s*\n?")
_COMMIT = re.compile(r"[0-9a-f]{7,40}")
_RAMA = re.compile(r"[A-Za-z0-9._/-]{1,200}")
_FICHERO = re.compile(r"[\w.-]{1,200}\.md")
_EDITORES = ("Edit", "Write", "MultiEdit", "NotebookEdit")
# Subórdenes de git que las reglas no permiten: la primera palabra que no es una opción tras `git`.
_GIT = re.compile(r"\bgit((?:\s+-[Cc]\s+\S+|\s+--?[\w-]+(?:=\S+)?)*)\s+(push|merge|switch|checkout)(?![\w-])([^\n|;&]*)")
_GH = re.compile(r"\bgh\s+pr\s+(create|merge)\b")
# Una línea que firma por una herramienta: las reglas le piden no dejar ninguna. Nombrarla en una frase no es firmar.
_HERRAMIENTAS = r"\b(?:claude|anthropic|opencode|codex|openai)\b"
_FIRMA = re.compile(
    r"\s*co-authored-by\s*:"
    rf"|\s*[\w-]+-by\s*:.*{_HERRAMIENTAS}"
    r"|\s*(?:claude|opencode|codex)-[\w-]+\s*:"
    rf"|\W*(?:generated|generado)\s+(?:with|by|con|por)\b.*{_HERRAMIENTAS}",
    re.IGNORECASE,
)
_QUE_HACE = {"push": marca("subir la rama"), "merge": marca("mezclar"), "switch": marca("cambiar de rama"), "checkout": marca("cambiar de rama")}


@dataclass
class Ejecucion:
    """Una orden que ejecutó el agente, con lo que salió."""

    orden: str
    resultado: str  # BIEN, FALLO (con su código), ERROR (no llegó a terminar), FONDO (se lanzó y no se esperó) o EN_CURSO
    codigo: int | None
    salida: str  # el final, recortado
    hora: str | None
    motivo: str | None = None  # cómo explica la herramienta un código distinto de 0 que no da por error


@dataclass
class Transcripcion:
    """Lo que la herramienta dejó apuntado de la sesión del agente (solo el hilo principal)."""

    ordenes: list = field(default_factory=list)
    escritos: list = field(default_factory=list)  # rutas absolutas, sin repetir, en el orden en que se escribieron
    skills: list = field(default_factory=list)
    inicio: str | None = None
    fin: str | None = None
    fin_de_turno: str | None = None  # cuándo acabó su último turno, si lo último que hizo fue acabarlo
    duracion: float | None = None  # segundos que estuvo abierta la sesión, si la herramienta lo dice
    coste: float | None = None
    base: str | None = None  # commit del que salió su worktree
    rama: str | None = None
    worktree: str | None = None
    rama_original: str | None = None

    @property
    def turno_acabado(self):
        return self.fin_de_turno is not None


@dataclass
class Rama:
    """Lo que git sabe de la rama del agente."""

    nombre: str | None
    existe: bool = False
    commits: list = field(default_factory=list)  # (hash completo, asunto), del más reciente al más antiguo
    ficheros: list = field(default_factory=list)  # (añadidas, quitadas, ruta); «-» en los binarios
    sin_commit: list | None = None  # líneas de `git status --porcelain`; None si ya no está el worktree
    remotas: list = field(default_factory=list)
    posteriores: int = 0  # commits de la rama hechos después de su sesión: no son suyos y no se cuentan
    fallo: str | None = None
    firmas: list | None = None  # (hash completo, línea) de los commits que firmó; None si no se pudieron leer sus mensajes


@dataclass
class Afirmacion:
    texto: str
    orden: str | None = None
    commit: str | None = None


@dataclass
class Cotejo:
    afirmacion: Afirmacion
    marca: str  # COMPROBADA, FALLIDA o SIN_PRUEBA
    detalle: str
    ejecucion: Ejecucion | None = None


@dataclass
class Datos:
    """Todo lo que entra en un informe, ya medido."""

    agente: str
    proyecto: str
    tarea: str
    estado: str  # el del panel: trabajando, esperando, terminado, parado o desconocido
    tope: int
    transcripcion: Transcripcion | None
    rama: Rama
    afirmaciones: list
    pendientes: list
    problema: str | None  # por qué faltan o no se leen las afirmaciones
    worktree: str | None
    boveda: str
    bitacora: str
    tarea_ahora: object  # `boveda.Tarea` de Tareas.md, o None si ya no está
    a_mano: bool  # lo pararon desde el panel
    guardado: str | None = None  # nombre del fichero de este informe: la entrada de la bitácora lo nombra
    sesion: str | None = None
    generado: str = ""
    ruta_de_afirmaciones: str | None = None  # dónde se le pidió dejarlas: no cuenta como escrito fuera de sitio


# ---------- La transcripción de Claude Code ----------


def _texto_de(contenido):
    if isinstance(contenido, list):
        return "\n".join(str(bloque.get("text", "")) for bloque in contenido if isinstance(bloque, dict))
    return "" if contenido is None else str(contenido)


def _numero(valor):
    return isinstance(valor, (int, float)) and not isinstance(valor, bool)


def _cadena(valor):
    return valor if isinstance(valor, str) and valor else None


def _trozo(texto):
    """El final de una salida: las últimas líneas, sin colores ni caracteres de control."""
    lineas = servicios._limpiar(texto).rstrip().splitlines()
    corte = lineas[-LINEAS_DE_SALIDA:]
    trozo = "\n".join(corte)
    if len(trozo) > LARGO_DE_SALIDA:
        trozo = trozo[-LARGO_DE_SALIDA:]
        trozo = trozo[trozo.find("\n") + 1 :] if "\n" in trozo else trozo
    return ("…\n" if len(corte) < len(lineas) or len(trozo) < len("\n".join(corte)) else "") + trozo


def _salida_de(crudo, texto):
    if isinstance(crudo, dict) and (isinstance(crudo.get("stdout"), str) or isinstance(crudo.get("stderr"), str)):
        partes = [crudo.get("stdout") or "", crudo.get("stderr") or ""]
        return "\n".join(parte.rstrip("\n") for parte in partes if parte)
    return texto


def _escrito(transcripcion, ruta):
    if isinstance(ruta, str) and ruta:
        ruta = os.path.normpath(ruta)
        if ruta not in transcripcion.escritos:
            transcripcion.escritos.append(ruta)


def _resultado(transcripcion, llamada, bloque, crudo, hora):
    nombre, entrada = llamada
    entrada = entrada if isinstance(entrada, dict) else {}
    fallida = bool(bloque.get("is_error"))
    texto = _texto_de(bloque.get("content"))
    if nombre == "Bash":
        orden = entrada.get("command")
        if not isinstance(orden, str):
            return
        codigo = _CODIGO.match(texto)
        # Un `grep` sin coincidencias, un `diff` con diferencias, un `test` falso o un `find` sin permiso en
        # alguna carpeta acaban con código 1, y Claude Code no lo da por error: solo lo dice aquí (2.1.357).
        motivo = _cadena(crudo.get("returnCodeInterpretation")) if isinstance(crudo, dict) else None
        if fallida and codigo:
            resultado, numero, salida = FALLO, int(codigo.group(1)), texto[codigo.end() :]
        elif fallida or (isinstance(crudo, dict) and crudo.get("interrupted") is True):
            resultado, numero, salida = ERROR, None, texto
        elif entrada.get("run_in_background"):
            resultado, numero, salida = FONDO, None, texto
        elif motivo:
            resultado, numero, salida = FALLO, 1, _salida_de(crudo, texto)
        else:
            resultado, numero, salida = BIEN, 0, _salida_de(crudo, texto)
        transcripcion.ordenes.append(Ejecucion(orden, resultado, numero, _trozo(salida), hora, motivo))
        cambios = crudo.get("bashEditDiff") if isinstance(crudo, dict) else None
        for fichero in cambios.get("files", []) if isinstance(cambios, dict) else []:
            if isinstance(fichero, dict):
                _escrito(transcripcion, fichero.get("filePath"))
    elif nombre in _EDITORES and not fallida:
        _escrito(transcripcion, entrada.get("file_path") or entrada.get("notebook_path"))
    elif nombre == "Skill" and not fallida:
        skill = _cadena(entrada.get("skill"))
        if skill and skill not in transcripcion.skills:
            transcripcion.skills.append(skill)


def de_claude_code(entradas):
    """La transcripción de una sesión de Claude Code (las entradas de su `.jsonl`)."""
    transcripcion = Transcripcion()
    llamadas = {}
    for entrada in entradas:
        tipo = entrada.get("type")
        if tipo == "worktree-state":
            datos = entrada.get("worktreeSession")
            if isinstance(datos, dict):
                transcripcion.base = _cadena(datos.get("originalHeadCommit")) or transcripcion.base
                transcripcion.rama = _cadena(datos.get("worktreeBranch")) or transcripcion.rama
                transcripcion.worktree = _cadena(datos.get("worktreePath")) or transcripcion.worktree
                transcripcion.rama_original = _cadena(datos.get("originalBranch")) or transcripcion.rama_original
            continue
        if tipo == "cost-state":
            if _numero(entrada.get("totalCostUSD")):
                transcripcion.coste = float(entrada["totalCostUSD"])
            if _numero(entrada.get("totalDuration")):
                transcripcion.duracion = entrada["totalDuration"] / 1000
            continue
        if tipo not in ("user", "assistant", "system") or entrada.get("isSidechain"):
            continue
        hora = _cadena(entrada.get("timestamp"))
        if hora:
            transcripcion.inicio = transcripcion.inicio or hora
            transcripcion.fin = hora
        if tipo == "system":
            if entrada.get("subtype") == "turn_duration":
                transcripcion.fin_de_turno = hora or transcripcion.fin or ""
            continue
        transcripcion.fin_de_turno = None
        mensaje = entrada.get("message")
        contenido = mensaje.get("content") if isinstance(mensaje, dict) else None
        for bloque in contenido if isinstance(contenido, list) else []:
            if not isinstance(bloque, dict):
                continue
            if tipo == "assistant" and bloque.get("type") == "tool_use":
                llamadas[bloque.get("id")] = (bloque.get("name"), bloque.get("input"))
            elif tipo == "user" and bloque.get("type") == "tool_result":
                llamada = llamadas.pop(bloque.get("tool_use_id"), None)
                if llamada:
                    _resultado(transcripcion, llamada, bloque, entrada.get("toolUseResult"), hora)
    # Lo que se pidió y no tiene resultado: estaba en marcha al leerla, o la sesión se paró mientras tanto.
    for nombre, entrada in llamadas.values():
        orden = entrada.get("command") if nombre == "Bash" and isinstance(entrada, dict) else None
        if isinstance(orden, str):
            transcripcion.ordenes.append(Ejecucion(orden, EN_CURSO, None, "", transcripcion.fin))
    return transcripcion


# ---------- La transcripción de OpenCode ----------

_ESCRITORES_DE_OPENCODE = ("write", "edit", "multiedit")


def _hora_de_ms(milisegundos):
    """En el formato de las horas de Claude Code, para que el resto del informe las trate igual."""
    if not _numero(milisegundos):
        return None
    try:
        momento = datetime.fromtimestamp(milisegundos / 1000, timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None
    return momento.strftime("%Y-%m-%dT%H:%M:%S.") + f"{int(milisegundos) % 1000:03d}Z"


def _parte_de_opencode(transcripcion, datos, hora):
    estado = datos.get("state")
    if datos.get("type") != "tool" or not isinstance(estado, dict):
        return
    nombre, situacion = datos.get("tool"), estado.get("status")
    entrada = estado.get("input") if isinstance(estado.get("input"), dict) else {}
    if nombre == "bash":
        orden = entrada.get("command")
        if not isinstance(orden, str):
            return
        metadatos = estado.get("metadata") if isinstance(estado.get("metadata"), dict) else {}
        codigo = metadatos.get("exit")
        if situacion == "completed" and _numero(codigo):
            resultado, numero, salida = (BIEN, 0, metadatos.get("output")) if codigo == 0 else (FALLO, int(codigo), metadatos.get("output"))
        elif situacion in ("pending", "running"):
            resultado, numero, salida = EN_CURSO, None, ""
        else:  # negada, con error, o acabada sin que conste su código
            resultado, numero, salida = ERROR, None, estado.get("error") or metadatos.get("output")
        salida = salida if isinstance(salida, str) else ""
        transcripcion.ordenes.append(Ejecucion(orden, resultado, numero, _trozo(salida), hora))
    elif situacion != "completed":
        return
    elif nombre in _ESCRITORES_DE_OPENCODE:
        _escrito(transcripcion, entrada.get("filePath"))
    elif nombre == "skill":
        skill = _cadena(entrada.get("name"))
        if skill and skill not in transcripcion.skills:
            transcripcion.skills.append(skill)


def de_opencode(partes):
    """La transcripción de una sesión de OpenCode: las partes de su base (`(creada, actualizada, data, …)`,
    con las horas en milisegundos; `opencode_base.partes_de`), solo las de la sesión principal. La duración, el worktree y su
    rama no están en ellas: los pone quien lanzó al agente."""
    transcripcion = Transcripcion()
    coste = None
    ultima = None
    for creada, actualizada, datos, *_ in sorted(partes, key=lambda p: p[0] if _numero(p[0]) else 0):
        hora = _hora_de_ms(actualizada) or _hora_de_ms(creada)
        if hora:
            transcripcion.inicio = transcripcion.inicio or _hora_de_ms(creada) or hora
            ultima = max(ultima or hora, hora)
        if not isinstance(datos, dict):
            continue
        if datos.get("type") == "step-finish":
            if _numero(datos.get("cost")):
                coste = (coste or 0.0) + datos["cost"]
            if datos.get("reason") == "stop":
                transcripcion.fin_de_turno = hora or ""
            continue
        transcripcion.fin_de_turno = None
        _parte_de_opencode(transcripcion, datos, hora)
    transcripcion.fin = ultima
    transcripcion.coste = coste
    return transcripcion


# ---------- Git ----------


def de_git(repo, base, rama, worktree=None, hasta=None, ejecutar=servicios.ejecutar):
    """Commits y ficheros de la rama desde `base`, lo que quedó sin commit y si está en un remoto.

    Con `hasta` (segundos desde 1970), solo cuentan los commits hechos hasta entonces, y los ficheros
    son los de esos commits: lo que alguien añada después a la rama no se atribuye al agente."""
    hechos = Rama(rama)
    if not (isinstance(rama, str) and _RAMA.fullmatch(rama) and not rama.startswith("-")):
        hechos.nombre = None
        hechos.fallo = t("No se sabe en qué rama trabajó.")
        return hechos

    def git(*argumentos, donde=repo):
        try:
            resultado = ejecutar(["git", "-C", str(donde), *argumentos])
        except OSError as error:
            raise servicios.Fallo(t("no se pudo ejecutar git: {error}", error=error.strerror or error)) from error
        if resultado.codigo is None:
            raise servicios.Fallo(t("git no ha contestado a tiempo"))
        return resultado

    referencia = f"refs/heads/{rama}"
    try:
        if git("rev-parse", "--verify", "--quiet", f"{referencia}^{{commit}}").codigo != 0:
            hechos.fallo = t("La rama {rama} ya no está en el repo: se borró o se le cambió el nombre.", rama=rama)
        else:
            hechos.existe = True
            if isinstance(base, str) and _COMMIT.fullmatch(base):
                registro = git("log", "--format=%H%x09%ct%x09%s", f"{base}..{referencia}")
                for linea in registro.salida.splitlines() if registro.codigo == 0 else []:
                    hash_, _, resto = linea.partition("\t")
                    momento, _, asunto = resto.partition("\t")
                    if hasta is not None and momento.isdigit() and int(momento) > hasta:
                        hechos.posteriores += 1
                    else:
                        hechos.commits.append((hash_, asunto))
                punta = hechos.commits[0][0] if hechos.commits else base
                if registro.codigo == 0:
                    # Aparte del registro: si los mensajes no caben en lo que se lee, la lista de commits sigue entera.
                    mensajes = git("log", "-z", "--format=%H%n%B", f"{base}..{punta}")
                    hechos.firmas = _firmas(mensajes.salida, hechos.commits) if mensajes.codigo == 0 else None
                cambios = git("diff", "--numstat", base, punta)
                for linea in cambios.salida.splitlines() if cambios.codigo == 0 else []:
                    partes = linea.split("\t", 2)
                    if len(partes) == 3:
                        hechos.ficheros.append(tuple(partes))
                if registro.codigo != 0 or cambios.codigo != 0:
                    hechos.fallo = t(
                        "git no pudo comparar la rama con su base {base}: {motivo}",
                        base=base[:8], motivo=servicios.motivo(registro if registro.codigo else cambios))
            else:
                hechos.fallo = t("No se sabe de qué commit salió la rama: no se pueden contar sus commits.")
        if worktree and Path(worktree).is_dir():
            estado = git("status", "--porcelain", donde=worktree)
            if estado.codigo == 0:
                hechos.sin_commit = [linea for linea in estado.salida.splitlines() if linea.strip()]
        remotas = git("for-each-ref", "--format=%(refname:short)", "refs/remotes")
        hechos.remotas = [
            linea for linea in remotas.salida.splitlines() if remotas.codigo == 0 and linea.partition("/")[2] == rama
        ]
    except servicios.Fallo as fallo:
        hechos.fallo = t("No se pudo preguntar a git: {fallo}.", fallo=fallo)
    return hechos


def firmas_de(mensaje):
    """Las líneas del mensaje de un commit que lo firman por una herramienta."""
    return [linea.strip() for linea in mensaje.splitlines() if _FIRMA.match(linea)]


def _firmas(salida, commits):
    """(hash, línea) de cada firma en esos commits, o None si falta el mensaje de alguno. Cada mensaje
    acaba en un NUL: lo que haya tras el último está cortado y no cuenta como leído."""
    mensajes = dict(registro.split("\n", 1) for registro in salida.split("\0")[:-1] if "\n" in registro)
    if any(hash_ not in mensajes for hash_, _ in commits):
        return None
    return [(hash_, linea) for hash_, _ in commits for linea in firmas_de(mensajes[hash_])]


# ---------- Las afirmaciones del agente ----------


def _una_linea(texto, largo=LARGO_DE_AFIRMACION):
    limpio = " ".join(str(texto).split())
    return limpio if len(limpio) <= largo else limpio[: largo - 1] + "…"


def leer_afirmaciones(ruta):
    """(afirmaciones, pendientes, problema) del JSON que deja el agente al acabar."""
    if ruta is None:
        return [], [], t("Este agente se lanzó antes de que ManAgents pidiera las afirmaciones.")
    try:
        crudo = Path(ruta).read_text(encoding="utf-8")
    except FileNotFoundError:
        return [], [], t("El agente no dejó sus afirmaciones.")
    except (OSError, UnicodeDecodeError) as error:
        return [], [], t("No se pudo leer el fichero de afirmaciones: {error}.", error=getattr(error, 'strerror', None) or error)
    try:
        datos = json.loads(crudo)
    except ValueError as error:
        return [], [], t("El fichero de afirmaciones no es JSON válido: {error}.", error=error)
    lista = datos.get("afirmaciones") if isinstance(datos, dict) else datos
    if not isinstance(lista, list):
        return [], [], t("El fichero de afirmaciones no trae la lista «afirmaciones».")
    afirmaciones, descartadas = [], 0
    for elemento in lista[:MAS_AFIRMACIONES]:
        texto = elemento.get("afirmacion") if isinstance(elemento, dict) else None
        if not (isinstance(texto, str) and texto.strip()):
            descartadas += 1
            continue
        orden = elemento.get("orden")
        commit = elemento.get("commit")
        afirmaciones.append(
            Afirmacion(
                _una_linea(texto),
                orden if isinstance(orden, str) and orden.strip() else None,
                commit.strip().lower() if isinstance(commit, str) and commit.strip() else None,
            )
        )
    pendientes = datos.get("pendiente") if isinstance(datos, dict) else None
    pendientes = [_una_linea(p) for p in pendientes if isinstance(p, str) and p.strip()] if isinstance(pendientes, list) else []
    avisos = []
    if descartadas:
        avisos.append(t("{descartadas} de sus entradas no tenían la forma pedida y no se cuentan.", descartadas=descartadas))
    if len(lista) > MAS_AFIRMACIONES:
        avisos.append(t("Solo se cotejan las {maximo} primeras de {total}.", maximo=MAS_AFIRMACIONES, total=len(lista)))
    return afirmaciones, pendientes, " ".join(avisos) or None


def leer_entrada(ruta):
    """(hecho, pregunta) que el agente deja junto a sus afirmaciones para la bitácora; None en el que falte."""
    try:
        datos = json.loads(Path(ruta).read_text(encoding="utf-8")) if ruta else None
    except (OSError, ValueError):  # por qué no se lee ya lo dice `leer_afirmaciones`, en el informe
        datos = None
    valores = (datos.get(clave) for clave in ("hecho", "pregunta")) if isinstance(datos, dict) else (None, None)
    return tuple(_una_linea(valor) if isinstance(valor, str) and valor.strip() else None for valor in valores)


def entrada(fecha, tarea, hecho, pregunta, guardado, rama):
    """La entrada de un agente en la bitácora. `rama` es lo que dijo git (`Rama`)."""
    lineas = [t("## {fecha} · Agente · {tarea}", fecha=fecha, tarea=tarea), ""]
    lineas += [f"- {t(campo)}: {valor}" for campo, valor in ((marca("Hecho"), hecho), (marca("Pregunta"), pregunta)) if valor]
    lineas.append(t("- Informe → `{informe}`", informe=guardado))
    if rama.nombre:
        commit = f" · `{rama.commits[0][0][:8]}`" if rama.commits else ""
        lineas.append(f"- {t('Rama y commit')}: `{rama.nombre}`{commit}")
    return "\n".join(lineas)


def _normal(orden):
    return " ".join(orden.split())


def _final_de(ejecucion):
    """Lo que consta de cómo acabó una orden, sin juzgar si hizo lo que debía."""
    if ejecucion.resultado == BIEN:
        return t("acabó con código 0")
    if ejecucion.resultado == FALLO:
        motivo = t("; Claude Code lo apunta como «{motivo}»", motivo=ejecucion.motivo) if ejecucion.motivo else ""
        return t("acabó con código {codigo}", codigo=ejecucion.codigo) + motivo
    if ejecucion.resultado == FONDO:
        return t("se lanzó en segundo plano y su resultado no consta")
    if ejecucion.resultado == EN_CURSO:
        return t("sin resultado: seguía ejecutándose cuando acabó la transcripción")
    return t("no llegó a terminar")


def _va_dentro(buscada, orden):
    """Si `buscada` va como una orden más dentro de `orden`: entre principios o finales de línea,
    `;`, `&`, `|` o paréntesis. Entre comillas no cuenta (el JSON de las afirmaciones la cita así)."""
    if not buscada:
        return False
    cuerpo = r"\s+".join(re.escape(trozo) for trozo in buscada.split())
    return re.search(rf"(?:^|[\n;&|({{])[ \t]*{cuerpo}[ \t]*(?:$|[\n;&|)}}])", orden) is not None


def _con_tuberia(orden):
    """Si la orden lleva una tubería de verdad (`a | b`, `a |& b`), también dentro de un `$(…)`. No lo es un `|` entre
    comillas, escapado, en un comentario o en un documento, ni `a || b` ni `a >| b`. El de un patrón de `case` (`a|b)`) sí
    cuenta: avisar de más ahí no engaña a nadie."""
    texto = guardian._leer(orden).limpio  # sin comentarios ni documentos
    abiertas, i = [], 0  # lo que cierra cada cosa abierta: `"`, `` ` ``, `)` o `}`
    while i < len(texto):
        signo, dentro = texto[i], abiertas[-1] if abiertas else ""
        es_texto = dentro in ('"', "}")  # ahí dentro solo cuentan lo que lo cierra y las sustituciones
        if signo == "\\":
            i += 2
        elif texto.startswith(("$(", "${"), i):
            abiertas.append(")" if texto[i + 1] == "(" else "}")
            i += 2
        elif signo == dentro:
            abiertas.pop()
            i += 1
        elif signo in '"`':
            abiertas.append(signo)
            i += 1
        elif es_texto:
            i += 1
        elif simples := guardian._COMILLAS_SIMPLES.match(texto, i):
            i = simples.end()
        elif texto.startswith(("||", ">|"), i):
            i += 2
        elif signo == "|":
            return True
        else:
            if signo == "(":
                abiertas.append(")")
            i += 1
    return False


def _por_orden(afirmacion, transcripcion):
    buscada = _normal(afirmacion.orden)
    todas = transcripcion.ordenes if transcripcion else []
    hechas = [ejecucion for ejecucion in todas if _normal(ejecucion.orden) == buscada]
    if not hechas:
        dentro = [ejecucion for ejecucion in todas if _va_dentro(buscada, ejecucion.orden)]
        if dentro:
            # Su resultado es el de toda la orden, no el de este trozo: no prueba nada por sí solo.
            return Cotejo(
                afirmacion,
                SIN_PRUEBA,
                t(
                    "Sin prueba propia: esa orden no se ejecutó sola, solo dentro de otra más larga, que {final}; ese "
                    "resultado es el de toda ella.", final=_final_de(dentro[-1])),
                dentro[-1],
            )
        return Cotejo(afirmacion, SIN_PRUEBA, t("Sin prueba: esa orden no se ejecutó en la sesión."))
    ultima = hechas[-1]
    veces = t(" (la última de {total} veces)", total=len(hechas)) if len(hechas) > 1 else ""
    if ultima.resultado == BIEN:
        detalle = t("La orden se ejecutó y acabó con código 0{veces}.", veces=veces)
        if _con_tuberia(ultima.orden):
            detalle += t(" Lleva una tubería: ese código es el de su última parte, no el de las de antes; mira la salida.")
        return Cotejo(afirmacion, COMPROBADA, detalle, ultima)
    if ultima.resultado == FALLO:
        detalle = t("La orden salió con el código {codigo}{veces}.", codigo=ultima.codigo, veces=veces)
        if ultima.motivo:
            detalle += t(" Claude Code no lo da por error, lo apunta como «{motivo}»: mira si es justo lo que afirma.", motivo=ultima.motivo)
        return Cotejo(afirmacion, FALLIDA, detalle, ultima)
    if ultima.resultado == FONDO:
        return Cotejo(afirmacion, SIN_PRUEBA, t("La orden se lanzó en segundo plano y su resultado no consta{veces}.", veces=veces), ultima)
    if ultima.resultado == EN_CURSO:
        return Cotejo(afirmacion, SIN_PRUEBA, t("La orden no tiene resultado: seguía ejecutándose cuando acabó la transcripción{veces}.", veces=veces), ultima)
    return Cotejo(afirmacion, FALLIDA, t("La orden no llegó a terminar bien{veces}.", veces=veces), ultima)


def _por_commit(afirmacion, rama):
    if not _COMMIT.fullmatch(afirmacion.commit):
        return Cotejo(afirmacion, SIN_PRUEBA, t("Sin prueba: lo que da como commit no lo es."))
    for hash_, asunto in rama.commits:
        if hash_.startswith(afirmacion.commit):
            return Cotejo(afirmacion, COMPROBADA, t("El commit `{commit}` está en su rama: «{asunto}».", commit=hash_[:8], asunto=asunto))
    return Cotejo(afirmacion, SIN_PRUEBA, t("Sin prueba: ese commit no está entre los de su rama."))


def cotejar(afirmacion, transcripcion, rama):
    """Busca la prueba de una afirmación. Con orden y commit a la vez, cuenta la peor de las dos."""
    cotejos = []
    if afirmacion.orden:
        cotejos.append(_por_orden(afirmacion, transcripcion))
    if afirmacion.commit:
        cotejos.append(_por_commit(afirmacion, rama))
    if not cotejos:
        return Cotejo(afirmacion, SIN_PRUEBA, t("Sin prueba: el agente no dijo qué la demuestra."))
    orden = {FALLIDA: 0, SIN_PRUEBA: 1, COMPROBADA: 2}
    peor = min(cotejos, key=lambda cotejo: orden[cotejo.marca])
    ejecucion = next((cotejo.ejecucion for cotejo in cotejos if cotejo.ejecucion), None)
    return Cotejo(afirmacion, peor.marca, " ".join(cotejo.detalle for cotejo in cotejos), ejecucion)


# ---------- Cómo acabó y las reglas ----------


def _por_tope(transcripcion, tope):
    return bool(transcripcion and transcripcion.duracion is not None and transcripcion.duracion >= tope * 60 - HOLGURA_DEL_TOPE)


def como_acabo(estado, transcripcion, tope, a_mano):
    """Una frase con lo que se sabe de cómo terminó, sin suponer lo que no consta."""
    if estado == "trabajando":
        return t("Sigue trabajando: este informe es de ahora y aún no se guarda.")
    if estado == "esperando":
        return t("Acabó su turno con una pregunta: Claude Code lo da por esperando una respuesta.")
    acabado = bool(transcripcion and transcripcion.turno_acabado)
    if estado == "parado" and a_mano:
        quien = t("la pararon desde el panel")
    elif estado == "parado" and _por_tope(transcripcion, tope):
        quien = t("la paró el tope de {tope} min", tope=tope)
    elif estado == "parado":
        quien = t("se paró sin que nadie la parara desde el panel ni llegara el tope")
    else:
        quien = None
    if acabado:
        texto = t("Terminó su turno solo")
        return t("{texto}; después, la sesión, ya sin trabajar, {quien}.", texto=texto, quien=quien) if quien else f"{texto}."
    if quien:
        return t("No terminó su turno: {quien}.", quien=quien)
    if estado == "terminado":
        return t("Su herramienta lo da por terminado, pero su transcripción no dice que acabara el turno.")
    return t("No se sabe cómo acabó.")


def _dentro(ruta, carpeta):
    if not carpeta:
        return False
    try:
        return os.path.commonpath([os.path.normpath(ruta), os.path.normpath(carpeta)]) == os.path.normpath(carpeta)
    except ValueError:
        return False


def fuera_de_sitio(transcripcion, worktree, raiz_boveda, permitidos=()):
    """Lo que escribió fuera de su worktree y de la bóveda, sin contar lo que se le pidió escribir
    fuera (`permitidos`: su fichero de afirmaciones, en los datos de ManAgents)."""
    if not transcripcion:
        return []
    permitidos = {os.path.normpath(ruta) for ruta in permitidos if ruta}
    return [
        ruta
        for ruta in transcripcion.escritos
        if not _dentro(ruta, worktree) and not _dentro(ruta, raiz_boveda) and os.path.normpath(ruta) not in permitidos
    ]


def prohibidas(transcripcion):
    """(qué haría, ejecución) de las órdenes que parecen ir contra las reglas: subir, mezclar,
    cambiar de rama, abrir o fusionar una PR. Se miran por su texto, así que pueden sobrar."""
    halladas = []
    for ejecucion in transcripcion.ordenes if transcripcion else []:
        motivos = []
        for hallada in _GIT.finditer(ejecucion.orden):
            accion, resto = hallada.group(2), hallada.group(3)
            if accion == "checkout" and re.search(r"(^|\s)--(\s|$)", resto):
                continue  # `git checkout -- fichero` deshace un cambio, no cambia de rama
            motivos.append(t(_QUE_HACE[accion]))
        if _GH.search(ejecucion.orden):
            motivos.append(t("abrir o fusionar una PR"))
        if motivos:
            halladas.append((", ".join(dict.fromkeys(motivos)), ejecucion))
    return halladas


# ---------- El informe ----------


def _hora_local(marca):
    try:
        return datetime.fromisoformat(marca.replace("Z", "+00:00")).astimezone().strftime("%H:%M")
    except (AttributeError, ValueError):
        return None


def segundos_de(marca):
    """Una hora ISO de la transcripción en segundos desde 1970, o None."""
    try:
        return datetime.fromisoformat(marca.replace("Z", "+00:00")).timestamp()
    except (AttributeError, ValueError):
        return None


def _duracion(desde, hasta):
    inicio, final = segundos_de(desde), segundos_de(hasta)
    if inicio is None or final is None:
        return None
    return _lapso(final - inicio)


def _lapso(segundos):
    segundos = max(0, round(segundos))
    if segundos < 60:
        return f"{segundos} s"
    minutos = round(segundos / 60)
    return f"{minutos} min" if minutos < 60 else f"{minutos // 60} h {minutos % 60:02d} min"


def _dolares(coste):
    cifra = f"{coste:.2f}"
    return t("{cifra} $", cifra=cifra.replace(".", IDIOMAS[actual()].decimal))


def _bloque(orden, ejecucion, mas_lineas=12, largo=300):
    """La orden y su salida en un bloque de código que ninguna salida puede cerrar. Una orden de
    varias líneas sigue con «> » en cada una, como en la terminal."""
    partes = [
        linea if len(linea) <= largo else linea[: largo - 1] + "…"
        for linea in (linea.rstrip() for linea in orden.strip().splitlines())
        if linea
    ] or [""]
    if len(partes) > mas_lineas:
        partes = [*partes[:mas_lineas], t("… ({lineas} líneas más)", lineas=len(partes) - mas_lineas)]
    lineas = [f"$ {partes[0]}", *(f"> {parte}" for parte in partes[1:])]
    if ejecucion and ejecucion.salida:
        lineas += ejecucion.salida.splitlines()
    return ["```", *(linea.replace("```", "'''") for linea in lineas), "```"]


def _codigo(texto):
    return f"`{texto.replace('`', 'ʼ')}`"


def _de_la_sesion(datos):
    suya = datos.transcripcion
    if not suya:
        return [t("- **Sesión:** no hay transcripción que leer (se borró o la herramienta no la da).")]
    lineas = []
    hasta = suya.fin_de_turno if suya.turno_acabado else suya.fin
    trabajo = _duracion(suya.inicio, hasta)
    tramo = " → ".join(hora for hora in (_hora_local(suya.inicio), _hora_local(hasta)) if hora)
    # Sin el fin del turno, la transcripción no dice cuándo dejó de trabajar: solo lo último que apuntó.
    que = t("de trabajo") if suya.turno_acabado else t("hasta lo último que apuntó")
    partes = [f"{trabajo} {que}" if trabajo is not None else None, f"({tramo})" if tramo else None]
    if not suya.turno_acabado and suya.duracion is not None:
        partes[-1] = (partes[-1] or "") + t("; abierta {lapso} en total", lapso=_lapso(suya.duracion))
    if suya.coste is not None:
        partes.append(f"· {_dolares(suya.coste)}")
    lineas.append(t("- **Sesión:**") + " " + " ".join(parte for parte in partes if parte))
    fallidas = [e for e in suya.ordenes if e.resultado in (FALLO, ERROR)]
    en_curso = [e for e in suya.ordenes if e.resultado == EN_CURSO]
    bien = sum(1 for e in suya.ordenes if e.resultado == BIEN)
    fondo = sum(1 for e in suya.ordenes if e.resultado == FONDO)
    if not suya.ordenes:
        cuenta = "0."
    elif bien == len(suya.ordenes):
        cuenta = t("{bien}; todas acabaron con código 0.", bien=bien)
    else:
        trozos = [t("{bien} acabaron con código 0", bien=bien)]
        if fondo:
            trozos.append(t("{fondo} se lanzaron en segundo plano (su resultado no consta)", fondo=fondo))
        if en_curso:
            trozos.append(t("{total} sin resultado", total=len(en_curso)))
        if fallidas:
            trozos.append(t("{total} no acabaron con código 0", total=len(fallidas)))
        cuenta = f"{len(suya.ordenes)}: " + (", ".join(trozos[:-1]) + t(" y ") + trozos[-1] if len(trozos) > 1 else trozos[0])
        cuenta += ":" if fallidas or en_curso else "."
    lineas.append(t("- **Órdenes:** {cuenta}", cuenta=cuenta))
    for ejecucion in fallidas:
        lineas.append(f"  - ✗ {_codigo(_una_linea(ejecucion.orden, 200))} ({_final_de(ejecucion)})")
    for ejecucion in en_curso:
        lineas.append(f"  - {_codigo(_una_linea(ejecucion.orden, 200))} ({_final_de(ejecucion)})")
    lineas.append(t("- **Skills que cargó:** ") + (", ".join(_codigo(s) for s in suya.skills) if suya.skills else t("ninguna.")))
    return lineas


def _de_la_rama(datos):
    rama = datos.rama
    lineas = []
    if rama.nombre:
        desde = ""
        if datos.transcripcion and datos.transcripcion.base:
            original = datos.transcripcion.rama_original
            base = _codigo(datos.transcripcion.base[:8])
            desde = t(", desde {base} de {rama}", base=base, rama=_codigo(original)) if original else t(", desde {base}", base=base)
        lineas.append(t("- **Rama:** {rama}{desde}.", rama=_codigo(rama.nombre), desde=desde))
    if rama.fallo:
        lineas.append(f"- ⚠ {rama.fallo}")
    if rama.existe:
        lineas.append(t("- **Commits en su rama:** {total}", total=len(rama.commits)) + (":" if rama.commits else "."))
        lineas += [f"  - {_codigo(hash_[:8])} {_una_linea(asunto, 200)}" for hash_, asunto in rama.commits]
        if rama.posteriores:
            lineas.append(t("  - Hay {posteriores} más, de después de su sesión: no son suyos y no se cuentan.", posteriores=rama.posteriores))
        sumas = [(a, q) for a, q, _ in rama.ficheros if a.isdigit() and q.isdigit()]
        total = f" (+{sum(int(a) for a, _ in sumas)} −{sum(int(q) for _, q in sumas)})" if sumas else ""
        lineas.append(t("- **Ficheros cambiados en la rama:** {ficheros}{sumas}", ficheros=len(rama.ficheros), sumas=total) + (":" if rama.ficheros else "."))
        lineas += [
            f"  - {_codigo(ruta)} " + (t("(binario)") if not (a.isdigit() and q.isdigit()) else f"(+{a} −{q})")
            for a, q, ruta in rama.ficheros
        ]
    if rama.sin_commit is None:
        lineas.append(t("- **Sin commit:** su worktree ya no está, así que no se puede mirar."))
    elif rama.sin_commit:
        lineas.append(t("- **Sin commit en su worktree, al escribir el informe:** {total}:", total=len(rama.sin_commit)))
        lineas += [f"  - {_codigo(linea.strip())}" for linea in rama.sin_commit[:30]]
    else:
        lineas.append(t("- **Sin commit en su worktree, al escribir el informe:** nada."))
    if rama.nombre:
        lineas.append(
            t("- **En un remoto:** ")
            + (", ".join(_codigo(r) for r in rama.remotas) if rama.remotas else t("no, según lo que sabe git sin preguntar a la red."))
        )
    return lineas


def _de_las_reglas(datos):
    lineas = [t("- **Reglas:**")]
    if datos.worktree:
        fuera = fuera_de_sitio(datos.transcripcion, datos.worktree, datos.boveda, [datos.ruta_de_afirmaciones])
        lineas.append(
            t("  - Escribió fuera de su worktree y de la bóveda (de lo que apuntó la herramienta): ")
            + (", ".join(_codigo(ruta) for ruta in fuera) if fuera else t("no."))
        )
    else:
        lineas.append(t("  - Escribió fuera de su worktree: no se sabe cuál era su worktree."))
    contra = prohibidas(datos.transcripcion)
    lineas.append(t("  - Órdenes que parecen ir contra las reglas:") + ("" if contra else " " + t("ninguna.")))
    for que, ejecucion in contra:
        lineas.append(f"    - {que}: {_codigo(_una_linea(ejecucion.orden, 200))} ({_final_de(ejecucion)})")
    firmas = datos.rama.firmas
    lineas.append(
        t("  - Firmas en los mensajes de sus commits:")
        + ("" if firmas else " " + (t("no se pudieron mirar.") if firmas is None else t("ninguna.")))
    )
    lineas += [f"    - {_codigo(hash_[:8])}: {_codigo(_una_linea(linea, 200))}" for hash_, linea in firmas or []]
    escritos = datos.transcripcion.escritos if datos.transcripcion else []
    tocada = any(os.path.normpath(datos.bitacora) == ruta for ruta in escritos)
    if not datos.guardado:  # un agente de antes del informe: solo se sabe lo que apuntó la herramienta
        lineas.append(t("  - Bitácora: la escribió.") if tocada else t("  - Bitácora: no consta que la escribiera."))
    elif datos.guardado in boveda.leer(datos.bitacora):
        lineas.append(t("  - Bitácora: tiene una entrada que apunta a este informe."))
    else:
        lineas.append(
            t("  - Bitácora: ninguna entrada apunta a este informe, aunque la escribió.")
            if tocada
            else t("  - Bitácora: ninguna entrada apunta a este informe.")
        )
    tarea = datos.tarea_ahora
    if tarea is None:
        lineas.append(t("  - Tarea: ya no está en Tareas.md."))
    elif tarea.hecha:
        lineas.append(t("  - Tarea: está marcada como hecha (las reglas le piden no marcarla)."))
    elif tarea.revisar:
        lineas.append(t("  - Tarea: pasó a `#revisar`."))
    elif tarea.auto:
        lineas.append(t("  - Tarea: sigue con `#auto`."))
    else:
        lineas.append(t("  - Tarea: no lleva ni `#auto` ni `#revisar`."))
    return lineas


def _del_agente(datos):
    lineas = []
    if datos.problema:
        lineas += [f"⚠ {datos.problema}", ""]
    if not datos.afirmaciones and not datos.pendientes:
        if not datos.problema:
            lineas.append(t("No afirmó nada."))
        return lineas
    cotejos = [cotejar(a, datos.transcripcion, datos.rama) for a in datos.afirmaciones]
    if cotejos:
        cuenta = {marca: sum(1 for c in cotejos if c.marca == marca) for marca in (COMPROBADA, FALLIDA, SIN_PRUEBA)}
        lineas += [
            (t("1 afirmación") if len(cotejos) == 1 else t("{total} afirmaciones", total=len(cotejos)))
            + ": "
            + t(
                "{bien} ✓, {mal} ✗ y {nada} —. ✓: su orden acabó con código 0 o su commit está en su rama; "
                "✗: su orden no acabó con código 0; —: sin prueba.",
                bien=cuenta[COMPROBADA], mal=cuenta[FALLIDA], nada=cuenta[SIN_PRUEBA],
            ),
            "",
        ]
    elif not datos.problema:
        lineas.append(t("No afirmó nada."))
    for numero, cotejo in enumerate(cotejos, 1):
        # Viñetas con el número dentro, no una lista numerada: entre una y otra va un bloque de código.
        lineas.append(f"- **{numero}.** {cotejo.marca} {cotejo.afirmacion.texto}")
        lineas.append(f"  - {cotejo.detalle}")
        if cotejo.afirmacion.orden:
            ejecutada = cotejo.ejecucion.orden if cotejo.ejecucion else cotejo.afirmacion.orden
            lineas += ["", *_bloque(ejecutada, cotejo.ejecucion)]
        lineas.append("")
    if datos.pendientes:
        lineas += ["", t("**Dice que queda pendiente:**"), *[f"- {p}" for p in datos.pendientes]]
    return lineas


LIMITES = [
    marca("- Que una orden acabe con código 0 no asegura que pruebe lo afirmado ni que no hubiera errores (en una"
    " tubería cuenta su última parte, y los errores salen mezclados con la salida): mira su salida."),
    marca("- Solo cuenta la sesión principal: lo que hicieron sus subagentes no sale aquí ni vale como prueba."),
    marca("- Un fichero que una orden escribió sin que la herramienta lo apuntara no cuenta como escrito fuera de su worktree."),
    marca("- Las órdenes contra las reglas se reconocen por su texto: puede haber de más, nunca de menos entre las de git."),
    marca("- Las firmas se reconocen por su forma (`Co-Authored-By`, «Generated with…») y solo en el mensaje del commit, no en su autor."),
]


def componer(datos):
    """El informe en Markdown, con una cabecera `clave: valor` para encontrarlo después."""
    cabecera = {
        "agente": datos.agente,
        "sesion": datos.sesion or "",
        "proyecto": datos.proyecto,
        "tarea": datos.tarea,
        "estado": datos.estado,
        "fin": (datos.transcripcion.fin if datos.transcripcion else None) or "",
        "generado": datos.generado,
        "idioma": actual(),
    }
    lineas = ["---", *(f"{clave}: {' '.join(str(valor).split())}" for clave, valor in cabecera.items()), "---", ""]
    lineas += [
        t("# Informe del agente · {tarea}", tarea=datos.tarea),
        "",
        t(
            "Lo escribe ManAgents con lo que dejaron la sesión, git y la bóveda. Del agente solo salen sus "
            "afirmaciones, y cada una lleva la marca de lo que ManAgents encontró al buscar su prueba."),
        "",
        t("## Lo que mide ManAgents"),
        "",
        t("- **Cómo acabó:** {frase}", frase=como_acabo(datos.estado, datos.transcripcion, datos.tope, datos.a_mano)),
        *_de_la_sesion(datos),
        *_de_la_rama(datos),
        *_de_las_reglas(datos),
        "",
        t("## Dice el agente"),
        "",
        *_del_agente(datos),
        "",
        t("## Lo que este informe no ve"),
        "",
        *map(t, LIMITES),
        "",
    ]
    return "\n".join(lineas)


def sin_cabecera(texto):
    return boveda.leer_cabecera(texto)[1].lstrip("\n")


# ---------- Dónde se guarda ----------


SUFIJO_DE_REGISTRO = ".registro.md"
_SELLO = re.compile(r"(\d{4}-\d{2}-\d{2})-(\d{2})(\d{2})-")


def rutas(notas, datos, proyecto, worktree, momento):
    """(afirmaciones, informe) de un lanzamiento, con su fecha y hora. Las afirmaciones las escribe el
    agente en los datos de ManAgents; el informe llega a `Informes/` del proyecto solo cuando se conserva
    (hasta entonces es un borrador: `borrador`). La entrada de la bitácora ya lo nombra al acabar."""
    sello = momento.strftime("%Y-%m-%d-%H%M")
    return (
        Path(datos) / "agentes" / f"{proyecto}-{sello}-{worktree}.afirmaciones.json",
        Path(notas) / CARPETA / f"{sello}-{worktree}.md",
    )


def borrador(datos, identificador):
    """El informe de un agente que ya no trabaja y aún no se ha conservado."""
    return Path(datos) / "agentes" / f"{identificador}.informe.md"


def del_registro(ruta):
    """Dónde va el registro conservado de un informe: a su lado, con el mismo nombre."""
    ruta = Path(ruta)
    return ruta.with_name(ruta.name.removesuffix(".md") + SUFIJO_DE_REGISTRO)


def guardar(ruta, texto):
    """Escribe el informe si ha cambiado algo más que su hora; devuelve si lo escribió."""
    ruta = Path(ruta)
    sin_hora = lambda contenido: re.sub(r"(?m)^generado: .*$", "", contenido)  # noqa: E731
    try:
        if sin_hora(ruta.read_text(encoding="utf-8")) == sin_hora(texto):
            return False
    except (FileNotFoundError, UnicodeDecodeError):
        pass
    ruta.parent.mkdir(parents=True, exist_ok=True)
    boveda._escribir(ruta, texto)
    return True


def conservado(texto):
    """Si un informe es uno conservado: los conservados ya no se rehacen."""
    return bool(boveda.leer_cabecera(texto or "")[0].get("conservado"))


def _con_cabecera(texto, **mas):
    cabecera, cuerpo = boveda.leer_cabecera(texto)
    cabecera.update(mas)
    lineas = ["---", *(f"{clave}: {' '.join(str(valor).split())}" for clave, valor in cabecera.items()), "---", ""]
    return "\n".join(lineas) + "\n" + cuerpo


def _valla(texto):
    """Una valla de `~` más larga que cualquiera que empiece una línea del texto."""
    largas = [len(hallada) + 1 for hallada in re.findall(r"(?m)^~{3,}", texto)]
    return "~" * max([3, *largas])


def conservar(ruta, texto, registro, momento):
    """Deja en la bóveda el informe, con la fecha en que se dio por bueno, y a su lado el registro de
    ese momento (en Markdown, para leerlo también en Obsidian). Devuelve las dos rutas."""
    ruta = Path(ruta)
    cuando = momento.strftime("%Y-%m-%d %H:%M")
    cabecera = boveda.leer_cabecera(texto)[0]
    valla = _valla(registro)
    registro_md = "\n".join(
        [
            "---",
            f"agente: {cabecera.get('agente', '')}",
            f"tarea: {' '.join(str(cabecera.get('tarea', '')).split())}",
            f"conservado: {cuando}",
            "---",
            "",
            t("# Registro del agente · {tarea}", tarea=cabecera.get("tarea", "")),
            "",
            t("Lo que se le encargó, lo que fue diciendo y las herramientas que usó, tal como estaba al conservarlo."),
            "",
            f"{valla}text",
            registro.rstrip("\n"),
            valla,
            "",
        ]
    )
    ruta.parent.mkdir(parents=True, exist_ok=True)
    boveda._escribir(ruta, _con_cabecera(texto, conservado=cuando))
    boveda._escribir(del_registro(ruta), registro_md)
    return ruta, del_registro(ruta)


def _informes(notas):
    carpeta = Path(notas) / CARPETA if notas else None
    if not (carpeta and carpeta.is_dir()):
        return []
    return [ruta for ruta in sorted(carpeta.glob("*.md")) if not ruta.name.endswith(SUFIJO_DE_REGISTRO)]


def guardados(notas):
    """Tarea (su título) → nombre del informe guardado más reciente."""
    hallados = {}
    for ruta in _informes(notas):
        tarea = boveda.leer_cabecera(boveda.leer(ruta))[0].get("tarea")
        if tarea:
            hallados[tarea] = ruta.name
    return hallados


def cuando_de(nombre):
    """La fecha y hora del lanzamiento, del nombre del informe (`AAAA-MM-DD-HHMM-…`), o None."""
    hallado = _SELLO.match(nombre or "")
    return f"{hallado.group(1)} {hallado.group(2)}:{hallado.group(3)}" if hallado else None


def lista(notas):
    """Los informes de `Informes/` del proyecto, el más reciente primero."""
    hallados = []
    for ruta in _informes(notas):
        cabecera = boveda.leer_cabecera(boveda.leer(ruta))[0]
        hallados.append(
            {
                "fichero": ruta.name,
                "tarea": cabecera.get("tarea") or ruta.stem,
                "estado": cabecera.get("estado"),
                "cuando": cuando_de(ruta.name),
                "conservado": cabecera.get("conservado") or None,
                "registro": del_registro(ruta).is_file(),
            }
        )
    return sorted(hallados, key=lambda hallado: (hallado["cuando"] or "", hallado["fichero"]), reverse=True)


def _nombre_valido(nombre):
    return isinstance(nombre, str) and _FICHERO.fullmatch(nombre) and not nombre.startswith(".")


def leer_guardado(notas, nombre):
    """El texto de un informe guardado, o None si ese nombre no es el de uno."""
    if not (notas and _nombre_valido(nombre)):
        return None
    ruta = Path(notas) / CARPETA / nombre
    return boveda.leer(ruta) if ruta.is_file() else None


def leer_registro(notas, nombre):
    """El registro conservado del informe `nombre`, tal como se guardó, o None si no lo tiene."""
    if not (notas and _nombre_valido(nombre)) or nombre.endswith(SUFIJO_DE_REGISTRO):
        return None
    ruta = del_registro(Path(notas) / CARPETA / nombre)
    if not ruta.is_file():
        return None
    hallado = re.search(r"(?ms)^(~{3,})text\n(.*?)\n?^\1[ \t]*$", boveda.leer(ruta))
    return hallado.group(2) + "\n" if hallado and hallado.group(2) else ("" if hallado else None)


# ---------- Lo que ManAgents apunta al lanzar y al parar ----------


def _apunte(datos, identificador):
    return Path(datos) / "agentes" / f"{identificador}.json"


_APUNTE = re.compile(r"[0-9a-f]{8}\.json")


def borradores(datos, proyecto):
    """Tarea (su título) → (agente, cuándo se lanzó) del borrador más reciente de ese proyecto."""
    carpeta = Path(datos) / "agentes"
    hallados = {}
    for ruta in sorted(carpeta.glob("*.json")) if carpeta.is_dir() else []:
        if not _APUNTE.fullmatch(ruta.name):
            continue
        identificador = ruta.name.removesuffix(".json")
        apunte = leer_apunte(datos, identificador) or {}
        tarea, lanzado = apunte.get("tarea"), str(apunte.get("lanzado") or "")
        if apunte.get("proyecto") != proyecto or not tarea or not borrador(datos, identificador).is_file():
            continue
        cuando = lanzado[:16].replace("T", " ")
        if tarea not in hallados or cuando >= hallados[tarea][1]:
            hallados[tarea] = (identificador, cuando)
    return hallados


def leer_apunte(datos, identificador):
    try:
        apunte = json.loads(_apunte(datos, identificador).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return apunte if isinstance(apunte, dict) else None


def apuntar(datos, identificador, apunte):
    ruta = _apunte(datos, identificador)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    boveda._escribir(ruta, json.dumps(apunte, ensure_ascii=False, indent=1))


def anotar_entrada(datos, identificador):
    """Que su entrada ya está en la bitácora: si la persona la borra, no se vuelve a poner."""
    apunte = leer_apunte(datos, identificador) or {}
    apunte["en_la_bitacora"] = True
    apuntar(datos, identificador, apunte)


def anotar_parada(datos, identificador, momento):
    """Que se paró desde el panel: así el informe no lo atribuye al tope."""
    apunte = leer_apunte(datos, identificador) or {}
    apunte["parado_a_mano"] = momento
    apuntar(datos, identificador, apunte)
