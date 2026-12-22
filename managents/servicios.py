"""Servicios de un proyecto: docker compose y procesos como unidades de systemd de usuario.

Qué se arranca lo dice la configuración (`servicios` en `config.json`), nunca el navegador.
Los procesos se lanzan con `systemd-run --user`, así que siguen vivos al cerrar el panel.
"""

import hashlib
import json
import os
import re
import socket
import subprocess
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path

from managents.idioma import t

TIPOS = ("compose", "proceso")
CLAVES = {
    "compose": {"id", "tipo", "nombre", "directorio"},
    "proceso": {"id", "tipo", "nombre", "directorio", "orden", "entorno", "puerto"},
}
ESPERA_DE_CONSULTA = 8  # segundos; pasado ese tiempo la consulta se corta
ESPERA_DE_ACCION = 20  # segundos; pasado ese tiempo la acción sigue sola en segundo plano
LINEAS_DE_REGISTRO = 200
LINEAS_POR_CONTENEDOR = 60
TOPE_DE_REGISTRO = 60_000  # caracteres
LECTURA_MAXIMA = 1_000_000  # bytes de la salida de una orden

_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
_VARIABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_COLOR = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


class DefinicionInvalida(Exception):
    pass


class Fallo(Exception):
    """Una acción que no ha salido, con el motivo en palabras para quien mira el panel."""


@dataclass(frozen=True)
class Servicio:
    id: str
    tipo: str
    nombre: str
    directorio: str = ""  # relativo a la raíz del proyecto
    orden: tuple = ()
    entorno: dict = field(default_factory=dict)
    puerto: int | None = None


@dataclass(frozen=True)
class Resultado:
    codigo: int | None  # None: no terminó a tiempo
    salida: str
    error: str


def definir(crudo):
    """Convierte la clave `servicios` de la configuración en {proyecto: [Servicio, …]}."""
    if not isinstance(crudo, dict):
        raise DefinicionInvalida(t("«servicios» debe ser un objeto: nombre del proyecto → lista de servicios"))
    return {proyecto: _servicios_de(proyecto, lista) for proyecto, lista in crudo.items()}


def _servicios_de(proyecto, lista):
    if not isinstance(lista, list):
        raise DefinicionInvalida(t("servicios de «{proyecto}»: debe ser una lista", proyecto=proyecto))
    servicios = []
    for numero, datos in enumerate(lista, 1):
        servicio = _servicio(t("servicios de «{proyecto}», n.º {numero}", proyecto=proyecto, numero=numero), datos)
        if any(servicio.id == otro.id for otro in servicios):
            raise DefinicionInvalida(t("servicios de «{proyecto}»: el identificador «{id}» está repetido", proyecto=proyecto, id=servicio.id))
        servicios.append(servicio)
    return servicios


def _servicio(donde, datos):
    def mal(mensaje):
        return DefinicionInvalida(f"{donde}: {mensaje}")

    if not isinstance(datos, dict):
        raise mal(t("debe ser un objeto"))
    identificador, tipo = datos.get("id"), datos.get("tipo")
    if not (isinstance(identificador, str) and _ID.fullmatch(identificador)):
        raise mal(t("«id» debe ser un texto corto en minúsculas, con cifras y guiones"))
    if tipo not in TIPOS:
        raise mal(t("«tipo» debe ser {tipos}", tipos=t(' o ').join(TIPOS)))
    sobran = sorted(set(datos) - CLAVES[tipo])
    if sobran:
        raise mal(t("«{clave}» no vale en un servicio de tipo {tipo}. Valen: {validas}", clave=sobran[0], tipo=tipo, validas=', '.join(sorted(CLAVES[tipo]))))

    for clave in ("nombre", "directorio"):
        if clave in datos and not isinstance(datos[clave], str):
            raise mal(t("«{clave}» debe ser un texto", clave=clave))
    orden = datos.get("orden", [])
    if tipo == "proceso" and not (
        isinstance(orden, list) and orden and all(isinstance(parte, str) and parte for parte in orden)
    ):
        raise mal(t("«orden» debe ser una lista de textos: el ejecutable y sus argumentos"))
    entorno = datos.get("entorno", {})
    if not (
        isinstance(entorno, dict)
        and all(_VARIABLE.fullmatch(clave) and isinstance(valor, str) for clave, valor in entorno.items())
    ):
        raise mal(t("«entorno» debe ser un objeto de variable → texto"))
    puerto = datos.get("puerto")
    if puerto is not None and not (isinstance(puerto, int) and not isinstance(puerto, bool) and 0 < puerto < 65536):
        raise mal(t("«puerto» debe ser un número entre 1 y 65535"))

    return Servicio(
        id=identificador,
        tipo=tipo,
        nombre=datos.get("nombre") or identificador,
        directorio=datos.get("directorio", ""),
        orden=tuple(orden),
        entorno=dict(entorno),
        puerto=puerto,
    )


def unidad(proyecto, identificador):
    """Nombre de la unidad de systemd de un proceso: `managents-<proyecto>-<servicio>.service`."""
    limpio = re.sub(r"[^A-Za-z0-9]+", "-", proyecto).strip("-")
    if limpio != proyecto or "-" in proyecto:
        # El nombre no cabe tal cual, o su guion se confundiría con el del servicio: la huella
        # evita que dos nombres parecidos acaben en la misma unidad.
        huella = hashlib.sha256(proyecto.encode()).hexdigest()[:6]
        limpio = f"{limpio}-{huella}" if limpio else huella
    return f"managents-{limpio}-{identificador}.service"


def carpeta(proyecto, servicio):
    return Path(proyecto.ruta) / servicio.directorio


def orden_de_arranque(proyecto, servicio, camino):
    if servicio.tipo == "compose":
        return ["docker", "compose", "up", "-d"]
    directorio = carpeta(proyecto, servicio)
    ejecutable, *argumentos = servicio.orden
    if "/" in ejecutable and not os.path.isabs(ejecutable):
        # systemd no resuelve rutas relativas al directorio de trabajo.
        ejecutable = os.path.normpath(directorio / ejecutable)
    entorno = {**({"PATH": camino} if camino else {}), **servicio.entorno}
    return [
        "systemd-run",
        "--user",
        "--quiet",
        f"--unit={unidad(proyecto.nombre, servicio.id)}",
        f"--description=ManAgents · {proyecto.nombre} · {servicio.nombre}",
        f"--working-directory={directorio}",
        # Una JVM a la que se pide parar sale con 143; sin esto la unidad quedaría como fallida.
        "--property=SuccessExitStatus=143",
        *[f"--setenv={clave}={valor}" for clave, valor in entorno.items()],
        "--",
        ejecutable,
        *argumentos,
    ]


def estado_de_compose(salida):
    """Resume la salida de `docker compose ps --all --format json`."""
    contenedores = [
        {
            "servicio": str(dato.get("Service", "")),
            "estado": str(dato.get("State", "")),
            "salud": str(dato.get("Health", "")),
            "codigo": dato.get("ExitCode", 0),
        }
        for dato in _objetos(salida)
    ]
    arriba = sum(contenedor["estado"] == "running" for contenedor in contenedores)
    caido = any(
        contenedor["estado"] in ("restarting", "dead")
        or contenedor["salud"] == "unhealthy"
        or (contenedor["estado"] == "exited" and contenedor["codigo"] != 0)
        for contenedor in contenedores
    )
    verde = any(contenedor["salud"] == "starting" or contenedor["estado"] == "created" for contenedor in contenedores)
    if not arriba:
        estado = "parado"
    elif caido:
        estado = "incompleto"
    else:
        estado = "arrancando" if verde else "en_marcha"
    return {
        "estado": estado,
        "detalle": t("{arriba} de {total} contenedores en marcha",
        arriba=arriba, total=len(contenedores)) if contenedores else "",
        "contenedores": [{clave: c[clave] for clave in ("servicio", "estado", "salud")} for c in contenedores],
    }


def _objetos(salida):
    """Compose da un objeto por línea; las versiones anteriores, una sola lista."""
    try:
        datos = json.loads(salida)
    except ValueError:
        datos = []
        for linea in salida.splitlines():
            try:
                datos.append(json.loads(linea))
            except ValueError:
                continue
    if isinstance(datos, dict):
        datos = [datos]
    return [dato for dato in datos if isinstance(dato, dict)] if isinstance(datos, list) else []


def estado_de_proceso(activo, puerto, abierto):
    """Une lo que dice systemd de la unidad con lo que dice el puerto."""
    if activo == "failed":
        return {"estado": "fallido", "detalle": t("La orden terminó con error. El motivo está en el registro.")}
    if activo == "deactivating":
        return {"estado": "parando", "detalle": ""}
    if activo in ("active", "activating", "reloading"):
        if puerto is None:
            return {"estado": "en_marcha" if activo == "active" else "arrancando", "detalle": ""}
        if abierto and activo == "active":
            return {"estado": "en_marcha", "detalle": t("Responde en el puerto {puerto}", puerto=puerto)}
        return {"estado": "arrancando", "detalle": t("Aún no responde en el puerto {puerto}", puerto=puerto)}
    if puerto is not None and abierto:
        return {
            "estado": "externo",
            "detalle": t("El puerto {puerto} lo ocupa otro proceso, que no se lanzó desde el panel", puerto=puerto),
        }
    return {"estado": "parado", "detalle": ""}


def ejecutar(orden, directorio=None, espera=ESPERA_DE_CONSULTA, soltar=False):
    """Ejecuta una orden sin intérprete de órdenes y espera como mucho `espera` segundos.

    Pasado ese tiempo, la orden se corta; con `soltar`, se la deja terminar sola.
    """
    with tempfile.TemporaryFile() as salida, tempfile.TemporaryFile() as error:
        proceso = subprocess.Popen(
            orden,
            cwd=directorio,
            stdin=subprocess.DEVNULL,
            stdout=salida,
            stderr=error,
            start_new_session=soltar,  # que un Ctrl+C al panel no se lleve la acción por delante
        )
        try:
            codigo = proceso.wait(espera)
        except subprocess.TimeoutExpired:
            codigo = None
            if soltar:
                threading.Thread(target=proceso.wait, daemon=True).start()
            else:
                proceso.kill()
                proceso.wait()
        return Resultado(codigo, _leer(salida), _leer(error))


def _leer(fichero):
    fichero.seek(0)
    return fichero.read(LECTURA_MAXIMA).decode("utf-8", "replace")


def puerto_abierto(puerto, espera=0.3):
    """Si algo escucha en ese puerto de esta máquina, por IPv4 o por IPv6."""
    for direccion in ("127.0.0.1", "::1"):
        try:
            with socket.create_connection((direccion, puerto), timeout=espera):
                return True
        except OSError:
            continue
    return False


def motivo(resultado):
    """Las últimas líneas de lo que la orden dejó dicho al fallar."""
    lineas = [linea.strip() for linea in _limpiar(resultado.error or resultado.salida).splitlines() if linea.strip()]
    return " · ".join(lineas[-3:])[-500:] or t("la orden terminó con el código {codigo}", codigo=resultado.codigo)


def camino_heredado():
    """El PATH con el que se arrancó ManAgents: el que verán las órdenes que lance systemd."""
    return os.environ.get("PATH", "")


def recortar(texto):
    """El final de un registro, en líneas enteras, sin pasar del tope."""
    if len(texto) > TOPE_DE_REGISTRO:
        texto = texto[-TOPE_DE_REGISTRO:]
        texto = texto[texto.find("\n") + 1 :]
    return texto


def _limpiar(texto):
    texto = _COLOR.sub("", texto).replace("\r\n", "\n").replace("\r", "\n")
    return _CONTROL.sub("", texto)


class Operador:
    """Pregunta el estado de un servicio, lo arranca, lo para y lee su registro."""

    def __init__(self, ejecutar=ejecutar, puerto_abierto=puerto_abierto, camino=None):
        self.ejecutar = ejecutar
        self.puerto_abierto = puerto_abierto
        self.camino = camino_heredado() if camino is None else camino

    def estado(self, proyecto, servicio):
        base = {"id": servicio.id, "nombre": servicio.nombre, "tipo": servicio.tipo, "puerto": servicio.puerto}
        try:
            return {"contenedores": [], **base, **self._estado(proyecto, servicio)}
        except Fallo as fallo:
            return {**base, "estado": "desconocido", "detalle": str(fallo), "contenedores": []}

    def _estado(self, proyecto, servicio):
        directorio = self._carpeta(proyecto, servicio)
        if servicio.tipo == "compose":
            orden = ["docker", "compose", "ps", "--all", "--format", "json"]
            return estado_de_compose(self._consultar(orden, directorio).salida)
        orden = ["systemctl", "--user", "is-active", unidad(proyecto.nombre, servicio.id)]
        # `is-active` sale con error cuando la unidad no está activa: lo que cuenta es la palabra.
        resultado = self._correr(orden, directorio)
        palabra = resultado.salida.strip()
        if not palabra:
            raise Fallo(t("systemd no ha contestado.") if resultado.codigo is None else motivo(resultado))
        abierto = self.puerto_abierto(servicio.puerto) if servicio.puerto is not None else False
        return estado_de_proceso(palabra, servicio.puerto, abierto)

    def arrancar(self, proyecto, servicio):
        directorio = self._carpeta(proyecto, servicio)
        if servicio.tipo == "proceso":
            actual = self._estado(proyecto, servicio)
            if actual["estado"] in ("en_marcha", "arrancando"):
                return {"pendiente": False}
            if actual["estado"] == "externo":
                raise Fallo(t("{detalle}. Páralo antes de arrancar «{servicio}» desde aquí.", detalle=actual['detalle'], servicio=servicio.nombre))
            # Una unidad que falló sigue cargada y no deja lanzar otra con su nombre.
            self._correr(["systemctl", "--user", "reset-failed", unidad(proyecto.nombre, servicio.id)], directorio)
        return self._actuar(orden_de_arranque(proyecto, servicio, self.camino), directorio)

    def parar(self, proyecto, servicio):
        directorio = self._carpeta(proyecto, servicio)
        if servicio.tipo == "compose":
            return self._actuar(["docker", "compose", "stop"], directorio)
        nombre = unidad(proyecto.nombre, servicio.id)
        resultado = self._actuar(["systemctl", "--user", "stop", "--no-block", nombre], directorio)
        self._correr(["systemctl", "--user", "reset-failed", nombre], directorio)
        return resultado

    def registro(self, proyecto, servicio):
        directorio = self._carpeta(proyecto, servicio)
        if servicio.tipo == "compose":
            orden = ["docker", "compose", "logs", "--no-color", f"--tail={LINEAS_POR_CONTENEDOR}"]
        else:
            orden = [
                "journalctl",
                "--user",
                f"--unit={unidad(proyecto.nombre, servicio.id)}",
                f"--lines={LINEAS_DE_REGISTRO}",
                "--no-pager",
                "--output=cat",
            ]
        return recortar(_limpiar(self._consultar(orden, directorio).salida))

    def _carpeta(self, proyecto, servicio):
        directorio = carpeta(proyecto, servicio)
        if not directorio.is_dir():
            raise Fallo(t("No existe la carpeta {directorio}.", directorio=directorio))
        return directorio

    def _correr(self, orden, directorio, **opciones):
        try:
            return self.ejecutar(orden, directorio=directorio, **opciones)
        except OSError as error:
            raise Fallo(t("No se pudo ejecutar «{orden}»: {error}.", orden=orden[0], error=error.strerror or error)) from error

    def _consultar(self, orden, directorio):
        resultado = self._correr(orden, directorio, espera=ESPERA_DE_CONSULTA)
        if resultado.codigo is None:
            raise Fallo(t("«{orden}» no ha contestado en {espera} segundos.", orden=orden[0], espera=ESPERA_DE_CONSULTA))
        if resultado.codigo != 0:
            raise Fallo(motivo(resultado))
        return resultado

    def _actuar(self, orden, directorio):
        resultado = self._correr(orden, directorio, espera=ESPERA_DE_ACCION, soltar=True)
        if resultado.codigo not in (0, None):
            raise Fallo(motivo(resultado))
        return {"pendiente": resultado.codigo is None}
