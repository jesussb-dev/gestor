"""El guardián: decide si una acción incumple una regla, siempre igual y sin que intervenga un modelo.

Lo ejecutan Claude Code, antes de cada herramienta, y git, antes de mover una rama. Corre suelto
(`python3 -I -S guardian.py claude|agente|git`), copiado a los datos de ManAgents junto a un `ajustes.json`
que dice dónde están las skills y qué se apunta: por eso no importa nada del paquete.

- `claude`: una sesión con una persona delante. Cambiar los propios controles se le pregunta.
- `agente`: el agente autónomo. Cambiarlos se rechaza.
- `git`: el suceso `reference-transaction`, que `--no-verify` no se salta.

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
_DOCUMENTO = re.compile(r"(?<!<)<<(?!<)-?[ \t]*(['\"]?)([A-Za-z_][\w.-]*)\1([^\n]*)\n(.*?)(?<=\n)[ \t]*\2[ \t]*(?=\n|\)|$)", re.S)
_SHELLS = {"sh", "bash", "zsh", "dash"}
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
    return list(lector)


def ordenes(linea, hondura=0):
    """Las órdenes simples de una línea, también las de `$(…)`, `bash -c` y un documento que se da a un shell."""
    if hondura > 4:
        return []
    halladas = []

    def sin_documento(hallado):
        antes = linea[: hallado.start()].rsplit("\n", 1)[-1]
        if set(re.findall(r"[\w.-]+", antes)) & _SHELLS:
            halladas.extend(ordenes(hallado[4], hondura + 1))
        return hallado[3] + "\n"

    limpia = _DOCUMENTO.sub(sin_documento, linea).replace("\\\n", " ")
    limpia = re.sub(r"(?<=\s)\d(?=[<>])", "", limpia)  # el `2` de `2>` no es un argumento
    try:
        trozos = _trozos(limpia)
    except ValueError:  # comillas sin cerrar: se mira igual, partida por los separadores
        trozos = [t for t in re.split(r"(\s+|[;&|()\n]+)", limpia.replace("'", " ").replace('"', " ")) if t.strip(" \t") or "\n" in t]

    actual = []
    for trozo in [*trozos, ";"]:
        if trozo and set(trozo) <= _SEPARADORES:
            if actual:
                halladas.extend(_simple(actual, hondura))
            actual = []
        else:
            actual.append(trozo)
    for dentro in re.findall(r"\$\(([^()]*)\)|`([^`]*)`", limpia):
        halladas.extend(ordenes(dentro[0] or dentro[1], hondura + 1))
    return halladas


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
                dentro = ordenes(orden.partes[indice + 1], hondura + 1)
                break
    elif orden.programa == "eval":
        dentro = ordenes(" ".join(orden.partes[1:]), hondura + 1)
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
        preguntar = None
        for orden in ordenes(linea):
            if orden.programa == "managents" and orden.partes[1:2] in (["reglas"], ["rules"]) and orden.partes[2:3] != ["estado"]:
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
        return preguntar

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
    if modo == "git" and argumentos[1:] != ["prepared"]:
        return 0  # es la fase en la que se rechaza; en las demás no hay nada que decidir
    try:
        if modo != "git":
            aviso = json.load(entrada)
        ajustes = json.loads((propia / "ajustes.json").read_text(encoding="utf-8"))
        textos = MENSAJES.get(ajustes.get("idioma"), textos)
        if modo == "git":
            guardian = Guardian(cargar(ajustes["skills"]), Memoria(propia), ajustes["skills"], propia, modo, ajustes.get("idioma"))
            faltas = guardian.transaccion(entrada.read().splitlines(), os.getcwd())
            if faltas:
                print("\n".join(dict.fromkeys(faltas)), file=sys.stderr)
            return 1 if faltas else 0
        _claude(aviso, ajustes, propia, modo, salida)
        return 0
    except Exception as error:
        motivo = textos["averia"].format(error=f"{type(error).__name__}: {error}")
        if modo != "git" and aviso.get("hook_event_name") == "PreToolUse":
            _responder("deny", motivo, salida)
            return 0
        print(motivo, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
