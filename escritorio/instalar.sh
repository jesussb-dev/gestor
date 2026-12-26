#!/usr/bin/env bash
# Instala la aplicación de escritorio en esta cuenta, sin sudo: el programa, su icono y su entrada en el menú. Vale para
# la descarga, que trae el programa hecho, y para el repositorio, donde antes lo compila. Se puede repetir para
# actualizarla, también con la aplicación abierta. Con --quitar borra esos tres ficheros y nada más.
set -euo pipefail

aqui=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")
nombre=io.github.jesussb_dev.ManAgents
datos=${XDG_DATA_HOME:-$HOME/.local/share}
programa=$HOME/.local/bin/managents-escritorio
entrada=$datos/applications/$nombre.desktop
iconos=$datos/icons/hicolor
icono=$iconos/scalable/apps/$nombre.svg

idioma=${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}
di() { # en español y en inglés
  if [[ $idioma == es* ]]; then printf '%s\n' "$1"; else printf '%s\n' "$2"; fi
}
acaba() {
  di "$@" >&2
  exit 1
}

# GTK guarda a veces la lista de iconos, y con una vieja no vería el nuevo. Y lo que ya estaba abierto de KDE, el menú y la
# barra entre ellos, no mira las carpetas nuevas hasta que se le avisa: sin esto, el icono no sale hasta volver a entrar.
refrescar() {
  [ -f "$iconos/icon-theme.cache" ] && command -v gtk-update-icon-cache > /dev/null &&
    gtk-update-icon-cache -q -t -f "$iconos" || true
  if command -v gdbus > /dev/null; then
    gdbus emit --session --object-path /KIconLoader --signal org.kde.KIconLoader.iconChanged 0
  elif command -v dbus-send > /dev/null; then
    dbus-send --session --type=signal /KIconLoader org.kde.KIconLoader.iconChanged int32:0
  fi 2> /dev/null || true # sin sesión gráfica no hay a quién avisar
}

# De una vez, con `mv`: el programa puede estar en marcha, y nadie ve un fichero a medias.
poner() { # permisos, de dónde (- es la entrada), adónde
  mkdir -p "$(dirname "$3")"
  local nuevo
  nuevo=$(mktemp "$3.XXXXXX")
  cat "$2" > "$nuevo"
  chmod "$1" "$nuevo"
  mv -f "$nuevo" "$3"
}

case ${1:-} in
  "") ;;
  --quitar | --uninstall)
    rm -f "$programa" "$entrada" "$icono"
    refrescar
    di "Quitada. Tus notas, tus sesiones y la orden «managents» siguen donde estaban." \
      "Removed. Your notes, your sessions and the “managents” command are still in place."
    exit
    ;;
  *) acaba "uso: instalar.sh [--quitar]" "usage: instalar.sh [--uninstall]" ;;
esac

if [ -f "$aqui/Cargo.toml" ]; then
  command -v cargo > /dev/null || acaba "Para compilarla hace falta Rust: https://rustup.rs" "Rust is needed to build it: https://rustup.rs"
  di "Compilando: la primera vez tarda un par de minutos." "Building: the first time takes a couple of minutes."
  (cd "$aqui" && cargo build --release --locked)
  hecho=$aqui/target/release/managents-escritorio
else
  hecho=$aqui/managents-escritorio
fi
[ -f "$hecho" ] || acaba "Falta el programa junto a este guion: $hecho" "The program is missing next to this script: $hecho"

# Lo que pone el sistema: si falta algo, se dice antes de tocar nada.
mirado=$(LC_ALL=C ldd -r "$hecho" 2>&1 || true)
if grep -q '=> not found' <<< "$mirado"; then
  grep '=> not found' <<< "$mirado" >&2
  case " $(. "${OS_RELEASE:-/etc/os-release}" 2> /dev/null && echo "${ID:-} ${ID_LIKE:-}") " in
    *" arch "*) orden="sudo pacman -S --needed gtk4 libadwaita vte4" ;;
    *" debian "* | *" ubuntu "*) orden="sudo apt install libgtk-4-1 libadwaita-1-0 libvte-2.91-gtk4-0" ;;
    *" fedora "*) orden="sudo dnf install gtk4 libadwaita vte291-gtk4" ;;
    *) orden="GTK 4.14, libadwaita 1.5, VTE 0.76 (GTK 4)" ;;
  esac
  acaba "Faltan bibliotecas del sistema. Instálalas y repite: $orden" "System libraries are missing. Install them and try again: $orden"
elif grep -qE "version \`.*' not found|undefined symbol|not a dynamic executable" <<< "$mirado"; then
  grep -E "not found|undefined symbol|not a dynamic" <<< "$mirado" | head -5 >&2
  acaba "Este programa no vale para tu sistema: es para x86_64, desde Ubuntu 24.04 o similar. Puedes compilarlo desde el repositorio." \
    "This program does not fit your system: it is for x86_64, Ubuntu 24.04 or newer. You can build it from the repository."
fi

poner 755 "$hecho" "$programa"
poner 644 "$aqui/recursos/$nombre.svg" "$icono"
# La ruta entera: el menú no siempre busca en ~/.local/bin. Entre comillas y con lo especial escapado, como pide el formato.
ruta=$(sed 's/[\\"`$]/\\&/g; s/\\/\\\\/g; s/%/%%/g' <<< "$programa")
linea="Exec=\"$ruta\"" awk '/^Exec=/ { print ENVIRON["linea"]; next } { print }' "$aqui/recursos/$nombre.desktop" |
  poner 644 - "$entrada"
refrescar
di "Instalada: está en el menú como «ManAgents»." "Installed: look for “ManAgents” in your menu."

if ! PATH=$HOME/.local/bin:$PATH command -v managents > /dev/null; then
  di "Falta la orden «managents», que hace el trabajo: pipx install git+https://github.com/jesussb-dev/managents" \
    "The “managents” command, which does the work, is missing: pipx install git+https://github.com/jesussb-dev/managents"
fi
