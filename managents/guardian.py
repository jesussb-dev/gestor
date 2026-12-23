"""El guardián: decide si una acción incumple una regla, siempre igual y sin que intervenga un modelo.

Lo ejecutan Claude Code, antes de cada herramienta, y git, antes de mover una rama. Corre suelto
(`python3 -I -S guardian.py claude|agente|git|subida`), copiado a los datos de ManAgents junto a un `ajustes.json`
que dice dónde están las skills y qué se apunta: por eso no importa nada del paquete.

- `claude`: una sesión con una persona delante. Cambiar los propios controles se le pregunta.
- `agente`: el agente autónomo. Cambiarlos se rechaza.
- `git`: el suceso `reference-transaction`, que `--no-verify` no se salta.
- `subida`: el suceso `pre-push`, solo en los proyectos con la puerta local de fusión.

Si algo falla aquí dentro, la acción se rechaza: un control que se abre al romperse no es un control.
El diseño, con lo que no garantiza, está en `docs/diseno-reglas.md`.
"""

import fnmatch
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

ESPERA = 15  # segundos para cada orden de git o de gh que lanza una comprobación
CADUCIDAD = 30 * 86400  # segundos que se guarda qué skills leyó una sesión
CLAVES = {"id", "tipo", "patron", "comprobacion", "ficheros", "motivo", "salta", "no_salta"}

MENSAJES = {
    "es": {
        "lectura": "Antes de tocar {fichero} hay que cargar la skill «{skill}» (herramienta Skill, o leer entero {ruta}). Cárgala y repite.",
        "regla": "Regla «{id}» ({skill}): {motivo}",
        "excepcion": "Si de verdad hace falta una excepción, la da la persona desde su terminal: managents reglas permitir {id}",
        "sin_verificar": "No se saltan los ganchos de git (--no-verify). Arregla lo que rechazan.",
        "ganchos": "Los ganchos de git de este proyecto no se apagan ni se cambian desde una sesión.",
        "mando": "Activar, desactivar o permitir reglas lo hace la persona desde su terminal, no el agente.",
        "controles": "{fichero} es parte de los controles que vigilan esta sesión: cambiarlo lo decide la persona.",
        "fusion": "Puerta de fusión de {repo}: {motivo}",
        "fusion_sin_commit": "pasa --match-head-commit {sha}, el commit entero que se va a fusionar.",
        "fusion_sin_pr": "GitHub no contesta por esa PR y no se sabe qué se fusionaría ({error}).",
        "fusion_sin_pruebas": "falta decir qué pruebas valen. Lo hace la persona desde su terminal: managents reglas pruebas --help",
        "fusion_sin_verde": "las pruebas de {sha} no constan en verde.",
        "fusion_ci": "En GitHub, el flujo «{flujo}»: {estado}.",
        "fusion_local": "Aquí faltan {faltan} de {total} órdenes de prueba. Con ese commit puesto y sin cambios: managents reglas probar",
        "fusion_otra_via": "se fusiona y se sube con una PR y «gh pr merge», que es donde se miran las pruebas.",
        "ci_nada": "no ha corrido sobre ese commit",
        "ci_mal": "sin acabar o en rojo ({cuales})",
        "ci_saltada": "no ha llegado a probar nada",
        "subida": "A «{principal}» no se sube directamente: abre una rama y una PR.",
        "sin_puerta": "la puerta de fusión está puesta en git, pero falta {ruta}. Que la persona repita: managents reglas activar",
        "averia": "El guardián de ManAgents ha fallado y, por seguridad, rechaza la acción: {error}",
        "rota": "{ruta}: {error}",
    },
    "en": {
        "lectura": "Before touching {fichero} you must load the “{skill}” skill (Skill tool, or read all of {ruta}). Load it and try again.",
        "regla": "Rule “{id}” ({skill}): {motivo}",
        "excepcion": "If an exception is really needed, the person grants it from their terminal: managents reglas permitir {id}",
        "sin_verificar": "Git hooks are not skipped (--no-verify). Fix what they reject.",
        "ganchos": "This project's git hooks are not turned off or changed from a session.",
        "mando": "Enabling, disabling or allowing rules is done by the person from their terminal, not by the agent.",
        "controles": "{fichero} is part of the controls that watch this session: changing it is the person's decision.",
        "fusion": "Merge gate of {repo}: {motivo}",
        "fusion_sin_commit": "pass --match-head-commit {sha}, the full commit that is going to be merged.",
        "fusion_sin_pr": "GitHub does not answer for that PR, so what would be merged is unknown ({error}).",
        "fusion_sin_pruebas": "nobody has said which tests count. The person does it from their terminal: managents reglas pruebas --help",
        "fusion_sin_verde": "the tests of {sha} are not on record as passing.",
        "fusion_ci": "On GitHub, the “{flujo}” workflow: {estado}.",
        "fusion_local": "Here, {faltan} of {total} test commands are missing. With that commit checked out and no changes: managents reglas probar",
        "fusion_otra_via": "merging and uploading go through a PR and “gh pr merge”, which is where the tests are checked.",
        "ci_nada": "it has not run on that commit",
        "ci_mal": "unfinished or failed ({cuales})",
        "ci_saltada": "it did not get to test anything",
        "subida": "“{principal}” is not pushed to directly: open a branch and a PR.",
        "sin_puerta": "the merge gate is set in git, but {ruta} is missing. The person has to repeat: managents reglas activar",
        "averia": "The ManAgents guardian failed and, to be safe, rejects the action: {error}",
        "rota": "{ruta}: {error}",
    },
}


class ReglaRota(Exception):
    pass


# ---------------------------------------------------------------- órdenes de una línea de terminal

_SEPARADORES = set(";&|()\n")
_PREVIAS = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "}", "time", "command", "exec", "builtin", "nohup", "sudo", "env"}
_ASIGNACION = re.compile(r"[A-Za-z_]\w*\+?=")
# Un documento, sin mirar en qué comillas está: como `_SUSTITUCION`, solo para lo que `_recorre` no sabe seguir.
_DOCUMENTO = re.compile(r"(?<!<)<<(?!<)-?[ \t]*(['\"]?)([A-Za-z_][\w.-]*)\1([^\n]*)\n(.*?)(?<=\n)[ \t]*\2[ \t]*(?=\n|\)|$)", re.S)
# Donde sí se abre un documento: su marca, que con cualquier comilla o barra hace texto todo lo de dentro.
_MARCA = re.compile(r"""<<(-?)[ \t]*((?:\\[^\n]|'[^']*'|"(?:[^"\\]|\\.)*"|[^\s;&|()<>'"\\`])+)""", re.S)
_SHELLS = {"sh", "bash", "zsh", "dash"}
_ABREN, _CIERRAN = {"{", "if", "while", "until", "for", "select", "case"}, {"}", "fi", "done", "esac"}
# `$(…)` o `…`, sin mirar en qué comillas están: solo para lo que `_recorre` no sabe seguir. Una comilla invertida
# escapada es texto: se consume junto a su barra, para no abrir nada con ella.
_SUSTITUCION = re.compile(r"\\[\\`]|\$\(([^()]*)\)|`((?:[^`\\]|\\.)*)`", re.S)
_INVERTIDAS = re.compile(r"`((?:[^`\\]|\\.)*)`", re.S)
_COMILLAS_SIMPLES = re.compile(r"'[^']*'|\$'(?:[^'\\]|\\.)*'", re.S)
# Opciones de git y de gh que van antes del subcomando y llevan un valor detrás.
_GLOBALES = {"git": {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env", "--exec-path"}, "gh": {"-R", "--repo"}}


class Orden:
    """Una orden simple: `texto` normalizado para los patrones, y lo que hace falta para mirarla mejor."""

    def __init__(self, partes, asignaciones, salidas):
        self.asignaciones, self.salidas = asignaciones, salidas
        self.todas = partes
        self.programa = os.path.basename(partes[0]) if partes else ""
        self.globales, resto = [], partes[1:]
        con_valor = _GLOBALES.get(self.programa)
        while con_valor and resto and resto[0].startswith("-"):
            cuantas = 2 if resto[0] in con_valor else 1
            self.globales += resto[:cuantas]
            resto = resto[cuantas:]
        self.partes = [self.programa, *resto] if partes else []
        self.texto = " ".join(self.partes)

    def carpeta(self, base):
        """Dónde actúa: la de la sesión, o la que diga `git -C`."""
        for opcion, valor in zip(self.globales, self.globales[1:]):
            if opcion == "-C":
                base = os.path.join(base, os.path.expanduser(valor))
        return base


def _trozos(linea):
    lector = shlex.shlex(linea, posix=True, punctuation_chars=";&|()<>\n")
    lector.whitespace = " \t\r"
    lector.whitespace_split = True
    lector.commenters = ""
    try:
        return list(lector)
    except ValueError:  # comillas sin cerrar o una barra al final: se mira igual, partida por los separadores
        sin_comillas = linea.translate(str.maketrans("'\"", "  ", "\\"))
        return ["\n" if t.isspace() else t for t in re.split(r"(\s+|[;&|()\n]+)", sin_comillas) if t.strip(" \t") or "\n" in t]


def _acaba_en_un_shell(despues):
    """Si lo que escribe la orden de un documento le llega por una tubería a un shell. `despues` es lo que sigue a la
    marca, sin el documento: la tubería puede seguir en su línea, detrás de él o tras cerrar el grupo en que está.

    Como delante de la marca, vale cualquier palabra: también es un shell el de `docker exec -i x bash`."""
    if not any(shell in despues for shell in _SHELLS):
        return False
    hondura = 0  # de los grupos que se abren después; al cerrar el del documento, sigue en 0
    recibe = cortada = False  # si ya ha pasado por una tubería, y si esa lista de órdenes ya ha acabado
    empieza, anterior = False, ""  # si aquí empieza una orden, y el último separador, si no hay nada detrás de él
    for trozo in _trozos(despues):
        if set(trozo) <= _SEPARADORES or trozo.endswith("(") and set(trozo) <= set("<>("):
            for signo in re.findall(r"\|\||&&|\|&|>\(|.", trozo, re.S):
                if signo in ("(", ">("):
                    recibe = recibe or signo == ">("
                    hondura += 1
                elif signo == ")" and hondura:
                    hondura -= 1
                elif signo == ")":
                    recibe = cortada = False
                elif signo in ("|", "|&"):
                    recibe = True
                elif not hondura and not (signo == "\n" and anterior in ("|", "|&")):
                    cortada = True
                if signo != "\n":
                    anterior = signo
            empieza = True
            continue
        anterior = ""
        if recibe and not cortada and os.path.basename(trozo) in _SHELLS:
            return True
        if empieza and trozo in _CIERRAN:
            if hondura:
                hondura -= 1
            else:
                recibe = cortada = False
        elif empieza and trozo in _ABREN:
            hondura += 1
        empieza = empieza and trozo in _PREVIAS
    return False


def _sin_una_barra(texto):
    """Lo escapado, como le llega al siguiente shell: ahí una comilla invertida que era texto ya ejecuta."""
    return re.sub(r"\\([\\`$])", r"\1", texto)


def ordenes(linea, hondura=0):
    """Las órdenes simples de una línea, también las de `$(…)`, `bash -c` y un documento que se da a un shell."""
    if hondura > 4:
        return []
    halladas = []
    lectura = _leer(linea)
    for antes, con_comillas, cuerpo, despues in lectura.documentos:
        if set(re.findall(r"[\w.-]+", antes)) & _SHELLS or _acaba_en_un_shell(despues):
            halladas.extend(ordenes(cuerpo if con_comillas else _sin_una_barra(cuerpo), hondura + 1))
        if not con_comillas:  # sin comillas en la marca, el shell sustituye dentro del documento, lo lea quien lo lea
            halladas.extend(_sustituidas(_leer(cuerpo, documento=True), hondura))

    limpia = lectura.limpio
    limpia = re.sub(r"(?<=\s)\d(?=[<>])", "", limpia)  # el `2` de `2>` no es un argumento
    actual = []
    for trozo in [*_trozos(limpia), ";"]:
        if trozo and set(trozo) <= _SEPARADORES:
            if actual:
                halladas.extend(_simple(actual, hondura))
            actual = []
        else:
            actual.append(trozo)
    return halladas + _sustituidas(lectura, hondura)


class _Lectura:
    """Lo que `_recorre` va encontrando en un texto."""

    def __init__(self, sobra=None):
        self.en_sustitucion = sobra is not None  # si es lo de dentro de un `$(…)`
        self.halladas = []  # lo que el shell sustituye
        self.documentos = []  # (lo que hay delante en su línea, si la marca lleva comillas, el cuerpo, lo de detrás)
        self.pendientes = []  # los que ya se han abierto y empiezan en la línea siguiente
        self.sobra = [] if sobra is None else sobra  # de dónde a dónde va lo que no son órdenes de este texto
        self.hasta = 0  # hasta dónde se ha seguido sin perderse


def _recorre(texto, i, fin, lectura, literal=False, aritmetica=False):
    """Desde `i` hasta pasar `fin`, apunta en `lectura` lo que el shell sustituye, los documentos, y lo que sobra: los
    documentos, los comentarios y las barras que unen dos líneas. `ValueError` si algo no se cierra.

    `literal`: dentro de comillas dobles o de un documento, donde una comilla simple y un `#` son texto.
    `aritmetica`: dentro de `((…))`, donde `<<` no abre un documento."""
    empieza = True  # si aquí empieza una palabra: solo entonces un `#` abre un comentario
    while i < len(texto):
        if not literal and fin != "}":
            lectura.hasta = i
        if texto[i] == fin:
            return i + 1
        empezaba, empieza = empieza, False
        if texto[i] == "\\":
            if texto.startswith("\n", i + 1):  # une las dos líneas, como si no estuviera
                lectura.sobra.append((i, i + 2))
                empieza = empezaba
            i += 2
        elif texto[i] == "`":
            hallado = _INVERTIDAS.match(texto, i)
            if not hallado:
                raise ValueError("comilla invertida sin cerrar")
            dentro = _sin_una_barra(hallado[1])
            lectura.halladas.append(dentro.replace('\\"', '"') if literal else dentro)
            lectura.sobra += [(i + 1 + desde, i + 1 + hasta) for desde, hasta in _leer(hallado[1]).sobra]
            i = hallado.end()
        elif texto.startswith("$(", i):  # lo de dentro lo mira `ordenes`, con lo que anide: aquí, solo lo que sobra
            cierre = _recorre(texto, i + 2, ")", _Lectura(lectura.sobra), aritmetica=texto.startswith("(", i + 2))
            lectura.halladas.append(texto[i + 2 : cierre - 1])
            i = cierre
        elif texto.startswith("${", i):
            i = _recorre(texto, i + 2, "}", lectura, literal)
        elif literal:
            i += 1
        elif texto[i] == '"':
            i = _recorre(texto, i + 1, '"', lectura, True)
        elif texto[i] == "(" and (fin == ")" or empezaba and texto.startswith("((", i)):
            i = _recorre(texto, i + 1, ")", lectura, aritmetica=aritmetica or empezaba and texto.startswith("((", i))
            empieza = True
        elif hallado := _COMILLAS_SIMPLES.match(texto, i):
            i = hallado.end()
        elif texto[i] == "#" and empezaba and fin != "}":
            desde, i = i, (texto.find("\n", i) + 1 or len(texto) + 1) - 1  # hasta el salto de línea, sin él
            lectura.sobra.append((desde, i))
        elif texto[i] == "'":
            raise ValueError("comilla simple sin cerrar")
        elif texto.startswith("<<<", i):
            i += 3
        elif fin != "}" and not aritmetica and (hallado := _MARCA.match(texto, i)):
            antes = texto[:i].rsplit("\n", 1)[-1]
            con_comillas = bool(re.search(r"[\\'\"]", hallado[2]))
            marca = re.sub(r"\\(.)|['\"]", r"\1", hallado[2])
            lectura.pendientes.append((antes, con_comillas, marca, bool(hallado[1]), i))
            lectura.sobra.append(hallado.span())
            i = hallado.end()
        elif texto[i] == "\n" and fin != "}" and lectura.pendientes:
            i, empieza = _pasa_documentos(texto, i + 1, lectura), True
        else:
            empieza = texto[i] in " \t\r\n;&|()"
            i += 1
    if fin:
        raise ValueError(f"falta {fin}")
    lectura.hasta = i
    return i


def _pasa_documentos(texto, i, lectura):
    """Desde `i`, donde empieza una línea, hasta después de los documentos pendientes. Uno sin cerrar no se salta: ante la
    duda, sus líneas se miran como órdenes."""
    for antes, con_comillas, marca, con_tabuladores, donde in lectura.pendientes:
        renglon, unida = i, False
        while renglon < len(texto):
            fin = (texto.find("\n", renglon) + 1 or len(texto) + 1) - 1
            linea = texto[renglon:fin].lstrip("\t") if con_tabuladores else texto[renglon:fin]
            if not unida and (linea == marca or lectura.en_sustitucion and linea.startswith(marca) and ")" in linea[len(marca) :]):
                despues = min(fin + 1, len(texto)) if linea == marca else fin - len(linea) + len(marca)  # `$(… FIN)`
                lectura.documentos.append((antes, con_comillas, texto[i:renglon], donde))
                lectura.sobra.append((i, despues))
                i = despues
                break
            unida = not con_comillas and (len(linea) - len(linea.rstrip("\\"))) % 2 == 1  # una barra al final la une
            renglon = fin + 1
    lectura.pendientes = []
    return i


def _leer(texto, documento=False):
    """La `_Lectura` de un texto entero, con `limpio`: sin documentos ni comentarios, que `shlex` emparejaría sus
    comillas, y con las líneas partidas ya unidas."""
    lectura, entero = _Lectura(), True
    try:
        _recorre(texto, 0, None, lectura, documento)
    except (ValueError, RecursionError):  # lo de antes de perderse vale; de ahí en adelante, a ciegas
        entero = False
        lectura.sobra = [(desde, hasta) for desde, hasta in lectura.sobra if desde < lectura.hasta]
        for hallado in [] if documento else _DOCUMENTO.finditer(texto, lectura.hasta):
            antes = texto[: hallado.start()].rsplit("\n", 1)[-1]
            lectura.documentos.append((antes, bool(hallado[1]), hallado[4], hallado.start()))
            lectura.sobra += [(hallado.start(), hallado.start(3)), (hallado.start(4), hallado.end())]
    limpio, detras = texto, {donde: "" for *_, donde in lectura.documentos}
    for desde, hasta in reversed(lectura.sobra):
        limpio = limpio[:desde] + limpio[hasta:]
        if desde in detras:
            detras[desde] = limpio[desde:]
    lectura.documentos = [(*documento, detras[donde]) for *documento, donde in lectura.documentos]
    if not entero:  # ante la duda se mira todo, como si ninguna comilla lo hiciera texto
        lectura.halladas += [h[1] or _sin_una_barra(h[2] or "") for h in _SUSTITUCION.finditer(limpio)]
        limpio = limpio.replace("\\\n", " ")
    lectura.limpio = limpio
    return lectura


def _sustituidas(lectura, hondura):
    halladas = []
    for linea in lectura.halladas:
        halladas += ordenes(linea, hondura + 1)
        if linea.startswith("("):  # `$((…))`: en la aritmética, las comillas simples no hacen texto lo de dentro
            halladas += _sustituidas(_leer(linea, documento=True), hondura + 1)
    return halladas


def _de_otro_shell(parte, hondura):
    r"""Las órdenes de lo que se da a `bash -c` o a `eval`.

    `shlex` deja sin quitar la barra de `` \` `` y la de `\$`. Entre comillas dobles se quita y entre simples se queda, y
    no se sabe cuáles eran: ante la duda, se mira de las dos maneras."""
    halladas = ordenes(parte, hondura + 1)
    sin_barras = re.sub(r"\\([`$])", r"\1", parte)
    return halladas if sin_barras == parte else halladas + ordenes(sin_barras, hondura + 1)


def _simple(trozos, hondura):
    partes, salidas, pendiente = [], [], None
    for trozo in trozos:
        if pendiente is not None:
            if ">" in pendiente:
                salidas.append(trozo)
            pendiente = None
        elif trozo and set(trozo) <= set("<>&|") and set(trozo) & set("<>"):
            pendiente = trozo
        else:
            partes.append(trozo)
    asignaciones = []
    while partes:
        if _ASIGNACION.match(partes[0]):
            asignaciones.append(partes.pop(0))
        elif os.path.basename(partes[0]) in _PREVIAS:
            previa = os.path.basename(partes.pop(0))
            while partes and partes[0].startswith("-"):
                if partes.pop(0) in ("-u", "-g", "-C") and previa in ("env", "sudo"):
                    del partes[:1]
        elif os.path.basename(partes[0]) in ("timeout", "xargs", "nice"):
            partes.pop(0)
            while partes and (partes[0].startswith("-") or re.fullmatch(r"[\d.]+[smhd]?|\{\}", partes[0])):
                partes.pop(0)
        else:
            break
    orden = Orden(partes, asignaciones, salidas)
    dentro = []
    if orden.programa in _SHELLS:
        for indice, parte in enumerate(orden.partes[1:], 1):
            if re.fullmatch(r"-\w*c", parte) and indice + 1 < len(orden.partes):
                dentro = _de_otro_shell(orden.partes[indice + 1], hondura)
                break
    elif orden.programa == "eval":
        dentro = _de_otro_shell(" ".join(orden.partes[1:]), hondura)
    return [orden, *dentro]


def escritos(orden):
    """Los ficheros en los que escribe una orden, hasta donde se ve por su forma."""
    rutas = list(orden.salidas)
    sueltas = [p for p in orden.partes[1:] if not p.startswith("-")]
    if orden.programa == "tee":
        rutas += sueltas
    elif orden.programa in ("sed", "perl") and any(re.match(r"-\w*i|--in-place", p) for p in orden.partes[1:]):
        rutas += sueltas
    elif orden.programa in ("cp", "mv", "install", "ln") and sueltas:
        rutas.append(sueltas[-1])
    return rutas


# ---------------------------------------------------------------- comprobaciones que no caben en un patrón

_REGENERABLES = {"node_modules", "__pycache__", "target", "dist", "build", ".pytest_cache", ".angular", ".venv", "venv"}


def _ejecutar(orden, carpeta):
    return subprocess.run(orden, cwd=carpeta, capture_output=True, text=True, errors="replace", timeout=ESPERA, stdin=subprocess.DEVNULL)


def worktree_con_ignorados(orden, carpeta):
    """`git worktree remove` borra sin avisar lo que git ignora; lo que se vuelve a generar no cuenta."""
    base = orden.carpeta(carpeta)
    for ruta in (p for p in orden.partes[3:] if not p.startswith("-")):
        ruta = os.path.join(base, os.path.expanduser(ruta))
        if not os.path.isdir(ruta):
            continue
        estado = _ejecutar(["git", "-C", ruta, "status", "--ignored", "--porcelain", "-z"], base)
        if estado.returncode != 0:
            return True
        for linea in estado.stdout.split("\0"):
            partes = linea[3:].rstrip("/").split("/")
            if linea.startswith("!!") and not set(partes) & _REGENERABLES and not linea.endswith(".pyc"):
                return True
    return False


def npx_sin_dependencia(orden, carpeta):
    """Si lo que pide `npx` no está instalado en el proyecto ni en su `package.json`."""
    pedidos = [p for p in orden.partes[1:] if not p.startswith("-") and p != "exec"]
    if not pedidos:
        return False
    nombre = re.sub(r"(?<=.)@.*", "", pedidos[0])
    aqui = Path(carpeta).resolve()
    for lugar in (aqui, *aqui.parents):
        if (lugar / "node_modules" / ".bin" / nombre).exists():
            return False
        try:
            datos = json.loads((lugar / "package.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if any(nombre in (datos.get(clave) or {}) for clave in ("dependencies", "devDependencies")):
            return False
    return True


def rama_ya_fusionada(orden, carpeta):
    """Si se sube a la rama de una PR que ya se fusionó. Sin GitHub no hay PR; si `gh` no contesta, no se sabe."""
    base = orden.carpeta(carpeta)
    remoto = _ejecutar(["git", "remote", "get-url", "origin"], base)
    rama = _ejecutar(["git", "branch", "--show-current"], base).stdout.strip()
    if remoto.returncode != 0 or "github.com" not in remoto.stdout or not rama:
        return False
    estado = _ejecutar(["gh", "pr", "view", rama, "--json", "state", "--jq", ".state"], base)
    if estado.returncode != 0:
        return "no pull requests found" not in estado.stderr
    return estado.stdout.strip() == "MERGED"


COMPROBACIONES = {f.__name__: f for f in (worktree_con_ignorados, npx_sin_dependencia, rama_ya_fusionada)}


# ---------------------------------------------------------------- las reglas

class Regla:
    def __init__(self, skill, datos):
        if not isinstance(datos, dict) or set(datos) - CLAVES:
            raise ReglaRota(f"clave desconocida {sorted(set(datos) - CLAVES) if isinstance(datos, dict) else datos!r}")
        self.skill, self.id = skill, datos.get("id")
        if not (isinstance(self.id, str) and re.fullmatch(r"[a-z0-9-]+", self.id)):
            raise ReglaRota(f"id no válido: {self.id!r}")
        self.tipo, self.motivo = datos.get("tipo"), datos.get("motivo")
        if self.tipo not in ("orden", "contenido"):
            raise ReglaRota(f"{self.id}: el tipo es «orden» o «contenido»")
        if not (isinstance(self.motivo, str) and self.motivo):
            raise ReglaRota(f"{self.id}: falta el motivo")
        try:
            self.patron = re.compile(datos["patron"])
        except (KeyError, TypeError, re.error) as error:
            raise ReglaRota(f"{self.id}: patrón no válido ({error})") from error
        self.comprobacion = datos.get("comprobacion")
        if self.comprobacion is not None and (self.tipo != "orden" or self.comprobacion not in COMPROBACIONES):
            raise ReglaRota(f"{self.id}: comprobación desconocida {self.comprobacion!r}")
        self.ficheros = _textos(datos.get("ficheros", []), f"{self.id}: ficheros")
        if (self.tipo == "contenido") != bool(self.ficheros):
            raise ReglaRota(f"{self.id}: «ficheros» va en las de contenido, y solo en ellas")
        salta, no_salta = (_textos(datos.get(c, []), f"{self.id}: {c}") for c in ("salta", "no_salta"))
        if not salta or not no_salta:
            raise ReglaRota(f"{self.id}: necesita un caso en «salta» y otro en «no_salta»")
        for caso in salta:
            if not self.casa(caso):
                raise ReglaRota(f"{self.id}: tendría que saltar con «{caso}»")
        for caso in no_salta:
            if self.casa(caso):
                raise ReglaRota(f"{self.id}: no tendría que saltar con «{caso}»")

    def casa(self, texto):
        """Si el patrón casa. La comprobación, si la hay, va aparte: necesita un proyecto de verdad."""
        if self.tipo == "orden":
            return any(self.patron.search(orden.texto) for orden in ordenes(texto))
        return any(self.patron.search(linea) for linea in texto.splitlines())


def _textos(valor, donde):
    if not isinstance(valor, list) or not all(isinstance(v, str) and v for v in valor):
        raise ReglaRota(f"{donde}: tiene que ser una lista de textos")
    return valor


class Reglas:
    def __init__(self, lecturas, reglas):
        self.lecturas = lecturas  # skill → patrones de fichero
        self.de_orden = [r for r in reglas if r.tipo == "orden"]
        self.de_contenido = [r for r in reglas if r.tipo == "contenido"]


def cargar(skills):
    """Las reglas de todas las skills. Una mal escrita las para todas: se arregla, no se ignora."""
    lecturas, reglas, vistos = {}, [], set()
    if not Path(skills).is_dir():
        raise ReglaRota(f"{skills}: no existe")
    for ruta in sorted(Path(skills).glob("*/reglas.json")):
        skill = ruta.parent.name
        try:
            datos = json.loads(ruta.read_text(encoding="utf-8"))
            if not isinstance(datos, dict) or set(datos) - {"lectura", "reglas"} or not isinstance(datos.get("reglas", []), list):
                raise ReglaRota("solo admite «lectura» y «reglas»")
            if datos.get("lectura"):
                lecturas[skill] = _textos(datos["lectura"], "lectura")
            for cruda in datos.get("reglas", []):
                regla = Regla(skill, cruda)
                if regla.id in vistos:
                    raise ReglaRota(f"{regla.id}: ese id ya lo usa otra regla")
                vistos.add(regla.id)
                reglas.append(regla)
        except (OSError, ValueError, ReglaRota) as error:
            raise ReglaRota(f"{ruta}: {error}") from error
    return Reglas(lecturas, reglas)


def es_de(fichero, patrones):
    """`*.java` mira el nombre; un patrón con «/», el final de la ruta."""
    fichero = str(fichero).replace(os.sep, "/")
    return any(
        fnmatch.fnmatchcase(fichero, p) or fnmatch.fnmatchcase(fichero, f"*/{p}") if "/" in p
        else fnmatch.fnmatchcase(fichero.rsplit("/", 1)[-1], p)
        for p in patrones
    )


# ---------------------------------------------------------------- lo que se recuerda

class Memoria:
    """Qué skills ha leído cada sesión y qué excepciones ha dado la persona."""

    def __init__(self, carpeta):
        self.leidas, self.permisos = Path(carpeta) / "leidas", Path(carpeta) / "permisos"

    def _de(self, sesion):
        return self.leidas / hashlib.sha256(str(sesion).encode()).hexdigest()[:32]

    def apuntar(self, sesion, quien, skill):
        self.leidas.mkdir(parents=True, exist_ok=True)
        with open(self._de(sesion), "a", encoding="utf-8") as fichero:
            fichero.write(json.dumps([quien, skill]) + "\n")

    def olvidar(self, sesion):
        """Al compactar, la conversación principal pierde lo que leyó: vuelve a empezar."""
        self._de(sesion).unlink(missing_ok=True)

    def leida(self, sesion, quien, skill):
        try:
            lineas = self._de(sesion).read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return False
        return [quien, skill] in [json.loads(linea) for linea in lineas]

    def limpiar(self, ahora):
        for fichero in self.leidas.glob("*") if self.leidas.is_dir() else ():
            if ahora - fichero.stat().st_mtime > CADUCIDAD:
                fichero.unlink(missing_ok=True)

    def permitir(self, regla):
        self.permisos.mkdir(parents=True, exist_ok=True)
        for donde in ("claude", "git"):
            (self.permisos / f"{regla}.{donde}").touch()

    def gastar(self, regla, donde):
        """Si había una excepción sin usar. Se gasta al mirarla."""
        try:
            (self.permisos / f"{regla}.{donde}").unlink()
        except FileNotFoundError:
            return False
        return True


# ---------------------------------------------------------------- la puerta local de fusión

PUERTA = "hook.managents-puerta"  # su sección en la configuración de git del proyecto
DE_LA_PUERTA = ("puerta-fusion", "puerta-subida")  # para dar excepciones, como a una regla
_BUENAS = {"SUCCESS", "NEUTRAL", "SKIPPED"}
_REPO_EN_URL = re.compile(r"github\.com[^:/]*[:/]+(?:\d+/)?([\w.-]+/[\w.-]+)")
# Opciones de `gh pr merge` y de `gh api` que llevan un valor detrás.
_CON_VALOR = {
    "-A", "--author-email", "-b", "--body", "-F", "--body-file", "-t", "--subject", "--match-head-commit", "-R", "--repo",
    "-X", "--method", "-f", "--raw-field", "--field", "-H", "--header", "--input", "-q", "--jq", "--template", "--cache", "--hostname", "-p", "--preview",
}
_MUTACIONES = re.compile(r"mergePullRequest|mergeBranch|enablePullRequestAutoMerge|createCommitOnBranch|updateRefs?\b")
_DE_GITHUB = re.compile(r"(?i)^mcp__.*github.*__(merge_pull_request|enable_pr_auto_merge|push_files|create_or_update_file|delete_file)$")


class SinPuerta(Exception):
    """La puerta está puesta en git y falta su fichero: no se sabe qué exige."""


def repo_de(texto):
    """`dueño/repo` de una dirección de GitHub o de lo que admite `gh -R`, en minúsculas; None si no lo es."""
    hallado = _REPO_EN_URL.search(texto)
    if not hallado and not re.fullmatch(r"([\w.-]+/)?[\w.-]+/[\w.-]+", texto):
        return None
    return (hallado[1] if hallado else "/".join(texto.split("/")[-2:])).lower().removesuffix(".git")


class Puerta:
    """Qué se exige para fusionar en un repo, y qué commits han pasado aquí sus pruebas.

    La persona dice qué vale: `ci`, los flujos de GitHub Actions, u `ordenes`, las que se ejecutan aquí. No
    se adivina: un verde puede ser de un revisor que no prueba nada."""

    def __init__(self, propia, repo):
        self.repo = repo.lower()
        base = Path(propia) / "puertas"
        self.fichero = base / f"{self.repo.replace('/', '--')}.json"
        self.pases = base / f"{self.repo.replace('/', '--')}.pases"
        try:
            self.datos = json.loads(self.fichero.read_text(encoding="utf-8"))
        except FileNotFoundError:
            self.datos = {}

    principal = property(lambda self: self.datos["principal"])
    activa = property(lambda self: bool(self.datos.get("activa")))
    ci = property(lambda self: self.datos.get("ci") or [])
    ordenes = property(lambda self: self.datos.get("ordenes") or [])

    def guardar(self, **cambios):
        self.datos = {**self.datos, "repo": self.repo, **cambios}
        self.fichero.parent.mkdir(parents=True, exist_ok=True)
        temporal = self.fichero.with_name(f".{self.fichero.name}.tmp")
        temporal.write_text(json.dumps(self.datos, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temporal, self.fichero)

    def apuntar(self, commit, orden):
        """Una línea por orden que pasa: dos pases a la vez no se pisan."""
        with open(self.pases, "a", encoding="utf-8") as fichero:
            fichero.write(json.dumps([commit, orden], ensure_ascii=False) + "\n")

    def faltan(self, commit):
        """Las órdenes de prueba que no constan en verde sobre ese commit."""
        try:
            lineas = self.pases.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            lineas = []
        pasadas = [json.loads(linea) for linea in lineas]
        return [orden for orden in self.ordenes if [commit, orden] not in pasadas]


def puerta_de_carpeta(propia, carpeta):
    """La puerta del repo de esa carpeta, también desde un worktree; None si no la tiene puesta."""
    if not os.path.isdir(carpeta):
        return None
    puesta = _ejecutar(["git", "config", "--get", f"{PUERTA}.command"], carpeta).stdout.split()
    if not puesta:
        return None
    puerta = Puerta(propia, puesta[-1])
    if not puerta.activa:
        raise SinPuerta(str(puerta.fichero))
    return puerta


def puerta_de_repo(propia, repo):
    puerta = Puerta(propia, repo)
    return puerta if puerta.activa else None


def estado_del_flujo(flujo, comprobaciones):
    """None si ese flujo está en verde; si no, (clave del mensaje, comprobaciones que lo impiden)."""
    suyas = [c for c in comprobaciones if c.get("workflowName") == flujo]
    if not suyas:
        return "ci_nada", []
    malas = [str(c.get("name")) for c in suyas if c.get("conclusion") not in _BUENAS]  # sin acabar no trae conclusión
    if malas:
        return "ci_mal", malas
    return None if any(c["conclusion"] == "SUCCESS" for c in suyas) else ("ci_saltada", [])


def _de_gh(orden):
    """(palabras sueltas, opciones → valor) de una orden de `gh`."""
    palabras, opciones, partes = [], {}, [*orden.globales, *orden.partes[1:]]
    while partes:
        parte = partes.pop(0)
        if not parte.startswith("-") or parte == "-":
            palabras.append(parte)
        elif parte.startswith("--") and "=" in parte:
            clave, _, valor = parte.partition("=")
            opciones[clave] = valor
        elif parte in _CON_VALOR:
            opciones[parte] = partes.pop(0) if partes else ""
        elif not parte.startswith("--") and parte[:2] in _CON_VALOR:
            opciones[parte[:2]] = parte[2:].removeprefix("=")  # `-XPUT`
        else:
            opciones[parte] = ""
    return palabras, opciones


# ---------------------------------------------------------------- Claude Code

_LECTORES = {"cat", "head", "tail", "less", "more", "grep", "rg", "ls", "wc", "stat", "file", "diff", "cmp", "jq", "find", "sha256sum", "echo", "test", "["}
_DE_LEER = {"Read", "Grep", "Glob", "LS", "LSP", "NotebookRead"}  # herramientas que traen una ruta y no la cambian
_CONFIG_DE_GANCHOS = re.compile(r"(?i)^(hook\.|core\.hookspath)")


def _sin_verificar(orden):
    if orden.programa != "git" or len(orden.partes) < 2:
        return False
    subcomando, opciones = orden.partes[1], orden.partes[2:]
    if "--" in opciones:
        opciones = opciones[: opciones.index("--")]
    if any(len(o) >= len("--no-v") and "--no-verify".startswith(o) for o in opciones):
        return True
    if subcomando != "commit":
        return False  # en `git push`, `-n` es otra cosa
    salta = False
    for opcion in opciones:
        if salta:
            salta = False
        elif re.fullmatch(r"-[A-Za-z].*", opcion):
            for indice, letra in enumerate(opcion[1:], 1):
                if letra == "n":
                    return True
                if letra in "mFCct":  # lo que sigue es su valor
                    salta = indice == len(opcion) - 1
                    break
                if letra in "Su":
                    break
        elif opcion in ("--message", "--file", "--author", "--date", "--template", "--trailer"):
            salta = True
    return False


def _toca_ganchos(orden):
    if any(re.match(r"GIT_CONFIG", a) for a in orden.asignaciones):
        return True
    if orden.programa == "export":
        return any(p.startswith("GIT_CONFIG") for p in orden.partes[1:])
    if orden.programa != "git":
        return False
    if any(_CONFIG_DE_GANCHOS.match(re.sub(r"^(-c|--config-env=)", "", g)) for g in orden.globales):
        return True
    if orden.partes[1:2] != ["config"]:
        return False
    resto = [p for p in orden.partes[2:] if p not in ("--local", "--global", "--system", "--worktree")]
    if any(p in ("--get", "--get-all", "--get-regexp", "--list", "-l", "get", "list") for p in resto):
        return False
    if "-e" in resto or "--edit" in resto or "edit" in resto:
        return True
    de_ganchos = [i for i, p in enumerate(resto) if _CONFIG_DE_GANCHOS.match(p)]
    # `git config hook.x.command`, sin nada detrás, solo lo enseña.
    return bool(de_ganchos) and not (len(resto) == 1)


class Guardian:
    def __init__(self, reglas, memoria, skills, propia, modo, idioma="es"):
        self.reglas, self.memoria, self.skills = reglas, memoria, Path(skills)
        self.propia = Path(propia)  # la carpeta de este guion y su memoria
        self.modo = modo
        self.textos = MENSAJES.get(idioma, MENSAJES["es"])

    def _di(self, clave, **huecos):
        return self.textos[clave].format(**huecos)

    def de_regla(self, regla, donde=""):
        texto = self._di("regla", id=regla.id, skill=regla.skill, motivo=regla.motivo)
        return f"{texto}{donde}\n{self._di('excepcion', id=regla.id)}"

    def es_control(self, ruta, carpeta):
        """Si ese fichero es de los que hacen que las reglas se cumplan."""
        ruta = os.path.expanduser(str(ruta))
        reales = {os.path.normpath(os.path.join(carpeta, ruta)), os.path.realpath(os.path.join(carpeta, ruta))}
        return any(
            real.endswith(("/.claude/settings.json", "/.claude/settings.local.json", "/.git/config", "/.gitconfig", "/git/config"))
            or os.path.basename(real) == "reglas.json" and real.startswith((f"{self.skills}/", f"{os.path.realpath(self.skills)}/"))
            or real == str(self.propia) or real.startswith(f"{self.propia}/")
            for real in reales
        )

    # `antes` y cada `_mirar…` devuelven (decisión, motivo), o None si no tienen nada que decir.

    def antes(self, aviso):
        entrada = aviso.get("tool_input")
        entrada = entrada if isinstance(entrada, dict) else {}
        carpeta = aviso.get("cwd") or os.getcwd()
        if _DE_GITHUB.match(str(aviso.get("tool_name"))):
            return self._mirar_herramienta_de_github(entrada, aviso["tool_name"])
        if isinstance(entrada.get("command"), str):
            return self._mirar_orden(entrada["command"], carpeta, aviso)
        ruta = entrada.get("file_path") or entrada.get("notebook_path")
        if not ruta or aviso.get("tool_name") in _DE_LEER:
            return None
        return self._mirar_escritura(ruta, carpeta, aviso) or self._mirar_contenido(ruta, carpeta, entrada)

    def _mirar_escritura(self, ruta, carpeta, aviso):
        if self.es_control(ruta, carpeta):
            return ("ask" if self.modo == "claude" else "deny"), self._di("controles", fichero=ruta)
        for skill, patrones in self.reglas.lecturas.items():
            quien = aviso.get("agent_id") or ""
            if es_de(ruta, patrones) and not self.memoria.leida(aviso.get("session_id"), quien, skill):
                return "deny", self._di("lectura", fichero=ruta, skill=skill, ruta=self.skills / skill / "SKILL.md")
        return None

    def _mirar_contenido(self, ruta, carpeta, entrada):
        reglas = [r for r in self.reglas.de_contenido if es_de(ruta, r.ficheros)]
        if not reglas:
            return None
        if isinstance(entrada.get("content"), str):
            try:
                antes = Path(carpeta, ruta).read_text(encoding="utf-8", errors="replace")
            except OSError:
                antes = ""
            nuevas = entrada["content"]
        else:
            antes = str(entrada.get("old_string") or "")
            nuevas = str(entrada.get("new_string") or entrada.get("new_source") or "")
        habia = set(antes.splitlines())
        return self._contenido([linea for linea in nuevas.splitlines() if linea not in habia], reglas)

    def _contenido(self, lineas, reglas):
        for regla in reglas:
            if any(regla.patron.search(linea) for linea in lineas) and not self.memoria.gastar(regla.id, "claude"):
                return "deny", self.de_regla(regla)
        return None

    def _mirar_orden(self, linea, carpeta, aviso):
        preguntar, aqui = None, carpeta
        for orden in ordenes(linea):
            if orden.programa == "cd" and len(orden.partes) > 1:
                aqui = os.path.join(aqui, os.path.expanduser(orden.partes[-1]))
            if orden.programa == "managents" and orden.partes[1:2] in (["reglas"], ["rules"]) and orden.partes[2:3] not in (["estado"], ["probar"]):
                return "deny", self._di("mando")
            if _sin_verificar(orden):
                return "deny", self._di("sin_verificar")
            if _toca_ganchos(orden):
                return "deny", self._di("ganchos")
            for ruta in escritos(orden):
                decision = self._mirar_escritura(ruta, carpeta, aviso)
                if decision and decision[0] == "deny":
                    return decision
                preguntar = preguntar or decision
            if orden.programa not in _LECTORES and orden.programa != "git":
                for parte in orden.partes[1:]:
                    if "/" in parte and self.es_control(parte, carpeta):
                        preguntar = preguntar or (("ask" if self.modo == "claude" else "deny"), self._di("controles", fichero=parte))
            for regla in self.reglas.de_orden:
                if not regla.patron.search(orden.texto):
                    continue
                if regla.comprobacion and not COMPROBACIONES[regla.comprobacion](orden, carpeta):
                    continue
                if not self.memoria.gastar(regla.id, "claude"):
                    return "deny", self.de_regla(regla)
            if orden.programa == "gh":
                decision = self._mirar_gh(orden, aqui)
                if decision:
                    return decision
        return preguntar

    # ------------------------------------------------------------ la puerta local de fusión

    def _mirar_gh(self, orden, carpeta):
        palabras, opciones = _de_gh(orden)
        fusiona = palabras[:2] == ["pr", "merge"] and not {"--help", "-h", "--disable-auto"} & set(opciones)
        if not fusiona and palabras[:1] != ["api"]:
            return None
        dicho = [opciones.get("-R") or opciones.get("--repo"), *palabras[1:]]
        dicho += [a.split("=", 1)[1] for a in orden.asignaciones if a.startswith("GH_REPO=")]
        if fusiona:
            repo = next((repo_de(d) for d in dicho if d and ("github.com" in d or d not in palabras)), None)
        else:
            en_ruta = re.search(r"(?:^|/)repos/([\w.-]+/[\w.-]+)", " ".join(palabras[1:]))
            repo = en_ruta[1] if en_ruta else None
        try:
            puerta = puerta_de_repo(self.propia, repo) if repo else puerta_de_carpeta(self.propia, carpeta)
        except SinPuerta as error:
            return "deny", self._di("sin_puerta", ruta=error)
        if puerta is None:
            return None
        if fusiona:
            motivo = self._no_se_fusiona(puerta, palabras[2:3], opciones, orden, carpeta)
            if motivo and self.memoria.gastar("puerta-fusion", "claude"):
                return None
            return motivo and ("deny", f"{self._di('fusion', repo=puerta.repo, motivo=motivo)}\n{self._di('excepcion', id='puerta-fusion')}")
        return self._otra_via(puerta) if self._escribe_en_la_principal(palabras, opciones, orden, puerta) else None

    def _no_se_fusiona(self, puerta, pr, opciones, orden, carpeta):
        """Por qué no se puede fusionar esa PR, o None si las pruebas de su commit constan en verde."""
        if not puerta.ci and not puerta.ordenes:
            return self._di("fusion_sin_pruebas")
        consulta = _ejecutar(["gh", "pr", "view", *pr, "-R", puerta.repo, "--json", "headRefOid,statusCheckRollup"], carpeta) if pr else (
            _ejecutar(["gh", "pr", "view", "--json", "headRefOid,statusCheckRollup"], carpeta))
        if consulta.returncode != 0:
            return self._di("fusion_sin_pr", error=consulta.stderr.strip()[:200])
        datos = json.loads(consulta.stdout)
        commit = datos["headRefOid"]
        if opciones.get("--match-head-commit") != commit:
            return self._di("fusion_sin_commit", sha=commit)
        dicho = [self._di("fusion_sin_verde", sha=commit[:8])]
        estados = {flujo: estado_del_flujo(flujo, datos.get("statusCheckRollup") or []) for flujo in puerta.ci}
        if puerta.ci and not any(estados.values()):
            return None
        for flujo, estado in estados.items():
            if estado:
                dicho.append(self._di("fusion_ci", flujo=flujo, estado=self._di(estado[0], cuales=", ".join(estado[1][:5]))))
        if puerta.ordenes:
            faltan = puerta.faltan(commit)
            if not faltan:
                return None
            dicho.append(self._di("fusion_local", faltan=len(faltan), total=len(puerta.ordenes)))
        return " ".join(dicho)

    @staticmethod
    def _escribe_en_la_principal(palabras, opciones, orden, puerta):
        """Si una llamada a la API fusiona o mueve la rama principal sin pasar por `gh pr merge`."""
        if palabras[1:2] == ["graphql"]:
            return bool(_MUTACIONES.search(orden.texto))
        metodo = (opciones.get("-X") or opciones.get("--method") or "").upper()
        con_datos = {"-f", "-F", "--field", "--raw-field", "--input"} & set(opciones)
        if metodo == "GET" or not metodo and not con_datos:
            return False
        principal = re.escape(puerta.principal)
        return bool(re.search(rf"/pulls/\d+/merge$|/merges$|/git/refs/heads/{principal}$|/contents/|/merge-upstream$", " ".join(palabras[1:2]).split("?")[0]))

    def _otra_via(self, puerta):
        return "deny", self._di("fusion", repo=puerta.repo, motivo=self._di("fusion_otra_via"))

    def _mirar_herramienta_de_github(self, entrada, herramienta):
        """Un servidor MCP de GitHub fusiona y sube sin pasar por la terminal."""
        puerta = puerta_de_repo(self.propia, f"{entrada.get('owner')}/{entrada.get('repo')}")
        if puerta is None or "merge" not in herramienta.lower() and entrada.get("branch") not in (None, "", puerta.principal):
            return None
        return self._otra_via(puerta)

    def subida(self, lineas, carpeta):
        """Lo que se sube directamente a la rama principal. Estrenarla en un remoto vacío sí se puede."""
        try:
            puerta = puerta_de_carpeta(self.propia, carpeta)
        except SinPuerta as error:
            return [self._di("sin_puerta", ruta=error)]
        if puerta is None:
            return []
        for linea in lineas:
            _, _, remota, habia = linea.rsplit(maxsplit=3)
            if remota == f"refs/heads/{puerta.principal}" and habia.strip("0") and not self.memoria.gastar("puerta-subida", "git"):
                return [f"{self._di('subida', principal=puerta.principal)}\n{self._di('excepcion', id='puerta-subida')}"]
        return []

    def despues(self, aviso):
        """Apunta la skill que se acaba de cargar, o su fichero si se ha leído entero."""
        entrada = aviso.get("tool_input") or {}
        skill = None
        if aviso.get("tool_name") == "Skill":
            skill = entrada.get("skill")
        elif aviso.get("tool_name") == "Read" and not entrada.get("offset") and not entrada.get("limit"):
            ruta = Path(os.path.realpath(str(entrada.get("file_path"))))
            if ruta.name == "SKILL.md" and ruta.parent.parent == Path(os.path.realpath(self.skills)):
                skill = ruta.parent.name
        if skill:
            self.memoria.apuntar(aviso.get("session_id"), aviso.get("agent_id") or "", skill)

    # ------------------------------------------------------------ git

    def transaccion(self, lineas, carpeta):
        """Lo que incumplen los commits nuevos que una rama está a punto de estrenar."""
        if not self.reglas.de_contenido:
            return []
        faltas, vistos = [], set()
        for linea in lineas:
            _, nuevo, ref = linea.split(maxsplit=2)
            if not ref.startswith("refs/heads/") or not nuevo.strip("0") or nuevo.startswith("ref:"):
                continue
            # Sin `--all`: incluiría HEAD, y un commit hecho sin rama se colaría al ponérsela después.
            nuevos = _git(["rev-list", nuevo, "--not", "--branches", "--remotes"], carpeta).split()
            for commit in nuevos:
                if commit not in vistos:
                    vistos.add(commit)
                    faltas += self._de_commit(commit, carpeta)
        reglas = {regla.id: regla for regla, _ in faltas}
        perdonadas = {id for id in reglas if self.memoria.gastar(id, "git")}
        return [self.de_regla(regla, f"\n  {donde}") for regla, donde in faltas if regla.id not in perdonadas]

    def _de_commit(self, commit, carpeta):
        diferencia = _git(
            ["-c", "core.quotePath=false", "show", "--format=", "--unified=0", "--cc", "--no-color", "--no-ext-diff",
             "--no-textconv", "--src-prefix=a/", "--dst-prefix=b/", commit],
            carpeta,
        )
        for fichero, linea in anadidas(diferencia):
            for regla in self.reglas.de_contenido:
                if es_de(fichero, regla.ficheros) and regla.patron.search(linea):
                    yield regla, f"{commit[:8]} · {fichero}: {linea.strip()[:120]}"


def anadidas(diferencia):
    """(fichero, línea) de cada línea nueva de un diff de git, también del combinado de una fusión."""
    fichero, padres = None, 0  # `padres` a 0: aún en la cabecera de un fichero
    for linea in diferencia.split("\n"):
        if linea.startswith("diff "):
            fichero, padres = None, 0
        elif linea.startswith("@@"):
            padres = len(linea) - len(linea.lstrip("@")) - 1
        elif not padres:
            if linea.startswith("+++ "):
                nombre = linea[4:].rstrip("\t").strip('"')
                fichero = nombre[2:] if nombre.startswith("b/") else None
        elif fichero and linea[:padres] == "+" * padres:
            yield fichero, linea[padres:]


def _git(argumentos, carpeta):
    resultado = subprocess.run(
        ["git", *argumentos], cwd=carpeta, capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL
    )
    if resultado.returncode != 0:
        raise RuntimeError(resultado.stderr.strip() or f"git {argumentos[0]}")
    return resultado.stdout


# ---------------------------------------------------------------- entrada

def _responder(decision, motivo, salida):
    json.dump(
        {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision, "permissionDecisionReason": motivo}},
        salida, ensure_ascii=False,
    )


def _claude(aviso, ajustes, propia, modo, salida):
    memoria = Memoria(propia)
    suceso, sesion = aviso.get("hook_event_name"), aviso.get("session_id")
    if suceso == "SessionStart":
        if aviso.get("source") in ("compact", "clear"):
            memoria.olvidar(sesion)
        memoria.limpiar(time.time())
        return
    if suceso == "UserPromptExpansion":
        if aviso.get("command_name"):
            memoria.apuntar(sesion, "", aviso["command_name"])
        return
    reglas = Reglas({}, []) if suceso == "PostToolUse" else cargar(ajustes["skills"])
    guardian = Guardian(reglas, memoria, ajustes["skills"], propia, modo, ajustes.get("idioma"))
    if suceso == "PostToolUse":
        guardian.despues(aviso)
    elif suceso == "PreToolUse":
        decision = guardian.antes(aviso)
        if decision:
            _responder(*decision, salida)


def main(argumentos, entrada=None, salida=None, propia=None):
    entrada, salida = entrada or sys.stdin, salida or sys.stdout
    propia = Path(propia or Path(__file__).resolve().parent)
    modo, textos, aviso = argumentos[0], MENSAJES["es"], {}
    de_git = modo in ("git", "subida")
    if modo == "git" and argumentos[1:] != ["prepared"]:
        return 0  # es la fase en la que se rechaza; en las demás no hay nada que decidir
    try:
        if not de_git:
            aviso = json.load(entrada)
        ajustes = json.loads((propia / "ajustes.json").read_text(encoding="utf-8"))
        textos = MENSAJES.get(ajustes.get("idioma"), textos)
        if de_git:
            reglas = cargar(ajustes["skills"]) if modo == "git" else Reglas({}, [])
            guardian = Guardian(reglas, Memoria(propia), ajustes["skills"], propia, modo, ajustes.get("idioma"))
            faltas = (guardian.transaccion if modo == "git" else guardian.subida)(entrada.read().splitlines(), os.getcwd())
            if faltas:
                print("\n".join(dict.fromkeys(faltas)), file=sys.stderr)
            return 1 if faltas else 0
        _claude(aviso, ajustes, propia, modo, salida)
        return 0
    except Exception as error:
        motivo = textos["averia"].format(error=f"{type(error).__name__}: {error}")
        if not de_git and aviso.get("hook_event_name") == "PreToolUse":
            _responder("deny", motivo, salida)
            return 0
        print(motivo, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
