"""Dónde está el ManAgents en marcha, para que la aplicación de escritorio lo encuentre.

El navegador recibe el puerto y la llave en su enlace; la aplicación no tiene quién se lo pase. Se apuntan en un
fichero que solo lee esta cuenta, en la carpeta de la sesión (`$XDG_RUNTIME_DIR`), que está en memoria y desaparece al
cerrarla.

El servidor tiene el fichero cerrado con `flock` mientras vive: con dos en marcha se encuentra siempre el primero, y
si muere sin despedirse el cerrojo se suelta solo. Por eso el fichero no se borra al acabar, se vacía: entre borrarlo y
volver a crearlo cabrían dos cerrojos a la vez.
"""

import fcntl
import json
import os
from pathlib import Path


# Va también en `escritorio/src/encuentro.rs`: si no es el mismo, la aplicación no se conecta y dice cuál de los dos hay que
# actualizar. Se sube en los dos al cambiar algo de lo que se dicen que el otro, sin actualizar, no entendería.
CONTRATO = 1


def carpeta(entorno=None):
    """La de los ficheros de esta sesión, o None si el sistema no da ninguna."""
    base = (os.environ if entorno is None else entorno).get("XDG_RUNTIME_DIR")
    return Path(base) / "managents" if base else None


def ruta(entorno=None):
    donde = carpeta(entorno)
    return donde / "panel.json" if donde else None


def publicar(fichero, datos):
    """Apunta `datos` y devuelve con qué retirarlos, o None si ya hay otro ManAgents apuntado."""
    fichero = Path(fichero)
    fichero.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    abierto = os.open(fichero, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(abierto, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(abierto)
        return None
    os.fchmod(abierto, 0o600)  # uno que ya estuviera puede tener otros permisos
    os.ftruncate(abierto, 0)
    os.write(abierto, json.dumps(datos).encode())

    def retirar():
        os.ftruncate(abierto, 0)
        os.close(abierto)

    return retirar
