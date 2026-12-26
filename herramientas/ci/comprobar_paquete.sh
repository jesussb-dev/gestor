#!/usr/bin/env bash
# Instala la descarga en una cuenta vacía, la abre desde su entrada del menú y comprueba que da con ManAgents y pone la
# ventana entera. Necesita una pantalla (`xvfb-run -a dbus-run-session -- …`) y lo que pone el sistema: GTK y compañía.
#   comprobar_paquete.sh managents-escritorio-….tar.gz
set -euo pipefail
repo=$(cd "$(dirname "$0")/../.." && pwd)
cuenta=$(mktemp -d)
export HOME=$cuenta/casa XDG_RUNTIME_DIR=$cuenta/sesion LC_ALL=C.UTF-8
unset XDG_DATA_HOME XDG_CONFIG_HOME XDG_CACHE_HOME MANAGENTS_ORDEN
mkdir -p "$HOME/.local/bin" "$cuenta/paquete"
mkdir -m 700 "$XDG_RUNTIME_DIR"
nombre=io.github.jesussb_dev.ManAgents
panel=$XDG_RUNTIME_DIR/managents/panel.json
objeto=/$(tr . / <<< "$nombre")
recoger() {
  python3 -c 'import json, os, signal, sys; os.kill(json.load(open(sys.argv[1]))["pid"], signal.SIGTERM)' "$panel" 2> /dev/null || true
  pkill -f "^$HOME/.local/bin/managents-escritorio" || true
  sleep 1
  rm -rf "$cuenta"
}
trap recoger EXIT

(cd "$(dirname "$1")" && sha256sum -c "$(basename "$1").sha256")
tar xzf "$1" -C "$cuenta/paquete" --strip-components=1
bash "$cuenta/paquete/instalar.sh"
ln -s "$repo/bin/managents" "$HOME/.local/bin/managents"
desktop-file-validate "$HOME/.local/share/applications/$nombre.desktop"

# Con el PATH de un escritorio, que no trae ~/.local/bin.
PATH=/usr/local/bin:/usr/bin:/bin gio launch "$HOME/.local/share/applications/$nombre.desktop" > "$cuenta/registro" 2>&1 &
for _ in $(seq 60); do
  # Las órdenes se ponen con la ventana ya montada.
  if gdbus call --session --dest "$nombre" --object-path "$objeto" --method org.gtk.Actions.List 2> /dev/null |
    grep -q nueva-sesion && [ -s "$panel" ]; then
    echo "Instalada, abierta desde el menú y conectada."
    exit 0
  fi
  sleep 0.5
done
echo "No se ha llegado a abrir:" >&2
cat "$cuenta/registro" "$HOME/.cache/managents/escritorio.log" >&2 || true
exit 1
