#!/usr/bin/env python3
"""Hace de `claude` en las pruebas del navegador: pinta con colores, cuenta lo que recibe y sale con «q»."""
import os
import sys
import tty

if sys.argv[1:2] == ["agents"]:
    print("[]")
    sys.exit(0)

print("\x1b[1;32mfalso-claude listo\x1b[0m", " ".join(sys.argv[1:])[:200], flush=True)
print("\x1b[33mamarillo\x1b[0m \x1b[7minverso\x1b[0m \x1b[1mnegrita\x1b[0m", flush=True)
tty.setraw(0)
total = 0
while True:
    datos = os.read(0, 65536)
    if not datos:
        break
    total += datos.count(b"x")
    if b"\r" in datos:
        os.write(1, f"total={total}\r\n".encode())
        total = 0
    if b"q" in datos:
        os.write(1, b"adios\r\n")
        sys.exit(3)
