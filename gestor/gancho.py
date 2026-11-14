"""Lo que ejecuta cada gancho de Claude Code en una sesión abierta desde el panel.

Recibe el aviso (JSON) por la entrada estándar y apunta una línea corta en el fichero que se le
pasa: suceso, herramienta, ruta o skill, identificador y hora. No copia el contenido de los
ficheros ni lo que escribe la persona: de una orden con «/» solo se queda con el nombre.

Se ejecuta suelto (`python -I -S gancho.py <avisos>`), sin el paquete, porque corre una vez por
herramienta y tiene que arrancar deprisa. Nunca estorba a la sesión: pase lo que pase, sale con 0
y no escribe nada en su salida.
"""

import json
import os
import sys
import time

SUCESOS = {
    "SessionStart": "inicio",
    "UserPromptSubmit": "peticion",
    "PreToolUse": "antes",
    "PostToolUse": "despues",
    "PostToolUseFailure": "fallo",
    "Stop": "fin",
}
ORDEN_MAXIMA = 80  # caracteres del nombre de una orden con «/»


def apunte(aviso, ahora, existe=os.path.exists):
    """La línea que se guarda de un aviso, o None si ese aviso no interesa."""
    suceso = SUCESOS.get(aviso.get("hook_event_name"))
    if suceso is None:
        return None
    linea = {"s": suceso, "t": round(ahora, 3), "sesion": aviso.get("session_id")}
    if suceso == "inicio":
        linea["origen"] = aviso.get("source")
    elif suceso == "peticion":
        texto = aviso.get("prompt")
        palabras = texto[1:].split() if isinstance(texto, str) and texto.startswith("/") else []
        if palabras and not texto[1:2].isspace():
            linea["orden"] = palabras[0][:ORDEN_MAXIMA]
    elif suceso in ("antes", "despues", "fallo"):
        entrada = aviso.get("tool_input")
        entrada = entrada if isinstance(entrada, dict) else {}
        linea["h"] = aviso.get("tool_name")
        linea["id"] = aviso.get("tool_use_id")
        if linea["h"] == "Skill":
            linea["skill"] = entrada.get("skill")
        else:
            ruta = entrada.get("file_path") or entrada.get("notebook_path")
            linea["ruta"] = ruta
            # Solo antes de escribir se puede saber si el fichero era nuevo.
            if suceso == "antes" and linea["h"] == "Write" and isinstance(ruta, str) and not existe(ruta):
                linea["nuevo"] = True
    return linea


def main(argumentos, entrada=None):
    try:
        linea = apunte(json.load(entrada or sys.stdin), time.time())
        if linea is not None:
            # Una sola escritura corta al final del fichero: dos ganchos a la vez no se mezclan.
            with open(argumentos[0], "a", encoding="utf-8") as avisos:
                avisos.write(json.dumps(linea, ensure_ascii=False) + "\n")
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
