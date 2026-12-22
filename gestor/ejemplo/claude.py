"""Hace de `claude` en `gestor --demo`: enseña el resumen con el que arrancaría la sesión.

No llama a ningún modelo ni toca `~/.claude`.
"""
import sys

argumentos = sys.argv[1:]
if argumentos[:1] == ["agents"]:
    print("[]")
    sys.exit(0)
if argumentos[:1] in (["rm"], ["stop"], ["attach"], ["daemon"]) or "--bg" in argumentos:
    sys.exit("Esto es una demostración: aquí no se lanzan agentes de verdad.")

print("\x1b[1mDemostración de Gestor\x1b[0m · aquí se abriría Claude Code.\n")
if "--append-system-prompt-file" in argumentos[:-1]:
    ruta = argumentos[argumentos.index("--append-system-prompt-file") + 1]
    print("La sesión empezaría con este resumen ya cargado:\n")
    with open(ruta, encoding="utf-8") as fichero:
        for linea in fichero:
            print(f"\x1b[2m│\x1b[0m {linea}", end="")
print("\n\x1b[2mEscribe /exit para cerrarla.\x1b[0m")
try:
    while input("\x1b[36m>\x1b[0m ").strip() != "/exit":
        print("Es una demostración: no hay ningún modelo al otro lado.")
except (EOFError, KeyboardInterrupt):
    print()
