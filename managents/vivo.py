"""«En vivo»: lo que una sesión abierta en el panel está tocando, al momento.

Tres piezas:
- los ajustes de ganchos que viajan solo con esa sesión (`claude --settings`): cada herramienta
  de ficheros, cada skill y cada fin de turno dejan una línea en un fichero de avisos (gancho.py);
- `Seguimiento`, que convierte esos avisos en archivos y skills con su estado;
- `Vigia`, que relee los avisos y la transcripción de cada sesión abierta y avisa cuando cambia
  lo que se ve.
El contexto, el modelo y las skills cargadas salen de la transcripción, como en `sesiones`: los
ganchos no los traen.
"""

import json
import re
import secrets
import shlex
import sys
import threading
import time
import traceback
from pathlib import Path

from managents import sesiones
from managents.idioma import t

GANCHO = Path(__file__).with_name("gancho.py")
LINEA_DE_ESTADO = Path(__file__).with_name("linea_de_estado.py")
HERRAMIENTAS = "Read|Edit|Write|NotebookEdit|Skill"  # las únicas por las que se lanza el gancho
ACCIONES = {"Read": "leyendo", "Edit": "editando", "Write": "escribiendo", "NotebookEdit": "editando"}
MINIMO_AHORA = 1.5  # segundos que un toque sigue «ahora», aunque una lectura dure milisegundos
ARCHIVOS_A_LA_VISTA = 60
SKILLS_SIN_USAR = 3  # nombres de skills cargadas y sin usar que se enseñan
PAUSA = 0.4  # segundos entre dos vistazos del vigía
CABEZA = 1_048_576  # bytes del principio de una transcripción: ahí está la lista de skills


def ajustes(avisos, python=sys.executable, gancho=GANCHO, linea=None, cuota=None):
    """Ajustes de Claude Code con los ganchos que apuntan en `avisos`.

    Con `linea` y `cuota`, también su línea de estado, que guarda en `cuota` lo que queda de la
    cuota de la suscripción."""
    orden = shlex.join([str(python), "-I", "-S", str(gancho), str(avisos)])
    siempre = [{"hooks": [{"type": "command", "command": orden}]}]
    por_herramienta = [{"matcher": HERRAMIENTAS, "hooks": [{"type": "command", "command": orden}]}]
    resultado = {
        "hooks": {
            "SessionStart": siempre,
            "UserPromptSubmit": siempre,
            "PreToolUse": por_herramienta,
            "PostToolUse": por_herramienta,
            "PostToolUseFailure": por_herramienta,
            "Stop": siempre,
        }
    }
    if linea is not None and cuota is not None:
        comando = shlex.join([str(python), "-I", "-S", str(linea), str(cuota), t("5 h {uso} % usado")])
        resultado["statusLine"] = {"type": "command", "command": comando}
    return resultado


def fichero_de_cuota(cache):
    """Dónde deja la línea de estado de Claude Code lo último que vio de la cuota."""
    return Path(cache) / "cuota" / "claude-code.json"


def preparar(cache, python=sys.executable):
    """Escribe los ajustes de una sesión que va a abrirse. Devuelve (ajustes, avisos)."""
    carpeta = Path(cache) / "vivo"
    carpeta.mkdir(parents=True, exist_ok=True)
    clave = secrets.token_hex(8)
    avisos = carpeta / f"{clave}.jsonl"
    fichero = carpeta / f"{clave}.json"
    avisos.touch()
    fichero.write_text(
        json.dumps(ajustes(avisos, python, linea=LINEA_DE_ESTADO, cuota=fichero_de_cuota(cache))), encoding="utf-8"
    )
    return fichero, avisos


def preparar_avisos(cache):
    """El fichero de avisos de una sesión que se lanza sin ajustes de Claude Code (OpenCode)."""
    carpeta = Path(cache) / "vivo"
    carpeta.mkdir(parents=True, exist_ok=True)
    avisos = carpeta / f"{secrets.token_hex(8)}.jsonl"
    avisos.touch()
    return avisos


def nombre_de_modelo(identificador):
    """`claude-opus-5-5` → «Opus 5.5». Sin fecha ni la marca de ventana larga."""
    if not isinstance(identificador, str):
        return ""
    partes = re.sub(r"\[[^\]]*\]$", "", identificador).removeprefix("claude-").split("-")
    palabras = " ".join(parte.capitalize() for parte in partes if parte.isalpha())
    numeros = ".".join(parte for parte in partes if parte.isdigit() and len(parte) < 4)
    return " ".join(trozo for trozo in (palabras, numeros) if trozo)


def rama_de(directorio):
    """Rama de git de la carpeta, leída de `.git/HEAD`; cadena vacía si no se sabe."""
    git = Path(directorio) / ".git"
    try:
        if git.is_file():  # un worktree: `gitdir: <ruta>`
            git = Path(directorio) / git.read_text(encoding="utf-8").split(":", 1)[1].strip()
        cabeza = (git / "HEAD").read_text(encoding="utf-8").strip()
    except (OSError, IndexError, UnicodeDecodeError):
        return ""
    if cabeza.startswith("ref: "):
        return cabeza.removeprefix("ref: ").removeprefix("refs/heads/")
    return cabeza[:8]  # cabeza suelta: el principio del commit


class Seguimiento:
    """Archivos y skills que una sesión ha tocado desde que se abrió en el panel."""

    def __init__(self, raiz):
        self.raiz = Path(raiz)
        self.sesion = None  # la sesión que avisa (Claude Code u OpenCode): cambia con `/clear`
        self.trabajando = False  # hay un turno en marcha
        self._archivos = {}  # ruta → lecturas, ediciones, creado, ultimo, accion, en_vuelo
        self._skills = {}  # nombre → veces, ultimo
        self._ordenes = {}  # órdenes con «/» de la persona: cuentan si son una skill cargada
        self._skill_del_turno = None
        # Lo que traen los avisos de una herramienta sin transcripción que leer (OpenCode).
        self.contexto = None
        self.modelo = ""
        self._al_empezar = None

    @property
    def aumento(self):
        """Lo que ha crecido el contexto en el último turno; None si no se sabe o ha bajado."""
        if self.contexto is None or self._al_empezar is None or self.contexto < self._al_empezar:
            return None
        return self.contexto - self._al_empezar

    def apuntar(self, apunte):
        suceso = apunte.get("s")
        momento = apunte.get("t") if isinstance(apunte.get("t"), (int, float)) else 0
        if sesiones.es_id(apunte.get("sesion")) or sesiones.es_id_de_opencode(apunte.get("sesion")):
            self.sesion = apunte["sesion"]
        if suceso == "inicio":
            if apunte.get("origen") == "clear":  # conversación nueva: aún no ha tocado nada
                self._archivos.clear()
                self._skills.clear()
                self._ordenes.clear()
                self._skill_del_turno = None
            self.trabajando = False
        elif suceso == "uso":
            if isinstance(apunte.get("contexto"), int) and apunte["contexto"] > 0:
                self.contexto = apunte["contexto"]
            if isinstance(apunte.get("modelo"), str):
                self.modelo = apunte["modelo"]
        elif suceso == "peticion":
            self.trabajando = True
            self._al_empezar = self.contexto
            if isinstance(apunte.get("orden"), str) and apunte["orden"]:
                self._usar(self._ordenes, apunte["orden"], momento)
        elif suceso == "fin":
            # Lo que no avisó de su final (una herramienta denegada) no se queda «ahora» para siempre.
            self.trabajando = False
            self._skill_del_turno = None
            for archivo in self._archivos.values():
                archivo["en_vuelo"].clear()
        elif suceso in ("antes", "despues", "fallo"):
            self.trabajando = True
            if apunte.get("h") == "Skill":
                if suceso == "despues" and isinstance(apunte.get("skill"), str) and apunte["skill"]:
                    self._usar(self._skills, apunte["skill"], momento)
                    self._skill_del_turno = apunte["skill"]
            elif apunte.get("h") in ACCIONES and isinstance(apunte.get("ruta"), str) and apunte["ruta"]:
                self._tocar(suceso, apunte, momento)

    @staticmethod
    def _usar(registro, nombre, momento):
        uso = registro.setdefault(nombre, {"veces": 0, "ultimo": 0})
        uso["veces"] += 1
        uso["ultimo"] = max(uso["ultimo"], momento)

    def _tocar(self, suceso, apunte, momento):
        herramienta = apunte["h"]
        archivo = self._archivos.setdefault(
            apunte["ruta"],
            {"lecturas": 0, "ediciones": 0, "creado": False, "ultimo": 0, "accion": "", "en_vuelo": {}},
        )
        clave = apunte.get("id") or herramienta
        if suceso == "antes":
            archivo["en_vuelo"][clave] = bool(apunte.get("nuevo"))
            archivo["accion"] = ACCIONES[herramienta]
            archivo["ultimo"] = max(archivo["ultimo"], momento)
            return
        era_nuevo = archivo["en_vuelo"].pop(clave, False)
        if suceso == "fallo":
            return
        archivo["accion"] = ACCIONES[herramienta]
        archivo["ultimo"] = max(archivo["ultimo"], momento)
        if herramienta == "Read":
            archivo["lecturas"] += 1
        else:
            archivo["ediciones"] += 1
            archivo["creado"] = archivo["creado"] or era_nuevo

    def _relativa(self, ruta):
        ruta = Path(ruta)
        for base, prefijo in ((self.raiz, ""), (Path.home(), "~/")):
            try:
                return prefijo + ruta.relative_to(base).as_posix()
            except ValueError:
                continue
        return str(ruta)

    def archivos(self, ahora):
        """Los que se tocan ahora, primero; después, por último toque."""
        lista = []
        for ruta, archivo in self._archivos.items():
            if not (archivo["lecturas"] or archivo["ediciones"] or archivo["en_vuelo"]):
                continue  # solo se intentó (denegado o fallido): no cuenta como tocado
            if archivo["ediciones"]:
                estado = "creado" if archivo["creado"] else "editado"
            elif archivo["lecturas"]:
                estado = "leido"
            else:
                estado = "leido" if archivo["accion"] == "leyendo" else "editado"
            lista.append(
                {
                    "ruta": self._relativa(ruta),
                    "estado": estado,
                    "veces": archivo["lecturas"] if estado == "leido" else archivo["ediciones"],
                    "ultimo": archivo["ultimo"],
                    "ahora": bool(archivo["en_vuelo"]) or ahora - archivo["ultimo"] < MINIMO_AHORA,
                    "accion": archivo["accion"],
                }
            )
        lista.sort(key=lambda archivo: (not archivo["ahora"], -archivo["ultimo"], archivo["ruta"]))
        return lista

    def skills(self, cargadas=()):
        """Las usadas: con la herramienta Skill o con una orden «/» que sea una skill cargada."""
        usos = {nombre: dict(uso) for nombre, uso in self._skills.items()}
        for nombre, uso in self._ordenes.items():
            if nombre in cargadas:
                junto = usos.setdefault(nombre, {"veces": 0, "ultimo": 0})
                junto["veces"] += uso["veces"]
                junto["ultimo"] = max(junto["ultimo"], uso["ultimo"])
        lista = [
            {"nombre": nombre, "veces": uso["veces"], "ultimo": uso["ultimo"], "ahora": nombre == self._skill_del_turno}
            for nombre, uso in usos.items()
        ]
        lista.sort(key=lambda skill: (not skill["ahora"], -skill["ultimo"], skill["nombre"]))
        return lista


def _es_peticion(entrada):
    """Una entrada `user` que es lo que escribió la persona, no el resultado de una herramienta."""
    if entrada.get("isSidechain") or entrada.get("isMeta"):
        return False
    mensaje = entrada.get("message")
    contenido = mensaje.get("content") if isinstance(mensaje, dict) else None
    if isinstance(contenido, str):
        return True
    if not isinstance(contenido, list):
        return False
    tipos = {parte.get("type") for parte in contenido if isinstance(parte, dict)}
    return "text" in tipos and "tool_result" not in tipos


class Transcripcion:
    """Contexto, modelo y skills cargadas de una sesión. Tras la primera vez, lee solo lo nuevo."""

    def __init__(self, ruta):
        self.ruta = Path(ruta)
        self.contexto = None  # tokens del último turno, como en la lista de sesiones
        self.modelo = ""
        self.rama = ""
        self.cargadas = []
        self._al_empezar = None  # contexto que había cuando la persona escribió por última vez
        self._leido = None  # hasta dónde se ha leído; None si aún no se ha encontrado el fichero

    @property
    def aumento(self):
        """Lo que ha crecido el contexto en el último turno; None si no se sabe o ha bajado."""
        if self.contexto is None or self._al_empezar is None or self.contexto < self._al_empezar:
            return None
        return self.contexto - self._al_empezar

    def leer(self):
        try:
            tamano = self.ruta.stat().st_size
        except OSError:
            return
        if self._leido is None:
            self._primera(tamano)
        elif tamano < self._leido:  # el fichero se ha rehecho: se empieza de nuevo
            self.__init__(self.ruta)
            self._primera(tamano)
        elif tamano > self._leido:
            with open(self.ruta, "rb") as fichero:
                fichero.seek(self._leido)
                self._lineas(fichero.read(tamano - self._leido))

    def _primera(self, tamano):
        """La lista de skills está al principio; el contexto, al final. Lo de en medio no se lee."""
        if tamano <= CABEZA + sesiones.VENTANA:
            with open(self.ruta, "rb") as fichero:
                self._leido = 0
                self._lineas(fichero.read(tamano))
            return
        with open(self.ruta, "rb") as fichero:
            for linea in fichero.read(CABEZA).split(b"\n")[:-1]:
                if b"skill_listing" in linea or b'"model"' in linea:
                    self._entrada(linea, solo_adjuntos=True)
            fichero.seek(tamano - sesiones.VENTANA)
            cola = fichero.read(sesiones.VENTANA)
        self._leido = tamano - sesiones.VENTANA + cola.find(b"\n") + 1  # desde una línea entera
        self._lineas(cola[cola.find(b"\n") + 1 :])

    def _lineas(self, datos):
        """Atiende las líneas enteras de `datos`; una a medio escribir se deja para la próxima."""
        completo = datos.rfind(b"\n") + 1
        self._leido += completo
        for linea in datos[:completo].split(b"\n"):
            if linea.strip():
                self._entrada(linea)

    def _entrada(self, linea, solo_adjuntos=False):
        try:
            entrada = json.loads(linea)
        except ValueError:
            return
        if not isinstance(entrada, dict):
            return
        tipo = entrada.get("type")
        if tipo == "attachment":
            adjunto = entrada.get("attachment")
            adjunto = adjunto if isinstance(adjunto, dict) else {}
            if adjunto.get("type") == "skill_listing":
                nombres = [nombre for nombre in adjunto.get("names") or [] if isinstance(nombre, str)]
                if adjunto.get("isInitial"):
                    self.cargadas = nombres
                else:
                    self.cargadas = self.cargadas + [nombre for nombre in nombres if nombre not in self.cargadas]
            elif adjunto.get("type") == "model":
                identidad = adjunto.get("identity")
                identidad = identidad if isinstance(identidad, dict) else {}
                nombre = identidad.get("marketingName")
                self.modelo = nombre if isinstance(nombre, str) and nombre else nombre_de_modelo(identidad.get("modelId"))
        elif solo_adjuntos:
            return
        elif tipo == "assistant":
            contexto = sesiones.contexto_de(entrada)
            if contexto:
                self.contexto = contexto
                self.rama = entrada.get("gitBranch") or self.rama
                modelo = entrada["message"].get("model")
                if isinstance(modelo, str) and modelo.startswith("claude-"):
                    self.modelo = nombre_de_modelo(modelo)
        elif tipo == "user" and _es_peticion(entrada):
            self._al_empezar = self.contexto


class _Seguida:
    """Una sesión abierta: sus ficheros, lo leído de ellos y lo último que se publicó."""

    def __init__(self, avisos, ajustes, raiz, transcripciones, sesion, aviso):
        self.avisos = Path(avisos)
        self.ajustes = Path(ajustes) if ajustes else None
        self.raiz = Path(raiz)
        self.transcripciones = Path(transcripciones) if transcripciones is not None else None
        self.sesion = sesion  # la que se abrió; los avisos pueden traer otra (tras `/clear`)
        self.aviso = aviso
        self.seguimiento = Seguimiento(raiz)
        self.transcripcion = None
        self.leido = 0
        self.publicado = None

    def leer(self):
        try:
            with open(self.avisos, "rb") as fichero:
                fichero.seek(self.leido)
                datos = fichero.read()
        except OSError:
            datos = b""
        completo = datos.rfind(b"\n") + 1
        self.leido += completo
        for linea in datos[:completo].split(b"\n"):
            try:
                apunte = json.loads(linea)
            except ValueError:
                continue
            if isinstance(apunte, dict):
                self.seguimiento.apuntar(apunte)

        sesion = self.seguimiento.sesion or self.sesion
        if self.transcripciones is not None and sesion and (self.transcripcion is None or self.transcripcion.ruta.stem != sesion):
            self.transcripcion = Transcripcion(self.transcripciones / f"{sesion}.jsonl")
        if self.transcripcion:
            self.transcripcion.leer()

    def resumen(self, ahora):
        seguimiento = self.seguimiento
        transcripcion = self.transcripcion or Transcripcion(Path("/nada") / "ninguna.jsonl")
        archivos = seguimiento.archivos(ahora)
        usadas = seguimiento.skills(transcripcion.cargadas)
        nombres = {skill["nombre"] for skill in usadas}
        sin_usar = [nombre for nombre in transcripcion.cargadas if nombre not in nombres]
        return {
            "sesion": seguimiento.sesion or self.sesion,
            # Sin transcripción (OpenCode), el contexto y el modelo vienen de los propios avisos.
            "contexto": transcripcion.contexto if transcripcion.contexto is not None else seguimiento.contexto,
            "aumento": transcripcion.aumento if transcripcion.contexto is not None else seguimiento.aumento,
            "aviso": self.aviso,
            "modelo": transcripcion.modelo or seguimiento.modelo,
            "rama": rama_de(self.raiz) or transcripcion.rama,
            "trabajando": seguimiento.trabajando,
            # None: la herramienta no avisa de sus skills (OpenCode), no que no haya ninguna.
            "skills": None if self.transcripciones is None else {
                "cargadas": len(transcripcion.cargadas),
                "usadas": usadas,
                "otras": sin_usar[:SKILLS_SIN_USAR],
            },
            "archivos": {
                "editados": sum(archivo["estado"] != "leido" for archivo in archivos),
                "leidos": sum(archivo["estado"] == "leido" for archivo in archivos),
                "lista": archivos[:ARCHIVOS_A_LA_VISTA],
            },
        }

    def borrar(self):
        for fichero in (self.avisos, self.ajustes):
            if fichero:
                fichero.unlink(missing_ok=True)


class Vigia:
    """Sigue las sesiones abiertas en el panel y avisa cuando cambia lo que se ve de alguna.

    `publicar(identificador, resumen)` devuelve falso si esa terminal ya no está: se deja de seguir.
    El hilo arranca con la primera sesión; `paso` hace lo mismo que el hilo, de una vez.
    """

    def __init__(self, publicar, reloj=time.time, pausa=PAUSA):
        self._publicar = publicar
        self._reloj = reloj
        self._pausa = pausa
        self._cerrojo = threading.Lock()  # el registro de seguidas
        self._turno = threading.Lock()  # un solo vistazo a la vez
        self._seguidas = {}
        self._hilo = None
        self._fin = threading.Event()

    def seguir(self, identificador, avisos, raiz, transcripciones, ajustes=None, sesion=None, aviso=150_000):
        """Empieza a seguir una terminal recién abierta y publica ya su primera foto."""
        seguida = _Seguida(avisos, ajustes, raiz, transcripciones, sesion, aviso)
        with self._cerrojo:
            self._seguidas[identificador] = seguida
            if self._hilo is None and self._pausa:
                self._hilo = threading.Thread(target=self._vigilar, name="vigia-en-vivo", daemon=True)
                self._hilo.start()
        self._mirar(identificador, seguida)

    def soltar(self, identificador):
        """Deja de seguirla y borra sus ficheros. No pasa nada si ya no se seguía."""
        with self._cerrojo:
            seguida = self._seguidas.pop(identificador, None)
        if seguida:
            seguida.borrar()

    def paso(self):
        with self._cerrojo:
            seguidas = list(self._seguidas.items())
        for identificador, seguida in seguidas:
            self._mirar(identificador, seguida)

    def parar(self):
        self._fin.set()
        with self._cerrojo:
            seguidas = list(self._seguidas)
        for identificador in seguidas:
            self.soltar(identificador)

    def _mirar(self, identificador, seguida):
        # Se publica sin soltar el turno: dos vistazos seguidos no pueden llegar cambiados de orden.
        with self._turno:
            seguida.leer()
            resumen = seguida.resumen(self._reloj())
            if resumen == seguida.publicado:
                return
            seguida.publicado = resumen
            if not self._publicar(identificador, resumen):
                self.soltar(identificador)

    def _vigilar(self):
        while not self._fin.wait(self._pausa):
            try:
                self.paso()
            except Exception:
                traceback.print_exc()
