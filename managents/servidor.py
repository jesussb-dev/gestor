"""Panel web local: API JSON y ficheros estáticos, solo en 127.0.0.1.

El navegador nunca envía órdenes: solo el nombre de un proyecto, un identificador y una acción.
La única excepción son las teclas hacia una terminal que el propio panel abrió: qué se ejecuta en
ella lo sigue componiendo el servidor.
Toda la API exige el token de este arranque y se comprueban `Host` y `Origin`.
"""

import argparse
import hmac
import html
import json
import os
import queue
import re
import secrets
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import uuid
import webbrowser
from dataclasses import asdict
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from managents import agentes, alta, baja, boveda, config, demo, encuentro, guardian, idioma, informe, lanzador, reglas, servicios, sesiones, terminales, vivo
from managents.cuota import a_json as cuota_a_json
from managents.herramientas import FalloDeHerramienta, codex_cuota, detectar
from managents.herramientas.claude_code import ClaudeCode
from managents.herramientas.opencode import OpenCode
from managents.idioma import marca, t
from managents.libro import Libro
from managents.precalentar import Precalentado

WEB = Path(__file__).parent / "web"
TIPOS = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".woff2": "font/woff2",
}


def _estaticos():
    """Lista cerrada de lo que se sirve: los ficheros de la web que hay al arrancar."""
    mapa = {
        "/" + ruta.relative_to(WEB).as_posix(): (ruta, TIPOS[ruta.suffix])
        for ruta in WEB.rglob("*")
        if ruta.is_file() and ruta.suffix in TIPOS
    }
    mapa["/"] = mapa["/index.html"]
    return mapa


ESTATICOS = _estaticos()
_HUECO_DE_PAGINA = re.compile(rb"\{\{(.+?)\}\}")
# Los campos de la bitácora a los que la página pone icono. Se reconocen en cualquier idioma.
CAMPOS_DE_BITACORA = (
    marca("Hecho"),
    marca("Comprobado"),
    marca("Pendiente"),
    marca("Seguir por"),
    marca("Rama y commit"),
    marca("Motivo"),
    marca("Pregunta"),
)
CUERPO_MAXIMO = 65_536
ENTRADAS_DE_BITACORA = 5
CARACTERES_POR_TOKEN = 3.6
LATIDO = 15  # segundos sin sucesos tras los que el flujo de las terminales manda un latido
ESPERA_DE_ENVIO = 30  # segundos que el flujo espera a una página que no lee antes de retirarla
FILAS = terminales.FILAS
COLUMNAS = terminales.COLUMNAS
# Los estilos en línea se admiten por xterm.js, que inserta sus propias hojas de estilo.
POLITICA = (
    "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; "
    "img-src 'self' data:; font-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)


USO_VIGENTE = 10  # segundos que se recuerda lo usado en 5 horas por una herramienta sin cuota (la página lo pide al acabar cada turno)


class Fallo(Exception):
    def __init__(self, estado, mensaje):
        super().__init__(mensaje)
        self.estado = estado
        self.mensaje = mensaje


def _montar_opencode(detectada, configuracion):
    return OpenCode(
        modelo=detectada.modelo, ejecutable=detectada.ejecutable, datos=configuracion.opencode, agentes=configuracion.datos / "opencode-agentes"
    )


# Cómo se monta cada herramienta que `detectar.detectar` puede encontrar, por su nombre.
ADAPTADORES = {"opencode": _montar_opencode}


class Panel:
    """Lo que el panel sabe hacer, sin HTTP.

    Solo guarda una cosa, las terminales que tiene abiertas (y lo que su vigía va viendo de
    cada sesión); lo demás lo lee cada vez.
    """

    def __init__(
        self,
        configuracion,
        lanzar=lanzador.lanzar,
        hoy=None,
        claude="claude",
        operador=None,
        encargado=None,
        abiertas=None,
        herramienta=None,
        vigia=None,
        libro=None,
        detectadas=(),
    ):
        self.configuracion = configuracion
        self.libro = libro or Libro(configuracion.datos / "libro.jsonl")
        self.lanzar = lanzar
        self.hoy = hoy or (lambda: date.today().isoformat())
        self.operador = operador or servicios.Operador()
        # La herramienta de agentes: todo lo que depende de ella pasa por aquí. `claude` y `encargado`
        # solo sirven para montar la de Claude Code cuando no se da otra.
        self.herramienta = herramienta or ClaudeCode(claude=claude, encargado=encargado)
        # Las demás herramientas que hay en el equipo (`detectar.detectar`, al arrancar), solo para
        # abrir sesiones (`abrir_sesion`). Las que no se pueden usar se enseñan con su motivo.
        self.otras = {d.nombre: ADAPTADORES[d.nombre](d, configuracion) for d in detectadas if d.disponible}
        self.no_disponibles = {d.nombre: d.motivo for d in detectadas if not d.disponible}
        self.abiertas = abiertas or terminales.Terminales()
        self.vigia = vigia or vivo.Vigia(self._publicar_vivo)
        self._usos = {}  # herramienta → (cuándo se calculó, uso de 5 horas)
        self._cierre_uso = threading.Lock()
        self._bitacora = threading.Lock()  # dos agentes que acaban a la vez no se pisan la entrada
        self._apertura = threading.Lock()  # mirar si una sesión ya está abierta y abrirla, de una vez
        self.precalentados = {}  # herramienta → Precalentado (`precalentar`)
        self._informes = {}  # agente → (estado, fin de su sesión) del informe que ya está guardado

    def precalentar(self, ejecutar=subprocess.run):
        """Al arrancar, en segundo plano: lo que las herramientas tienen que instalar para sus plugins."""
        for nombre, otra in self.otras.items():
            orden = getattr(otra, "orden_de_precalentar", None)
            if orden and otra.capacidades.en_vivo:
                self.precalentados[nombre] = Precalentado(orden(), ejecutar=ejecutar)
                self.precalentados[nombre].empezar()

    def _buscar(self, nombre):
        for proyecto in config.descubrir(self.configuracion):
            if proyecto.nombre == nombre:
                return proyecto
        raise Fallo(404, t("No hay ningún proyecto llamado «{nombre}».", nombre=nombre))

    def _todas_las_sesiones(self, proyecto):
        """Las sesiones del proyecto de todas las herramientas, la más reciente primero, y lo que no se
        pudo leer. De paso, su coste y el de los agentes autónomos pasan al libro, que no se pierde al
        borrarlas."""
        las_sesiones = list(self.herramienta.listar_sesiones(proyecto, self.configuracion))
        avisos, ilegibles = [], set()
        for otra in self.otras.values():
            if otra.capacidades.listar_sesiones:
                try:
                    las_sesiones.extend(otra.listar_sesiones(proyecto, self.configuracion))
                except FalloDeHerramienta as error:
                    avisos.append(str(error))
                    ilegibles.add(otra.nombre)
        las_sesiones.sort(key=lambda sesion: sesion.fecha, reverse=True)
        self.volcar(proyecto, las_sesiones)
        for herramienta in self._con_agentes():
            de_agentes = getattr(herramienta, "sesiones_de_agentes", None)
            # Los agentes autónomos no se reanudan desde la lista, pero su coste es del proyecto. Si ya no
            # se pudo leer su lista, lo de sus agentes tampoco: el aviso ya está.
            if de_agentes and herramienta.nombre not in ilegibles:
                try:
                    self.volcar(proyecto, de_agentes(proyecto, self.configuracion))
                except FalloDeHerramienta as error:
                    avisos.append(str(error))
        return las_sesiones, avisos

    def _sesiones(self, proyecto):
        return self._todas_las_sesiones(proyecto)[0]

    def volcar(self, proyecto, las_sesiones):
        ahora = time.time()
        for sesion in las_sesiones:
            if sesion.coste is not None:
                self._anotar(proyecto.nombre, sesion.herramienta, sesion.id, sesion.coste, None, ahora)

    def _anotar(self, *datos):
        """El libro es un registro auxiliar: si no se puede escribir (disco lleno, sin permiso), se
        cuenta en la terminal y el panel sigue."""
        try:
            self.libro.anotar(*datos)
        except OSError as error:
            print(t("managents: no se pudo anotar en el libro de coste: {error}", error=error), file=sys.stderr)

    def cuotas(self, ahora=None):
        """Lo que queda de la cuota de cada herramienta que sabe decirlo."""
        ahora = time.time() if ahora is None else ahora
        lista = []
        for herramienta in [self.herramienta, *self.otras.values()]:
            if herramienta.capacidades.cuota:
                cuota = herramienta.cuota(self.configuracion, ahora)
                lista.append({"nombre": herramienta.nombre, "cuota": cuota_a_json(cuota, ahora), "uso_5h": None})
        for herramienta in self.otras.values():
            uso = self._uso_5h(herramienta, ahora) if hasattr(herramienta, "uso_5h") else None
            if uso is not None:
                lista.append({"nombre": herramienta.nombre, "cuota": None, "uso_5h": uso})
        if (self.configuracion.codex / "sessions").is_dir():
            cuota = codex_cuota.leer_cuota(self.configuracion.codex, ahora)
            lista.append({"nombre": "codex", "cuota": cuota_a_json(cuota, ahora), "uso_5h": None})
        return {"herramientas": lista}

    def _uso_5h(self, herramienta, ahora):
        """Lo usado en 5 horas por una herramienta sin cuota propia; se recuerda unos segundos, porque la
        franja lo pide en cada recarga, al cambiar de sesión y al acabar cada turno."""
        with self._cierre_uso:
            visto = self._usos.get(herramienta.nombre)
            if visto is None or ahora - visto[0] >= USO_VIGENTE:
                visto = (ahora, herramienta.uso_5h(ahora))
                self._usos[herramienta.nombre] = visto
            return visto[1]

    def costes(self):
        """El coste acumulado por proyecto, del libro: no depende de que sigan las sesiones."""
        self._volcar_codex(config.descubrir(self.configuracion))
        return {"proyectos": self.libro.totales()}

    def volcar_todo(self):
        """Anota lo que ya hay en disco: al arrancar, antes de que alguien lo borre."""
        proyectos = config.descubrir(self.configuracion)
        for proyecto in proyectos:
            self._sesiones(proyecto)
        self._volcar_codex(proyectos)

    def _volcar_codex(self, proyectos):
        # Codex no tiene precio en sus registros: del libro solo entran los tokens.
        de_la_ruta = {os.path.realpath(proyecto.ruta): proyecto.nombre for proyecto in proyectos}
        for uso in codex_cuota.uso_de_sesiones(self.configuracion.codex):
            nombre = de_la_ruta.get(os.path.realpath(uso.proyecto_ruta))
            if nombre:
                self._anotar(nombre, "codex", uso.sesion, None, uso.tokens, uso.instante)

    def _tareas(self, proyecto):
        return boveda.leer_tareas(boveda.leer(proyecto.notas / "Tareas.md")) if proyecto.notas else []

    def _archivadas(self, proyecto):
        return boveda.leer_hechas(boveda.leer(proyecto.notas / "Tareas-hechas.md")) if proyecto.notas else []

    def _tareas_para_la_pagina(self, proyecto):
        """Las tareas y, en las que esperan revisión, el informe de su agente: el conservado en la
        bóveda (`informe`, su fichero) o, si el último lanzamiento aún no se ha conservado, su borrador
        (`borrador`, el agente)."""
        tareas = self._tareas(proyecto)
        revisar = any(tarea.revisar for tarea in tareas)
        guardados = informe.guardados(proyecto.notas) if revisar else {}
        borradores = informe.borradores(self.configuracion.datos, proyecto.nombre) if revisar else {}
        lista = []
        for tarea in tareas:
            titulo = agentes.titulo(tarea.texto)
            guardado, borrador = guardados.get(titulo), borradores.get(titulo)
            if borrador and guardado and (informe.cuando_de(guardado) or "") > borrador[1]:
                borrador = None
            de_su_agente = {"informe": None, "borrador": None}
            if tarea.revisar:
                de_su_agente = {"informe": None if borrador else guardado, "borrador": borrador[0] if borrador else None}
            lista.append({**asdict(tarea), **de_su_agente})
        return lista

    def _definidos(self, proyecto):
        return self.configuracion.servicios.get(proyecto.nombre, [])

    def _basico(self, proyecto):
        cabecera = proyecto.cabecera
        return {
            "nombre": proyecto.nombre,
            "resumen": cabecera.get(f"resumen_{idioma.actual()}") or cabecera.get("resumen", ""),
            "estado": proyecto.cabecera.get("estado", ""),
            "ruta": str(proyecto.ruta),
            "existe": proyecto.existe,
            "tiene_ficha": proyecto.notas is not None,
            "servicios": len(self._definidos(proyecto)),
        }

    def proyectos(self):
        lista = []
        for proyecto in config.descubrir(self.configuracion):
            las_sesiones = self._sesiones(proyecto)
            lista.append(
                {
                    **self._basico(proyecto),
                    "tareas_abiertas": sum(not tarea.hecha for tarea in self._tareas(proyecto)),
                    "sesiones": len(las_sesiones),
                    "planetas": len(sesiones.planetas(las_sesiones)),
                    "ultima_actividad": las_sesiones[0].fecha if las_sesiones else None,
                }
            )
        return {
            "proyectos": lista,
            "aviso_contexto": self.configuracion.aviso_contexto,
            "carpeta": str(self.configuracion.proyectos),
        }

    def proyecto(self, nombre):
        proyecto = self._buscar(nombre)
        las_sesiones, avisos = self._todas_las_sesiones(proyecto)
        datos = {
            **self._basico(proyecto),
            "sesiones": [{**asdict(sesion), "borrable": sesion.herramienta in self._borrables()} for sesion in las_sesiones],
            "planetas": sesiones.planetas(las_sesiones),
            "aviso_sesiones": avisos,
            "tareas": self._tareas_para_la_pagina(proyecto),
            "archivadas": len(self._archivadas(proyecto)),
            "informes": informe.lista(proyecto.notas),
            "ficha": "",
            "bitacora": [],
            "arranque": None,
            "notas": None,
            "seguir_por": None,
            "herramientas": self._herramientas_de_sesion(),
            "herramienta": self._herramienta_por_defecto(proyecto),
        }
        if proyecto.notas:
            cabecera, ficha = boveda.leer_cabecera(boveda.leer(proyecto.notas / "Ficha.md"))
            entradas = boveda.leer_bitacora(boveda.leer(proyecto.notas / "Bitacora.md"), ENTRADAS_DE_BITACORA)
            resumen = boveda.construir_resumen(
                proyecto.nombre,
                proyecto.notas,
                boveda.leer(self.configuracion.boveda / "Agente" / "Reglas.md"),
                self.configuracion.tope_resumen,
                boveda.lecciones_de(self.configuracion.boveda),
            )
            datos.update(
                ficha=ficha,
                actualizada=cabecera.get("actualizada", ""),
                bitacora=[asdict(entrada) for entrada in entradas],
                arranque={
                    "caracteres": len(resumen),
                    "tokens": round(len(resumen) / CARACTERES_POR_TOKEN),
                    "tope": self.configuracion.tope_resumen,
                },
                notas=str(proyecto.notas),
            )
            paso = boveda.seguir_por(entradas[0].cuerpo) if entradas else ""
            if paso:
                datos["seguir_por"] = {"texto": paso, "entrada": entradas[0].titulo}
        return datos

    def _borrables(self):
        return {h.nombre for h in (self.herramienta, *self.otras.values()) if h.capacidades.borrar}

    def borrar_sesion(self, nombre, sesion):
        """Borra una conversación de la lista del proyecto. Su coste ya está en el libro (se anota al
        listarla) y se queda allí; una que el panel tiene abierta no se toca."""
        proyecto = self._buscar(nombre)
        if not sesiones.es_id(sesion) and not sesiones.es_id_de_opencode(sesion):
            raise Fallo(404, t("«{proyecto}» no tiene esa conversación.", proyecto=proyecto.nombre))
        encontrada = next((s for s in self._sesiones(proyecto) if s.id == sesion), None)
        if encontrada is None:
            raise Fallo(404, t("«{proyecto}» no tiene esa conversación.", proyecto=proyecto.nombre))
        if self.abiertas.de_sesion(sesion):
            raise Fallo(409, t("Esa conversación está abierta en el panel: ciérrala antes de borrarla."))
        herramienta = self.herramienta if encontrada.herramienta == self.herramienta.nombre else self.otras.get(encontrada.herramienta)
        if not (herramienta and herramienta.capacidades.borrar):
            raise Fallo(409, t("Las conversaciones de esa herramienta no se borran desde el panel."))
        try:
            herramienta.borrar_sesion(proyecto, self.configuracion, sesion)
        except OSError as error:
            raise Fallo(500, t("No se pudo borrar la conversación: {error}", error=error.strerror or error)) from error
        except FalloDeHerramienta as fallo:
            raise Fallo(500, t("No se pudo borrar la conversación: {fallo}", fallo=fallo)) from fallo
        return {"borrada": sesion}

    def _herramientas_de_sesion(self):
        """Con qué se puede abrir una sesión nueva: Claude Code, las que hay en el equipo y, para que
        se vea por qué, las que hay pero no se pueden usar."""
        todas = [self.herramienta, *self.otras.values()]
        return [
            *({"nombre": h.nombre, "continuar_ultima": h.capacidades.continuar_ultima, "disponible": True, "motivo": None} for h in todas),
            *({"nombre": nombre, "continuar_ultima": False, "disponible": False, "motivo": motivo} for nombre, motivo in self.no_disponibles.items()),
        ]

    def _herramienta_por_defecto(self, proyecto):
        """La de la ficha del proyecto; si no está o ya no existe, la de la configuración."""
        for nombre in (proyecto.cabecera.get("herramienta"), self.configuracion.herramienta):
            if nombre == self.herramienta.nombre or nombre in self.otras:
                return nombre
        return self.herramienta.nombre

    def _con_ficha(self, nombre):
        proyecto = self._buscar(nombre)
        if not proyecto.notas:
            raise Fallo(409, t("«{nombre}» todavía no tiene ficha en la bóveda.", nombre=nombre))
        return proyecto

    def marcar_tarea(self, nombre, linea, texto, hecha):
        proyecto = self._con_ficha(nombre)
        try:
            boveda.marcar_tarea(proyecto.notas / "Tareas.md", linea, texto, hecha)
        except boveda.TareaNoEncontrada:
            raise Fallo(409, t("Esa tarea ya no está en Tareas.md. Se ha vuelto a cargar la lista.")) from None
        return {"tareas": self._tareas_para_la_pagina(proyecto)}

    def archivar(self, nombre):
        proyecto = self._con_ficha(nombre)
        movidas = boveda.archivar_hechas(proyecto.notas, self.hoy())
        return {"movidas": movidas, "archivadas": len(self._archivadas(proyecto)), "tareas": self._tareas_para_la_pagina(proyecto)}

    def archivadas(self, nombre):
        return {"archivadas": [asdict(hecha) for hecha in self._archivadas(self._con_ficha(nombre))]}

    def _abrir(self, proyecto, orden):
        """Fuera del panel: en la terminal de la configuración (Konsole)."""
        if not proyecto.existe:
            raise Fallo(409, t("La carpeta {ruta} no existe. Corrige «ruta» en la ficha.", ruta=proyecto.ruta))
        try:
            self.lanzar(self.configuracion, proyecto.ruta, orden)
        except OSError as error:
            raise Fallo(500, t("No se pudo abrir la terminal: {error}", error=error)) from error
        return {"abierta": True}

    def _publicar_vivo(self, identificador, resumen):
        """Lo que el vigía ve de una sesión va a su terminal; falso si ya no está abierta."""
        try:
            self.abiertas.anotar(identificador, resumen, sesion=resumen.get("sesion"))
        except terminales.NoExiste:
            return False
        return True

    def _abrir_dentro(self, proyecto, titulo, componer, sesion=None):
        """Dentro del panel: en una terminal propia, que la página pinta.

        `componer(ajustes)` da la orden: la sesión lleva sus propios ganchos, que apuntan lo que
        toca para «En vivo»; el vigía la sigue desde ya.
        """
        if not proyecto.existe:
            raise Fallo(409, t("La carpeta {ruta} no existe. Corrige «ruta» en la ficha.", ruta=proyecto.ruta))
        ajustes = avisos = None
        try:
            ajustes, avisos = self.herramienta.preparar_ganchos(self.configuracion)
            terminal = self.abiertas.abrir(
                proyecto.nombre,
                titulo,
                proyecto.ruta,
                componer(ajustes),
                sesion=sesion,
                entorno=self.herramienta.entorno_de_sesion(),
                herramienta=self.herramienta.nombre,
            )
        except OSError as error:
            for fichero in (ajustes, avisos):
                if fichero:
                    fichero.unlink(missing_ok=True)
            raise Fallo(500, t("No se pudo abrir la terminal: {error}", error=error)) from error
        self.vigia.seguir(
            terminal["id"],
            avisos,
            proyecto.ruta,
            self.herramienta.carpeta_de_sesiones(proyecto, self.configuracion),
            ajustes=ajustes,
            sesion=sesion,
            aviso=self.configuracion.aviso_contexto,
        )
        return {"terminal": terminal}

    def _abrir_con_otra(self, proyecto, otra, continuar, fuera, reanudar=None, titulo=None):
        """Sesión de otra herramienta (OpenCode): nueva, la última de la carpeta (`continuar`) o una
        concreta (`reanudar`, con su `titulo`). Reanudar una ya abierta lleva a su terminal."""
        if continuar and not otra.capacidades.continuar_ultima:
            raise Fallo(409, t("{otra} no sabe continuar la última sesión.", otra=otra.nombre))
        precalentado = self.precalentados.get(otra.nombre)
        segundos = precalentado.cargando() if precalentado and not fuera else None
        if segundos is not None:
            # Dentro, la sesión carga sus plugins y se quedaría en blanco mientras se instalan: la
            # página enseña una barra de carga y vuelve a pedirla. En Konsole no hay plugin.
            return {"cargando": {"herramienta": otra.nombre, "segundos": round(segundos)}}
        hoy = self.hoy()
        resumen = lanzador.guardar_resumen(proyecto, self.configuracion)
        if fuera:
            return self._abrir(
                proyecto, otra.orden_de_sesion(proyecto, self.configuracion, resumen, hoy, continuar=continuar, reanudar=reanudar)
            )
        if not proyecto.existe:
            raise Fallo(409, t("La carpeta {ruta} no existe. Corrige «ruta» en la ficha.", ruta=proyecto.ruta))
        if continuar and otra.capacidades.listar_sesiones:
            # Dentro, «la última de la carpeta» se abre por su identificador: así la terminal sabe qué
            # sesión es («Volver») y no se abre dos veces. Sin lista que leer, `--continue`.
            try:
                ultima = next(iter(otra.listar_sesiones(proyecto, self.configuracion)), None)
            except FalloDeHerramienta:
                ultima = None
            if ultima is not None:
                continuar, reanudar, titulo = False, ultima.id, ultima.titulo
        if reanudar is None:
            return self._dentro_con_otra(proyecto, otra, resumen, hoy, f"{proyecto.nombre} · {hoy} · {otra.nombre}", continuar)
        with self._apertura:
            abierta = self.abiertas.de_sesion(reanudar)
            if abierta:
                return {"terminal": abierta}
            return self._dentro_con_otra(proyecto, otra, resumen, hoy, titulo or t("Sin título"), False, reanudar)

    def _dentro_con_otra(self, proyecto, otra, resumen, hoy, titulo, continuar, reanudar=None):
        avisos = None
        try:
            if otra.capacidades.en_vivo:
                _, avisos = otra.preparar_ganchos(self.configuracion)
            orden = otra.orden_de_sesion(
                proyecto, self.configuracion, resumen, hoy, continuar=continuar, avisos=avisos, reanudar=reanudar
            )
            terminal = self.abiertas.abrir(
                proyecto.nombre,
                titulo,
                proyecto.ruta,
                orden,
                sesion=reanudar,
                entorno=self.herramienta.entorno_de_sesion(),
                herramienta=otra.nombre,
            )
        except OSError as error:
            if avisos:
                avisos.unlink(missing_ok=True)
            raise Fallo(500, t("No se pudo abrir la terminal: {error}", error=error)) from error
        if avisos:
            self.vigia.seguir(
                terminal["id"], avisos, proyecto.ruta, None, sesion=reanudar, aviso=self.configuracion.aviso_contexto
            )
        return {"terminal": terminal}

    def abrir_sesion(self, nombre, reanudar=None, fuera=False, herramienta=None, continuar=False):
        """Sesión nueva o reanudada: dentro del panel o, con `fuera`, en Konsole.

        Dentro, la nueva nace con su identificador y reanudar una ya abierta lleva a su terminal.
        `herramienta` elige con cuál; sin ella, la del proyecto. Al reanudar, la de la propia sesión.
        """
        proyecto = self._con_ficha(nombre)
        sesion = None
        if reanudar is not None:
            sesion = next((s for s in self._sesiones(proyecto) if s.id == reanudar), None)
            if sesion is None:
                # La que acaba de nacer de un `/clear` no está en la lista hasta su primer turno.
                abierta = None if fuera else self.abiertas.de_sesion(reanudar)
                if abierta and abierta["proyecto"] == proyecto.nombre:
                    return {"terminal": abierta}
                raise Fallo(404, t("Esa sesión no es de este proyecto."))
            if herramienta is not None and herramienta != sesion.herramienta:
                raise Fallo(409, t("Esa sesión es de {herramienta}.", herramienta=sesion.herramienta))
            herramienta = sesion.herramienta
        herramienta = herramienta or self._herramienta_por_defecto(proyecto)
        if herramienta != self.herramienta.nombre:
            if herramienta in self.no_disponibles:
                raise Fallo(409, t("{herramienta} no se puede usar: {motivo}", herramienta=herramienta, motivo=self.no_disponibles[herramienta]))
            if herramienta not in self.otras:
                raise Fallo(404, t("No hay ninguna herramienta llamada «{herramienta}» en este equipo.", herramienta=herramienta))
            titulo = sesion.titulo if sesion else None
            return self._abrir_con_otra(proyecto, self.otras[herramienta], continuar, fuera, reanudar=reanudar, titulo=titulo)
        if continuar:
            raise Fallo(409, t("{herramienta} no sabe continuar la última sesión.", herramienta=herramienta))
        hoy = self.hoy()
        nueva = str(uuid.uuid4()) if reanudar is None and not fuera else None
        resumen = lanzador.guardar_resumen(proyecto, self.configuracion)

        def componer(ajustes=None):
            return self.herramienta.orden_de_sesion(
                proyecto, self.configuracion, resumen, hoy, reanudar=reanudar, nueva=nueva, ajustes=ajustes
            )

        if fuera:
            return self._abrir(proyecto, componer())
        if reanudar is None:
            return self._abrir_dentro(proyecto, f"{proyecto.nombre} · {hoy}", componer, sesion=nueva)
        with self._apertura:
            abierta = self.abiertas.de_sesion(reanudar)
            if abierta:
                return {"terminal": abierta}
            titulo = sesion.titulo or t("Sin título")
            return self._abrir_dentro(proyecto, titulo, componer, sesion=reanudar)

    def elegir_idioma(self, codigo):
        """El del ManAgents entero, desde ya y para los próximos arranques. Las sesiones abiertas siguen."""
        if codigo not in idioma.IDIOMAS:
            raise Fallo(400, t("No hay textos en ese idioma."))
        try:
            idioma.elegir(self.configuracion.datos, codigo)
        except OSError as error:
            raise Fallo(500, t("No se pudo guardar el idioma: {error}", error=error.strerror or error)) from error
        return {"idioma": codigo}

    def crear_proyecto(self, nombre, resumen, tarea):
        try:
            return {"proyecto": alta.crear(self.configuracion, nombre, resumen, tarea, self.hoy())}
        except alta.NoSePuede as error:
            raise Fallo(error.codigo, str(error)) from error

    def _en_marcha(self, proyecto):
        """(impedimentos, avisos): lo que el proyecto tiene abierto y se quedaría sin su carpeta."""
        impedimentos, avisos = [], []
        for terminal in self.abiertas.lista():
            if terminal["viva"] and terminal["proyecto"] == proyecto.nombre:
                impedimentos.append(t("Tiene una sesión abierta en el panel: «{titulo}». Ciérrala antes.", titulo=terminal["titulo"]))
        try:
            for agente in self._agentes(proyecto):
                if agente["vivo"] or agente["estado"] == "trabajando":
                    impedimentos.append(t("Tiene un agente en marcha: «{tarea}». Páralo antes.", tarea=agente["tarea"] or agente["id"]))
        except Fallo as fallo:
            impedimentos.append(fallo.mensaje)
        for servicio in self._estados(proyecto) if proyecto.existe else []:
            if servicio["estado"] in ("en_marcha", "arrancando", "parando", "incompleto"):
                impedimentos.append(t("El servicio «{servicio}» está en marcha: páralo antes.", servicio=servicio["nombre"]))
            elif servicio["estado"] in ("desconocido", "externo"):
                avisos.append(t("Servicio «{servicio}»: {detalle}", servicio=servicio["nombre"], detalle=servicio["detalle"]))
        return impedimentos, avisos

    def revisar_baja(self, nombre):
        """Qué se borraría, qué conviene saber antes y qué lo impide. No toca nada."""
        proyecto = self._buscar(nombre)
        impedimentos, avisos = self._en_marcha(proyecto)
        return {
            "proyecto": proyecto.nombre,
            "carpeta": str(proyecto.ruta) if proyecto.existe else None,
            "notas": str(proyecto.notas) if proyecto.notas else None,
            "impedimentos": baja.impedimentos(self.configuracion, proyecto) + impedimentos,
            "avisos": baja.avisos(proyecto) + avisos,
        }

    def borrar_proyecto(self, nombre, confirmacion):
        """A la papelera, con su nombre escrito por la persona. Lo comprueba todo otra vez: desde que se
        abrió la ventana ha podido cambiar. Su coste se anota antes y se queda en el libro."""
        with self._apertura:  # que no se reanude una sesión suya mientras se mueve
            proyecto = self._buscar(nombre)
            impedimentos, _ = self._en_marcha(proyecto)
            if impedimentos:
                raise Fallo(409, " ".join(impedimentos))
            self._sesiones(proyecto)
            self._volcar_codex([proyecto])
            try:
                return {"borrado": proyecto.nombre, "papelera": baja.borrar(self.configuracion, proyecto, confirmacion)}
            except baja.NoSePuede as error:
                raise Fallo(error.codigo, str(error)) from error

    def _controles(self, nombre):
        proyecto = self._buscar(nombre)
        if not proyecto.existe:
            raise Fallo(409, t("Esta carpeta no existe: corrige «ruta» en la ficha."))
        return proyecto, reglas.Controles(proyecto, self.configuracion, claude=self.herramienta.claude)

    def revisar_reglas(self, nombre):
        """Los controles que tiene puestos de verdad, mirándolo ahora. No toca nada."""
        proyecto, controles = self._controles(nombre)
        try:
            revisado = reglas.revisar(controles)
            try:
                revisado |= {"reglas": reglas.lista(controles), "rota": ""}
            except guardian.ReglaRota as error:  # los controles se ven igual: están puestos y lo rechazan todo
                revisado |= {"reglas": [], "rota": str(error)}
        except (reglas.NoSePuede, OSError) as error:
            raise Fallo(409, str(error)) from error
        return {"proyecto": proyecto.nombre, **revisado, "desactivar": shlex.join(["managents", "reglas", "desactivar", proyecto.nombre])}

    def activar_reglas(self, nombre):
        """Solo activar: el agente tiene la misma cuenta que la persona y podría llamar aquí. Lo que afloja un control
        (desactivar, apagar una regla, permitir, decir qué pruebas valen) va solo por la terminal, donde el guardián se lo rechaza."""
        _, controles = self._controles(nombre)
        try:
            controles.activar()
            hecho = reglas.al_activar(controles)
        except (reglas.NoSePuede, OSError) as error:
            raise Fallo(409, str(error)) from error
        return {**self.revisar_reglas(nombre), "hecho": hecho}

    def encender_regla(self, nombre, regla):
        """Solo encender, por lo mismo: apagar una va por la terminal."""
        _, controles = self._controles(nombre)
        try:
            controles.poner_regla(regla, True)
        except (reglas.NoSePuede, guardian.ReglaRota, OSError) as error:
            raise Fallo(409, str(error)) from error
        return self.revisar_reglas(nombre)

    def definir_proyecto(self, nombre):
        """La sesión que pregunta y completa las notas. Va aparte del alta: si no se abre, el proyecto ya está."""
        proyecto = self._con_ficha(nombre)
        hoy, nueva = self.hoy(), str(uuid.uuid4())
        resumen = lanzador.guardar_resumen(proyecto, self.configuracion)

        def componer(ajustes=None):
            return self.herramienta.orden_de_definir(proyecto, self.configuracion, resumen, hoy, nueva=nueva, ajustes=ajustes)

        return self._abrir_dentro(proyecto, t("Definir · {proyecto}", proyecto=proyecto.nombre), componer, sesion=nueva)

    def crear_ficha(self, nombre, fuera=False):
        proyecto = self._buscar(nombre)
        if proyecto.notas:
            raise Fallo(409, t("«{nombre}» ya tiene ficha en la bóveda.", nombre=nombre))

        def componer(ajustes=None):
            return self.herramienta.orden_de_ficha(proyecto, self.configuracion, ajustes=ajustes)

        if fuera:
            return self._abrir(proyecto, componer())
        return self._abrir_dentro(proyecto, t("Ficha · {proyecto}", proyecto=proyecto.nombre), componer)

    def _con_terminal(self, accion, *argumentos):
        try:
            accion(*argumentos)
        except terminales.NoExiste:
            raise Fallo(404, t("Esa terminal ya no está abierta.")) from None
        except terminales.Terminada:
            raise Fallo(409, t("Esa sesión ya terminó.")) from None
        return {"hecho": True}

    def teclear(self, identificador, texto):
        """Las teclas van tal cual a una terminal que el propio panel abrió."""
        return self._con_terminal(self.abiertas.escribir, identificador, texto.encode("utf-8", "replace"))

    def redimensionar(self, identificador, filas, columnas):
        return self._con_terminal(self.abiertas.redimensionar, identificador, filas, columnas)

    def cerrar_terminal(self, identificador):
        hecho = self._con_terminal(self.abiertas.cerrar, identificador)
        self.vigia.soltar(identificador)
        return hecho

    def parar(self):
        """Ninguna sesión sobrevive al panel (se recuperan con «Reanudar»), ni sus ganchos."""
        self.abiertas.cerrar_todas()
        self.vigia.parar()

    def parar_servicios(self):
        """Para los servicios de todos los proyectos. Solo lo usa la demostración: los de verdad siguen
        en marcha al cerrar el panel."""
        for proyecto in config.descubrir(self.configuracion):
            for servicio in self._definidos(proyecto):
                try:
                    self.operador.parar(proyecto, servicio)
                except servicios.Fallo:
                    pass  # no estaba en marcha, o este equipo no tiene systemd

    def _estados(self, proyecto):
        return [self.operador.estado(proyecto, servicio) for servicio in self._definidos(proyecto)]

    def _servicio(self, proyecto, identificador):
        for servicio in self._definidos(proyecto):
            if servicio.id == identificador:
                return servicio
        raise Fallo(404, t("«{proyecto}» no tiene ese servicio en la configuración de ManAgents.", proyecto=proyecto.nombre))

    def servicios(self, nombre):
        return {"servicios": self._estados(self._buscar(nombre))}

    def actuar(self, nombre, identificador, accion):
        """Arranca o para un servicio. La orden sale de la configuración, no de la petición."""
        proyecto = self._buscar(nombre)
        servicio = self._servicio(proyecto, identificador)
        acciones = {  # acción → (quién la hace, qué se dice si falla)
            "arrancar": (self.operador.arrancar, marca("No se pudo arrancar «{servicio}»: {fallo}")),
            "parar": (self.operador.parar, marca("No se pudo parar «{servicio}»: {fallo}")),
        }
        if accion not in acciones:
            raise Fallo(400, t("La acción debe ser «arrancar» o «parar»."))
        if not proyecto.existe:
            raise Fallo(409, t("La carpeta {ruta} no existe. Corrige «ruta» en la ficha.", ruta=proyecto.ruta))
        actuar, no_se_pudo = acciones[accion]
        try:
            resultado = actuar(proyecto, servicio)
        except servicios.Fallo as fallo:
            raise Fallo(500, t(no_se_pudo, servicio=servicio.nombre, fallo=fallo)) from fallo
        return {**resultado, "servicios": self._estados(proyecto)}

    def registro(self, nombre, identificador):
        proyecto = self._buscar(nombre)
        servicio = self._servicio(proyecto, identificador)
        try:
            return {"registro": self.operador.registro(proyecto, servicio)}
        except servicios.Fallo as fallo:
            raise Fallo(500, t("No se pudo leer el registro de «{servicio}»: {fallo}", servicio=servicio.nombre, fallo=fallo)) from fallo

    def _con_agentes(self):
        """Las herramientas que lanzan agentes autónomos; la de siempre, la primera."""
        return [h for h in (self.herramienta, *self.otras.values()) if h.capacidades.agente]

    def _de_agentes(self, nombre):
        """La herramienta de un agente, por su nombre (el que lleva cada agente de la lista)."""
        for herramienta in self._con_agentes():
            if herramienta.nombre == nombre:
                return herramienta
        raise Fallo(400, t("Esa herramienta no lanza agentes en este equipo."))

    def _agentes(self, proyecto):
        if not proyecto.existe:
            return []
        lista = []
        for herramienta in self._con_agentes():
            try:
                suyos = herramienta.listar_agentes(proyecto)
            except FalloDeHerramienta as fallo:
                raise Fallo(500, t("No se pudo preguntar por las sesiones en segundo plano: {fallo}", fallo=fallo)) from fallo
            for agente in suyos:
                agente["herramienta"] = herramienta.nombre
                agente.setdefault("adjuntable", True)
            lista.extend(suyos)
        lista.sort(key=lambda agente: agente["desde"], reverse=True)
        for agente in lista:
            # Una sesión que ya había acabado su turno y se paró después (el tope llega aunque no
            # trabaje) no está «parada sin acabar»: Claude Code la da por parada igual.
            if agente["estado"] == "parado":
                transcripcion = self._transcripcion(agente)
                if transcripcion and transcripcion.turno_acabado:
                    agente.update(estado="terminado", sesion_parada=True)
        return lista

    def _transcripcion(self, agente):
        leer = getattr(self._de_agentes(agente["herramienta"]), "transcripcion_de_agente", None)
        if not (leer and agente.get("sesion")):
            return None
        try:
            return leer(self.configuracion, agente["sesion"])
        except (FalloDeHerramienta, OSError):
            return None

    def _agente(self, proyecto, identificador):
        """Una sesión en segundo plano de este proyecto; las de otros no se tocan desde aquí."""
        for agente in self._agentes(proyecto):
            if agente["id"] == identificador:
                return agente
        raise Fallo(404, t("«{proyecto}» no tiene esa sesión en segundo plano.", proyecto=proyecto.nombre))

    def agentes(self, nombre):
        proyecto = self._buscar(nombre)
        lista = self._agentes(proyecto)
        for agente in lista:
            agente["conservado"] = self._conservado(proyecto, agente) if agente["auto"] else False
            if agente["auto"] and agente["estado"] != "trabajando" and not agente["conservado"]:
                transcripcion = self._transcripcion(agente)
                clave = (self._estado_del_informe(agente), transcripcion.fin if transcripcion else None)
                if self._informes.get(agente["id"]) == clave:
                    continue
                try:
                    self._informe(proyecto, agente)
                    self._informes[agente["id"]] = clave
                except OSError as error:  # que no se pueda guardar no tumba la lista
                    print(t("managents: no se pudo guardar el informe del agente {id}: {error}", id=agente['id'], error=error), file=sys.stderr)
        return {"agentes": lista, "tope": self.configuracion.tope_agente, "modelos": self._opciones_de_agente()}

    def _opciones_de_agente(self):
        """Con qué se puede lanzar: los modelos de cada herramienta, cada uno con la suya. Por defecto,
        el de la herramienta de siempre."""
        opciones = []
        for herramienta in self._con_agentes():
            for opcion in herramienta.opciones_de_modelo(self.configuracion):
                defecto = opcion["defecto"] and herramienta is self.herramienta
                opciones.append({**opcion, "herramienta": herramienta.nombre, "defecto": defecto})
        return opciones

    def lanzar_agente(self, nombre, linea, texto, modelo=None, herramienta=None):
        """Lanza el agente autónomo sobre una tarea `#auto`, que se lee de la bóveda; con la herramienta
        de siempre si no se dice otra."""
        herramienta = self.herramienta if herramienta is None else self._de_agentes(herramienta)
        if modelo is not None and modelo not in herramienta.modelos:
            raise Fallo(400, t("Ese modelo no está entre los que puede usar el agente."))
        proyecto = self._con_ficha(nombre)
        if not proyecto.existe:
            raise Fallo(409, t("La carpeta {ruta} no existe. Corrige «ruta» en la ficha.", ruta=proyecto.ruta))
        tareas = self._tareas(proyecto)
        candidatas = [tarea for tarea in tareas if tarea.texto == texto and tarea.linea == linea] or [
            tarea for tarea in tareas if tarea.texto == texto
        ]
        if len(candidatas) != 1:
            raise Fallo(409, t("Esa tarea ya no está en Tareas.md. Se ha vuelto a cargar la lista."))
        (tarea,) = candidatas
        if tarea.hecha or not tarea.auto:
            raise Fallo(409, t("El agente solo toma tareas abiertas marcadas con #auto."))
        try:
            lanzado = herramienta.lanzar_agente(proyecto, self.configuracion, tarea, modelo=modelo)
        except FalloDeHerramienta as fallo:
            raise Fallo(500, t("No se pudo lanzar el agente: {fallo}", fallo=fallo)) from fallo
        # Qué ficheros son de este lanzamiento: con eso se encuentra después su informe.
        informe.apuntar(
            self.configuracion.datos,
            lanzado["id"],
            {
                "proyecto": proyecto.nombre,
                "herramienta": herramienta.nombre,
                "tarea": agentes.titulo(tarea.texto),
                "lanzado": datetime.now().astimezone().isoformat(timespec="seconds"),
                "tope": lanzado["tope"],
                "modelo": lanzado.get("modelo"),
                "afirmaciones": lanzado.get("afirmaciones"),
                "informe": lanzado.get("informe"),
            },
        )
        return {**lanzado, "agentes": self._agentes(proyecto)}

    def actuar_sobre_agente(self, nombre, identificador, accion):
        if accion not in ("parar", "adjuntar", "conservar", "borrar"):
            raise Fallo(400, t("La acción debe ser «lanzar», «parar», «adjuntar», «conservar» o «borrar»."))
        proyecto = self._buscar(nombre)
        agente = self._agente(proyecto, identificador)
        if accion == "conservar":
            return self._conservar(proyecto, agente)
        if accion == "borrar":
            return self._borrar_agente(proyecto, agente)
        herramienta = self._de_agentes(agente["herramienta"])
        try:
            if accion == "parar":
                herramienta.parar_agente(proyecto, agente["id"])
                momento = datetime.now().astimezone().isoformat(timespec="seconds")
                informe.anotar_parada(self.configuracion.datos, agente["id"], momento)
                return {"agentes": self._agentes(proyecto)}
            orden = herramienta.orden_de_adjuntar(agente["id"])
        except FalloDeHerramienta as fallo:
            if accion == "parar":
                raise Fallo(500, t("No se pudo parar la sesión: {fallo}", fallo=fallo)) from fallo
            raise Fallo(500, t("No se pudo adjuntar la sesión: {fallo}", fallo=fallo)) from fallo
        return self._abrir(proyecto, orden)

    def _borrar_agente(self, proyecto, agente):
        """Quita la sesión en segundo plano, su worktree (con `claude rm`) y su conversación. Lo conservado
        en `Informes/` se queda; el borrador y las afirmaciones, no. Uno que ya terminó pero sigue vivo
        se para antes; uno que trabaja, no se toca."""
        if agente["estado"] == "trabajando":
            raise Fallo(409, t("El agente sigue trabajando: páralo antes de borrarlo."))
        herramienta = self._de_agentes(agente["herramienta"])
        de_agentes = getattr(herramienta, "sesiones_de_agentes", None)
        if de_agentes:  # que su coste quede en el libro antes de que desaparezca su conversación
            self.volcar(proyecto, de_agentes(proyecto, self.configuracion))
        try:
            if agente["vivo"]:
                herramienta.parar_agente(proyecto, agente["id"])
            herramienta.borrar_agente(proyecto, agente["id"], agente.get("rama"))
        except FalloDeHerramienta as fallo:
            raise Fallo(409, t("No se pudo borrar el agente: {fallo}", fallo=fallo)) from fallo
        apunte = informe.leer_apunte(self.configuracion.datos, agente["id"]) or {}
        try:
            if agente.get("sesion"):
                herramienta.borrar_sesion(proyecto, self.configuracion, agente["sesion"])
            informe.borrador(self.configuracion.datos, agente["id"]).unlink(missing_ok=True)
            if apunte.get("afirmaciones"):
                Path(apunte["afirmaciones"]).unlink(missing_ok=True)
        except (OSError, FalloDeHerramienta) as error:
            raise Fallo(500, t("Se quitó el agente, pero no su conversación: {error}", error=getattr(error, 'strerror', None) or error)) from error
        self._informes.pop(agente["id"], None)
        return {"agentes": self._agentes(proyecto)}

    def _estado_del_informe(self, agente):
        return "parado" if agente.get("sesion_parada") else agente["estado"]

    def _ruta_del_informe(self, proyecto, agente, apunte):
        """Dónde va al conservarlo: la que se le dio al lanzarlo o, si es de antes, una con su fecha de inicio."""
        if not proyecto.notas:
            return None
        if apunte.get("informe"):
            return Path(apunte["informe"])
        momento = informe.segundos_de(agente.get("desde"))
        nombre = (agente.get("rama") or "").removeprefix("worktree-") or agente["id"]
        cuando = datetime.fromtimestamp(momento) if momento is not None else datetime.now()
        worktree = f"{nombre}-{agente['id']}"
        return informe.rutas(proyecto.notas, self.configuracion.datos, proyecto.nombre, worktree, cuando)[1]

    def _conservado(self, proyecto, agente):
        apunte = informe.leer_apunte(self.configuracion.datos, agente["id"]) or {}
        ruta = self._ruta_del_informe(proyecto, agente, apunte)
        return bool(ruta) and informe.conservado(boveda.leer(ruta))

    def _informe(self, proyecto, agente):
        """(texto, estado): `conservado` (el de la bóveda, que ya no cambia), `trabajando` (calculado al
        vuelo), `borrador` (en los datos de ManAgents; no se rehace mientras ni su estado, ni su sesión,
        ni el idioma cambien, y si su sesión ya no está se queda el que había) o `guardado` (uno que dejó en la bóveda
        el ManAgents de antes, cuando ya no queda de dónde rehacerlo)."""
        apunte = informe.leer_apunte(self.configuracion.datos, agente["id"]) or {}
        definitivo = self._ruta_del_informe(proyecto, agente, apunte)
        en_la_boveda = boveda.leer(definitivo) if definitivo else ""
        if informe.conservado(en_la_boveda):
            return en_la_boveda, "conservado"
        transcripcion = self._transcripcion(agente)
        estado = self._estado_del_informe(agente)
        trabajando = agente["estado"] == "trabajando"
        borrador = None if trabajando else informe.borrador(self.configuracion.datos, agente["id"])
        if borrador is not None:
            previo = boveda.leer(borrador)
            cabecera = boveda.leer_cabecera(previo)[0]
            hecho_con = (cabecera.get("estado"), cabecera.get("fin"), cabecera.get("idioma", idioma.ORIGEN))
            if previo and (transcripcion is None or hecho_con == (estado, transcripcion.fin or "", idioma.actual())):
                return previo, "borrador"
            if transcripcion is None and en_la_boveda:
                return en_la_boveda, "guardado"
        rama = agente.get("rama") or (transcripcion.rama if transcripcion else None)
        worktree = transcripcion.worktree if transcripcion and transcripcion.worktree else None
        if worktree is None and rama and rama.startswith("worktree-"):
            worktree = str(Path(proyecto.ruta) / ".claude" / "worktrees" / rama.removeprefix("worktree-"))
        fin = informe.segundos_de(transcripcion.fin) if transcripcion else None
        hechos_de_git = informe.de_git(
            proyecto.ruta, transcripcion.base if transcripcion else None, rama, worktree, None if fin is None else fin + 120
        )
        if not trabajando:
            self._apuntar_en_bitacora(proyecto, agente, fin, hechos_de_git)
        afirmaciones, pendientes, problema = informe.leer_afirmaciones(apunte.get("afirmaciones"))
        de_la_tarea = [tarea for tarea in self._tareas(proyecto) if agentes.titulo(tarea.texto) == agente["tarea"]]
        # La bitácora nombra el informe por su nombre en la bóveda aunque aún no esté allí.
        nombrado = Path(apunte["informe"]).name if apunte.get("informe") else None
        texto = informe.componer(
            informe.Datos(
                agente=agente["id"],
                proyecto=proyecto.nombre,
                tarea=agente["tarea"],
                estado=estado,
                tope=apunte.get("tope") or self.configuracion.tope_agente,
                transcripcion=transcripcion,
                rama=hechos_de_git,
                afirmaciones=afirmaciones,
                pendientes=pendientes,
                problema=problema,
                worktree=worktree,
                boveda=str(self.configuracion.boveda),
                bitacora=str(proyecto.notas / "Bitacora.md") if proyecto.notas else "",
                tarea_ahora=de_la_tarea[-1] if de_la_tarea else None,
                a_mano=bool(apunte.get("parado_a_mano")),
                guardado=nombrado or (definitivo.name if definitivo is not None and not trabajando else None),
                sesion=agente.get("sesion"),
                generado=datetime.now().strftime("%Y-%m-%d %H:%M"),
                ruta_de_afirmaciones=apunte.get("afirmaciones"),
            )
        )
        if borrador is not None:
            informe.guardar(borrador, texto)
        return texto, "trabajando" if trabajando else "borrador"

    def _apuntar_en_bitacora(self, proyecto, agente, fin, rama):
        """Escribe, una sola vez, la entrada de un agente que ya no trabaja, con lo que dejó para ella. La escribe
        ManAgents y no el agente: varios a la vez leían el fichero y lo reescribían entero, y se perdían entradas."""
        datos = self.configuracion.datos
        with self._bitacora:
            apunte = informe.leer_apunte(datos, agente["id"]) or {}
            hecho, pregunta = informe.leer_entrada(apunte.get("afirmaciones"))
            if not (proyecto.notas and apunte.get("informe") and (hecho or pregunta)) or apunte.get("en_la_bitacora"):
                return
            bitacora = proyecto.notas / "Bitacora.md"
            if Path(apunte["informe"]).name not in boveda.leer(bitacora):  # un agente puede haberla escrito él
                cuando = datetime.now() if fin is None else datetime.fromtimestamp(fin)
                fecha = cuando.strftime("%Y-%m-%d")
                boveda.anadir_a_bitacora(
                    bitacora, informe.entrada(fecha, agente["tarea"], hecho, pregunta, apunte["informe"], rama)
                )
            informe.anotar_entrada(datos, agente["id"])

    def _en_la_boveda(self, proyecto, ruta):
        try:
            return str(Path(ruta).relative_to(proyecto.notas))
        except ValueError:
            return str(ruta)

    def _conservar(self, proyecto, agente):
        """Deja en `Informes/` del proyecto el informe del agente y su registro de ahora: el usuario lo
        ha dado por bueno. Solo de los que lanza ManAgents y ya no trabajan; conservado, no cambia."""
        if not proyecto.notas:
            raise Fallo(409, t("«{proyecto}» todavía no tiene ficha en la bóveda.", proyecto=proyecto.nombre))
        if not agente["auto"]:
            raise Fallo(409, t("Solo se conservan los informes de los agentes que lanza ManAgents."))
        if agente["estado"] == "trabajando":
            raise Fallo(409, t("El agente sigue trabajando: su informe aún puede cambiar. Espera a que acabe."))
        try:
            texto, estado = self._informe(proyecto, agente)
            apunte = informe.leer_apunte(self.configuracion.datos, agente["id"]) or {}
            ruta = self._ruta_del_informe(proyecto, agente, apunte)
            if estado != "conservado":
                registro = self.registro_de_agente(proyecto.nombre, agente["id"], agente)["registro"]
                informe.conservar(ruta, texto, registro or t("La conversación ya no estaba: no queda registro.\n"), datetime.now())
                informe.borrador(self.configuracion.datos, agente["id"]).unlink(missing_ok=True)
        except OSError as error:
            raise Fallo(500, t("No se pudo conservar el informe: {error}", error=error.strerror or error)) from error
        return {"conservado": self._en_la_boveda(proyecto, ruta), "agentes": self.agentes(proyecto.nombre)["agentes"]}

    def informe_de_agente(self, nombre, identificador):
        proyecto = self._buscar(nombre)
        try:
            agente = self._agente(proyecto, identificador)
        except Fallo:
            return self._informe_sin_agente(proyecto, identificador)
        if not agente["auto"]:
            raise Fallo(409, t("Solo tienen informe los agentes que lanza ManAgents."))
        try:
            texto, estado = self._informe(proyecto, agente)
        except OSError as error:
            raise Fallo(500, t("No se pudo guardar el informe: {error}", error=error.strerror or error)) from error
        return self._respuesta_de_informe(proyecto, agente, texto, estado)

    def _respuesta_de_informe(self, proyecto, agente, texto, estado):
        apunte = informe.leer_apunte(self.configuracion.datos, agente["id"]) or {}
        en_la_boveda = estado in ("conservado", "guardado")
        ruta = self._ruta_del_informe(proyecto, agente, apunte) if en_la_boveda else None
        return {
            "informe": informe.sin_cabecera(texto),
            "estado": estado,
            "guardado": self._en_la_boveda(proyecto, ruta) if ruta else None,
        }

    def _informe_sin_agente(self, proyecto, identificador):
        """El de un agente que ya no está en la lista (se borró con `claude rm`): su borrador o el
        conservado, si ManAgents lo lanzó para este proyecto."""
        apunte = informe.leer_apunte(self.configuracion.datos, identificador) if agentes._ID.fullmatch(identificador) else None
        if not apunte or apunte.get("proyecto") != proyecto.nombre:
            raise Fallo(404, t("«{proyecto}» no tiene esa sesión en segundo plano.", proyecto=proyecto.nombre))
        agente = {"id": identificador, "estado": "desconocido"}
        conservado = boveda.leer(Path(apunte["informe"])) if apunte.get("informe") else ""
        if informe.conservado(conservado):
            return self._respuesta_de_informe(proyecto, agente, conservado, "conservado")
        borrador = boveda.leer(informe.borrador(self.configuracion.datos, identificador))
        if not borrador:
            raise Fallo(404, t("Ese agente no dejó informe."))
        return self._respuesta_de_informe(proyecto, agente, borrador, "borrador")

    def informe_guardado(self, nombre, fichero, registro=False):
        proyecto = self._con_ficha(nombre)
        if registro:
            texto = informe.leer_registro(proyecto.notas, fichero)
            if texto is None:
                raise Fallo(404, t("Ese informe no tiene registro conservado."))
            return {"registro": texto}
        texto = informe.leer_guardado(proyecto.notas, fichero)
        if texto is None:
            raise Fallo(404, t("No hay ningún informe con ese nombre en este proyecto."))
        return {
            "informe": informe.sin_cabecera(texto),
            "estado": "conservado" if informe.conservado(texto) else "guardado",
            "guardado": f"{informe.CARPETA}/{fichero}",
        }

    def registro_de_agente(self, nombre, identificador, agente=None):
        agente = agente or self._agente(self._buscar(nombre), identificador)
        if not agente["sesion"]:
            return {"registro": ""}
        try:
            herramienta = self._de_agentes(agente["herramienta"])
            return {"registro": herramienta.registro_de_agente(self.configuracion, agente["sesion"])}
        except FalloDeHerramienta as fallo:
            raise Fallo(500, t("No se pudo leer lo que hizo la sesión: {fallo}", fallo=fallo)) from fallo


def _traducir_pagina(contenido):
    """`index.html` con sus `{{textos}}` en el idioma de ahora: así no se ve primero en otro."""

    def traducido(hueco):
        texto = hueco[1].decode()
        return html.escape(idioma.actual() if texto == "idioma" else t(texto)).encode()

    return _HUECO_DE_PAGINA.sub(traducido, contenido)


def _textos():
    """El catálogo del idioma de ahora y lo que hace falta para usarlo, para la página y para la aplicación."""
    ahora = idioma.actual()
    return {
        "IDIOMA": ahora,
        "REGION": idioma.IDIOMAS[ahora].region,
        "IDIOMAS": {codigo: uno.nombre for codigo, uno in idioma.IDIOMAS.items()},
        "TEXTOS": idioma.catalogo(ahora),
        "CAMPOS_DE_BITACORA": {campo: idioma.en_todos(campo) for campo in CAMPOS_DE_BITACORA},
        "ENCARGOS": idioma.en_todos("Encargo:"),  # cómo empieza un encargo en un registro de cualquier idioma
    }


def _textos_de_la_pagina():
    """El módulo que importa `idioma.js`. Va sin llave, como los demás ficheros: solo lleva textos del repo."""
    return "".join(
        f"export const {nombre} = {json.dumps(valor, ensure_ascii=False)};\n" for nombre, valor in _textos().items()
    ).encode()


def _campo(datos, clave, tipo):
    valor = datos.get(clave)
    if not isinstance(valor, tipo) or isinstance(valor, bool) != (tipo is bool) or valor == "":
        raise Fallo(400, t("Falta «{clave}» o no tiene el tipo esperado.", clave=clave))
    return valor


class Manejador(BaseHTTPRequestHandler):
    server_version = "ManAgents"

    def do_GET(self):
        self._atender("GET")

    def do_POST(self):
        self._atender("POST")

    def log_message(self, formato, *argumentos):
        pass

    def handle(self):
        """La página puede cortar la conexión cuando quiera: al recargar, al cerrar la pestaña o si
        el navegador abandona una petición que aún espera. Entonces leer o escribir en ella falla y
        no hay a quién contestar, y no es un fallo de ManAgents: no se cuenta en su terminal.

        Lo que falla dentro del panel no llega hasta aquí (`_atender` lo recoge y responde 500), así
        que un corte de conexión a esta altura es siempre el de la página.
        """
        try:
            super().handle()
        except ConnectionError:
            self.close_connection = True

    def _atender(self, metodo):
        if self.headers.get("Host") not in self.server.hosts:
            return self._json(403, {"error": t("Host no permitido.")})
        origen = self.headers.get("Origin")
        if origen is not None and origen not in self.server.origenes:
            return self._json(403, {"error": t("Origen no permitido.")})

        partes = urlsplit(self.path)
        if not partes.path.startswith("/api/"):
            return self._estatico(partes.path) if metodo == "GET" else self._json(405, {"error": t("Solo GET.")})

        recibido = self.headers.get("X-ManAgents-Token", "").encode("latin-1", "replace")
        if not hmac.compare_digest(recibido, self.server.token.encode()):
            return self._json(403, {"error": t("Falta el token de este arranque.")})
        self._recordar_tamano_del_hueco()
        if metodo == "GET" and partes.path == "/api/terminales/flujo":
            return self._flujo()
        # Solo se recoge lo que falla al preparar la respuesta; si al enviarla la página ya no
        # está, eso no es un fallo del panel y lo trata `handle`.
        try:
            estado, datos = 200, self._api(metodo, partes)
        except Fallo as fallo:
            estado, datos = fallo.estado, {"error": fallo.mensaje}
        except Exception:
            traceback.print_exc()
            estado, datos = 500, {"error": t("Error interno de ManAgents. El detalle está en su terminal.")}
        self._json(estado, datos)

    def _recordar_tamano_del_hueco(self):
        """La página dice cuánto mide el hueco de su terminal (`filas,columnas`) en cada petición.

        Así la sesión que se abra nace con ese tamaño. Un valor roto se ignora: no es un fallo.
        """
        try:
            filas, columnas = (int(parte) for parte in self.headers.get("X-ManAgents-Tamano", "").split(","))
        except ValueError:
            return
        self.server.panel.abiertas.recordar_tamano(filas, columnas)

    def _api(self, metodo, partes):
        panel = self.server.panel
        if metodo == "GET":
            if partes.path == "/api/proyectos":
                return panel.proyectos()
            if partes.path == "/api/cuota":
                return panel.cuotas()
            if partes.path == "/api/coste":
                return panel.costes()
            if partes.path == "/api/textos":
                return {nombre.lower(): valor for nombre, valor in _textos().items()}
            consulta = {clave: valores[0] for clave, valores in parse_qs(partes.query).items()}
            if partes.path == "/api/proyecto":
                return panel.proyecto(_campo(consulta, "nombre", str))
            if partes.path == "/api/archivadas":
                return panel.archivadas(_campo(consulta, "nombre", str))
            if partes.path == "/api/baja":
                return panel.revisar_baja(_campo(consulta, "nombre", str))
            if partes.path == "/api/reglas":
                return panel.revisar_reglas(_campo(consulta, "nombre", str))
            if partes.path == "/api/servicios":
                return panel.servicios(_campo(consulta, "nombre", str))
            if partes.path == "/api/registro":
                return panel.registro(_campo(consulta, "nombre", str), _campo(consulta, "servicio", str))
            if partes.path == "/api/agentes":
                return panel.agentes(_campo(consulta, "nombre", str))
            if partes.path == "/api/agente":
                return panel.registro_de_agente(_campo(consulta, "nombre", str), _campo(consulta, "id", str))
            if partes.path == "/api/informe":
                if "fichero" in consulta:
                    return panel.informe_guardado(
                        _campo(consulta, "nombre", str), _campo(consulta, "fichero", str), registro=consulta.get("registro") == "1"
                    )
                return panel.informe_de_agente(_campo(consulta, "nombre", str), _campo(consulta, "id", str))
            raise Fallo(404, t("No existe."))

        datos = self._cuerpo()
        if partes.path == "/api/terminal":
            return self._terminal(panel, datos)
        if partes.path == "/api/idioma":
            return panel.elegir_idioma(_campo(datos, "idioma", str))
        proyecto = _campo(datos, "proyecto", str)
        if partes.path == "/api/tarea":
            return panel.marcar_tarea(
                proyecto, _campo(datos, "linea", int), _campo(datos, "texto", str), _campo(datos, "hecha", bool)
            )
        if partes.path == "/api/archivar":
            return panel.archivar(proyecto)
        if partes.path == "/api/borrar":
            return panel.borrar_sesion(proyecto, _campo(datos, "sesion", str))
        if partes.path == "/api/sesion":
            reanudar = _campo(datos, "reanudar", str) if "reanudar" in datos else None
            herramienta = _campo(datos, "herramienta", str) if "herramienta" in datos else None
            return panel.abrir_sesion(
                proyecto, reanudar, fuera=datos.get("fuera") is True, herramienta=herramienta,
                continuar=datos.get("continuar") is True,
            )
        if partes.path == "/api/proyecto":
            tarea = _campo(datos, "tarea", str) if datos.get("tarea") else ""
            return panel.crear_proyecto(proyecto, _campo(datos, "resumen", str), tarea)
        if partes.path == "/api/baja":
            return panel.borrar_proyecto(proyecto, _campo(datos, "confirmacion", str))
        if partes.path == "/api/reglas":
            return panel.activar_reglas(proyecto)
        if partes.path == "/api/regla":
            return panel.encender_regla(proyecto, _campo(datos, "regla", str))
        if partes.path == "/api/definir":
            return panel.definir_proyecto(proyecto)
        if partes.path == "/api/ficha":
            return panel.crear_ficha(proyecto, fuera=datos.get("fuera") is True)
        if partes.path == "/api/servicio":
            return panel.actuar(proyecto, _campo(datos, "servicio", str), _campo(datos, "accion", str))
        if partes.path == "/api/agente":
            if _campo(datos, "accion", str) == "lanzar":
                modelo = _campo(datos, "modelo", str) if datos.get("modelo") is not None else None
                herramienta = _campo(datos, "herramienta", str) if datos.get("herramienta") is not None else None
                return panel.lanzar_agente(
                    proyecto, _campo(datos, "linea", int), _campo(datos, "texto", str), modelo=modelo, herramienta=herramienta
                )
            return panel.actuar_sobre_agente(proyecto, _campo(datos, "id", str), datos["accion"])
        raise Fallo(404, t("No existe."))

    @staticmethod
    def _terminal(panel, datos):
        """Teclas, tamaño o cierre de una terminal abierta. El identificador lo emitió el servidor."""
        identificador = _campo(datos, "id", str)
        accion = datos.get("accion")
        if accion == "teclas":
            return panel.teclear(identificador, _campo(datos, "datos", str))
        if accion == "tamano":
            filas, columnas = _campo(datos, "filas", int), _campo(datos, "columnas", int)
            if not (FILAS[0] <= filas <= FILAS[1] and COLUMNAS[0] <= columnas <= COLUMNAS[1]):
                raise Fallo(400, t("Ese tamaño no es el de una terminal."))
            return panel.redimensionar(identificador, filas, columnas)
        if accion == "cerrar":
            return panel.cerrar_terminal(identificador)
        raise Fallo(400, t("La acción debe ser «teclas», «tamano» o «cerrar»."))

    def _flujo(self):
        """Flujo que no se cierra: una línea JSON por suceso de las terminales abiertas.

        Empieza con la foto de lo que hay. Si la página se va o deja de leer, la escritura falla
        y se la retira; el latido hace que eso se note aunque no pase nada en las terminales.
        Si se atrasa demasiado, las terminales le cortan y aquí se cierra: la página vuelve a
        pedir el flujo y recibe una foto nueva.
        """
        abiertas = self.server.panel.abiertas
        self.close_connection = True
        self.connection.settimeout(ESPERA_DE_ENVIO)
        cola = abiertas.suscribir()
        try:
            self.send_response(200)
            self._cabeceras("application/x-ndjson; charset=utf-8")
            self.send_header("Connection", "close")
            self.end_headers()
            while True:
                try:
                    suceso = cola.get(timeout=LATIDO)
                except queue.Empty:
                    suceso = {"t": "latido"}
                if suceso["t"] == "corte":
                    break
                self.wfile.write(json.dumps(suceso, ensure_ascii=False).encode() + b"\n")
        except OSError:
            pass
        finally:
            abiertas.desuscribir(cola)

    def _cuerpo(self):
        try:
            longitud = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise Fallo(400, t("Content-Length no válido.")) from None
        if not 0 < longitud <= CUERPO_MAXIMO:
            raise Fallo(400, t("El cuerpo falta o es demasiado grande."))
        try:
            crudo = self.rfile.read(longitud)
        except ConnectionError:
            # La página se fue a medias: la respuesta no le llegará, y `handle` no se queja.
            raise Fallo(400, t("La conexión se cortó antes de que llegara el cuerpo.")) from None
        try:
            datos = json.loads(crudo)
        except ValueError:
            raise Fallo(400, t("El cuerpo no es JSON.")) from None
        if not isinstance(datos, dict):
            raise Fallo(400, t("El cuerpo debe ser un objeto JSON."))
        return datos

    def _estatico(self, ruta):
        if ruta == "/textos.js":
            return self._responder(200, TIPOS[".js"], _textos_de_la_pagina())
        if ruta not in ESTATICOS:
            return self._json(404, {"error": t("No existe.")})
        fichero, tipo = ESTATICOS[ruta]
        contenido = fichero.read_bytes()
        self._responder(200, tipo, _traducir_pagina(contenido) if fichero.suffix == ".html" else contenido)

    def _json(self, estado, datos):
        self._responder(estado, "application/json; charset=utf-8", json.dumps(datos, ensure_ascii=False).encode())

    def _responder(self, estado, tipo, contenido):
        self.send_response(estado)
        self._cabeceras(tipo)
        self.send_header("Content-Length", str(len(contenido)))
        self.end_headers()
        self.wfile.write(contenido)

    def _cabeceras(self, tipo):
        self.send_header("Content-Type", tipo)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", POLITICA)


def crear_servidor(panel, token, puerto=0):
    servidor = ThreadingHTTPServer(("127.0.0.1", puerto), Manejador)
    servidor.daemon_threads = True
    puerto = servidor.server_address[1]
    servidor.panel = panel
    servidor.token = token
    servidor.hosts = {f"127.0.0.1:{puerto}", f"localhost:{puerto}"}
    servidor.origenes = {f"http://{host}" for host in servidor.hosts}
    return servidor


def main(argumentos=None):
    idioma.poner(idioma.del_sistema())
    argumentos = sys.argv[1:] if argumentos is None else argumentos
    if argumentos[:1] == ["reglas"]:
        try:
            configuracion = config.cargar()
        except config.ConfiguracionInvalida as error:
            sys.exit(f"managents: {error}")
        idioma.poner(idioma.recordado(configuracion.datos) or idioma.actual())
        sys.exit(reglas.main(argumentos[1:], configuracion))
    analizador = argparse.ArgumentParser(prog="managents", description=t("Panel local para gestionar proyectos."))
    analizador.add_argument("--puerto", "--port", type=int, default=0, help=t("puerto en 127.0.0.1 (por defecto, uno libre)"))
    analizador.add_argument("--no-abrir", "--no-open", action="store_true", help=t("no abrir el navegador"))
    analizador.add_argument(
        "--demo", action="store_true", help=t("probarlo con proyectos inventados, en una carpeta que se borra al salir")
    )
    analizador.add_argument(
        "--escritorio", "--desktop", action="store_true", help=t("lo arranca la aplicación de escritorio: no abre el navegador")
    )
    analizador.add_argument(
        "--encuentro", "--rendezvous", type=Path, metavar="FICHERO",
        help=t("fichero donde apuntar el puerto y la llave para la aplicación de escritorio")
    )
    opciones = analizador.parse_args(argumentos)

    if opciones.escritorio:
        # La aplicación lo para con un `kill`: que cierre las sesiones igual que con Ctrl+C.
        signal.signal(signal.SIGTERM, signal.default_int_handler)

    if opciones.demo:
        # Cerrar la ventana de la terminal o un `kill` también tienen que limpiar, como Ctrl+C.
        for senal in (signal.SIGTERM, signal.SIGHUP):
            signal.signal(senal, signal.default_int_handler)
        with tempfile.TemporaryDirectory(prefix="managents-demo-", ignore_cleanup_errors=True) as raiz:
            configuracion, claude = demo.preparar(raiz, datetime.now().astimezone())
            print(t("Demostración: los proyectos, las sesiones y los costes son inventados."))
            _servir(opciones, configuracion, claude, [], al_salir=lambda panel: panel.parar_servicios())
        return

    try:
        configuracion = config.cargar()
    except config.ConfiguracionInvalida as error:
        sys.exit(f"managents: {error}")
    idioma.poner(idioma.recordado(configuracion.datos) or idioma.actual())
    reglas.refrescar(configuracion)
    detectadas, avisos = detectar.detectar(configuracion)
    for aviso in avisos:
        print(f"managents: {aviso}", file=sys.stderr)
    opciones.encuentro = opciones.encuentro or encuentro.ruta()
    _servir(opciones, configuracion, shutil.which("claude") or "claude", detectadas)


def _publicar(opciones, puerto, token):
    """Se apunta para la aplicación de escritorio. La demostración, solo si se le dice dónde: no es la de nadie."""
    if not opciones.encuentro:
        return None
    datos = {
        "puerto": puerto, "llave": token, "pid": os.getpid(), "escritorio": opciones.escritorio,
        "contrato": encuentro.CONTRATO,
    }
    try:
        return encuentro.publicar(opciones.encuentro, datos)
    except OSError as error:
        print(t("managents: la aplicación de escritorio no podrá encontrarlo: {error}", error=error), file=sys.stderr)
        return None


def _servir(opciones, configuracion, claude, detectadas, al_salir=None):
    token = secrets.token_urlsafe(32)
    panel = Panel(configuracion, claude=claude, detectadas=detectadas)
    servidor = crear_servidor(panel, token, opciones.puerto)
    retirar = _publicar(opciones, servidor.server_address[1], token)
    if opciones.escritorio and not retirar:
        # Otro se ha apuntado antes: la aplicación usará ese, y este se quedaría en marcha sin que nadie lo viera.
        servidor.server_close()
        sys.exit(t("managents: ya hay uno en marcha para la aplicación de escritorio."))
    panel.volcar_todo()
    panel.precalentar()
    direccion = f"http://127.0.0.1:{servidor.server_address[1]}/#t={token}"
    print(t("ManAgents en marcha. Ábrelo con este enlace (vale hasta que lo pares con Ctrl+C):\n\n  {direccion}\n", direccion=direccion), flush=True)
    if not (opciones.no_abrir or opciones.escritorio):
        webbrowser.open(direccion)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print(t("\nManAgents parado."))
    finally:
        if retirar:
            retirar()
        panel.parar()
        if al_salir:
            al_salir(panel)
        servidor.server_close()
