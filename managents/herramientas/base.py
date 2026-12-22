"""Lo que el panel pide a una herramienta de agentes (Claude Code, y las que vengan).

Cada herramienta es una clase con estas piezas. No hay clase base que heredar: el panel solo
llama a lo que está aquí, y `Capacidades` dice qué de todo esto ofrece de verdad esa herramienta.

    nombre, capacidades, modelos          datos fijos (`modelos`: los que admite el agente autónomo)
    entorno_de_sesion()                   el entorno de lo que se lanza
    carpeta_de_sesiones(proyecto, conf)   dónde guarda la herramienta las sesiones del proyecto
    listar_sesiones(proyecto, conf)       las sesiones del proyecto (`sesiones.Sesion`, con su `herramienta`),
                                          de la más reciente a la más antigua; solo si `listar_sesiones`
    orden_de_sesion(proyecto, conf, resumen, hoy, reanudar=None, nueva=None, ajustes=None)
    orden_de_ficha(proyecto, conf, ajustes=None)
    orden_de_definir(proyecto, conf, resumen, hoy, nueva=None, ajustes=None)
                                          la sesión que pregunta y completa las notas de un proyecto recién creado
    preparar_ganchos(conf)                (ajustes, avisos) de «En vivo»; solo si `en_vivo`
    listar_agentes(proyecto), lanzar_agente(proyecto, conf, tarea, modelo=None),
    parar_agente(proyecto, id), registro_de_agente(conf, sesion), orden_de_adjuntar(id),
    opciones_de_modelo(conf)              solo si `agente`. `lanzar_agente` devuelve `id`, `tope`, `modelo` y las
                                          rutas `afirmaciones` (lo que se le pide escribir al acabar) e `informe`;
                                          cada agente de `listar_agentes` puede decir `adjuntable` (si no, se adjunta)
    transcripcion_de_agente(conf, sesion) `managents.informe.Transcripcion` de lo que hizo, o None si ya no está;
                                          solo si `agente` (de ella sale su informe)
    sesiones_de_agentes(proyecto, conf)   las de sus agentes autónomos, solo para el libro de coste (no se
                                          listan); si no la tiene, no se anotan
    cuota(conf, ahora)                    `managents.cuota.Cuota`; solo si `cuota`
    borrar_sesion(proyecto, conf, sesion) borra una conversación del proyecto o de sus agentes; devuelve si
                                          estaba; solo si `borrar`
    borrar_agente(proyecto, id, rama)     quita la sesión en segundo plano y su worktree; solo si `agente` y `borrar`
    orden_de_precalentar()                si la tiene y `en_vivo`: orden que ManAgents corre al arrancar para que
                                          la primera sesión no espere a instalar lo de sus plugins

Todo fallo que haya que contar a quien mira el panel se lanza como `FalloDeHerramienta`, con el
motivo en palabras.
"""

from dataclasses import dataclass


class FalloDeHerramienta(Exception):
    """Algo que no ha salido, con el motivo en palabras para quien mira el panel."""


@dataclass(frozen=True)
class Capacidades:
    """Qué ofrece una herramienta. El panel enseña solo lo que está a True."""

    reanudar: bool
    nombrar: bool
    listar_sesiones: bool
    uso: bool  # contexto y coste de cada sesión
    en_vivo: bool
    agente: bool
    continuar_ultima: bool = False  # retomar la última sesión de la carpeta, sin elegirla de una lista
    cuota: bool = False  # sabe decir lo que queda de la ventana de 5 horas y la semanal: `cuota(conf, ahora)`
    borrar: bool = False  # borra sus conversaciones: `borrar_sesion(proyecto, conf, sesion)`
