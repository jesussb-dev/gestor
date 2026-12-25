#!/usr/bin/env bash
# Abre la aplicación con el ManAgents de esta misma carpeta; la compila antes si hace falta. Mientras le falten
# cosas, sin argumentos abre la demostración y no toca los proyectos de verdad; con --real, los abre.
# Si algo falla se ve también al abrirlo con doble clic, que no tiene terminal donde leerlo.
[ $# -eq 0 ] && set -- --demo
[ "$1" = --real ] && shift
cd "$(dirname "$(readlink -f "$0")")" || exit 1
[ -f entorno.local.sh ] && source entorno.local.sh
decir() {
  echo "$1" >&2
  [ -t 2 ] || notify-send -a ManAgents "ManAgents" "$1" 2> /dev/null
}
programa=target/release/managents-escritorio
if [ ! -x "$programa" ] || [ -n "$(find src recursos Cargo.toml Cargo.lock -newer "$programa" -print -quit)" ]; then
  decir "Compilando la aplicación: tarda un par de minutos y se abre sola al acabar."
  cargo build --release --locked || { decir "No se ha podido compilar. Ábrelo desde una terminal para leer el error."; exit 1; }
fi
unset LD_LIBRARY_PATH
MANAGENTS_ORDEN="${MANAGENTS_ORDEN:-$PWD/../bin/managents}" "$programa" "$@" || { decir "La aplicación ha acabado con error ($?)."; exit 1; }
