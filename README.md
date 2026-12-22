# Gestor

Panel web local para gestionar proyectos: de qué trata cada uno, sus tareas y su bitácora
(guardadas en una bóveda de Obsidian), sus sesiones de Claude Code con el contexto que arrastra
cada una, y un botón para abrir o reanudar una sesión con un resumen corto ya cargado. La
sesión se abre dentro del propio panel, en una terminal con su pestaña (o en Konsole, si se
prefiere).

![La cabina: proyectos, sesiones según su contexto, tareas y servicios](docs/imagenes/cabina.webp)

*La cabina. Cada planeta es una sesión: cuanto más lejos del astro, más contexto arrastra.*

![Una sesión dentro del panel, con los archivos y las skills que usa en vivo](docs/imagenes/sesion.webp)

*Una sesión en el panel. A la derecha, el contexto, las skills y los archivos que va tocando.*

Las dos están grabadas con `gestor --demo`: los proyectos son inventados y el turno, simulado.

Solo usa la biblioteca estándar de Python. La web lleva three.js, xterm.js y su tipografía
(Outfit) copiados en `gestor/web/vendor/` y sus estilos ya compilados (sin CDN ni paso de
compilación al arrancar). No llama a ningún modelo: navegar por él no gasta tokens.

## Instalación

Hace falta Linux y Python 3.11 o posterior. Con [pipx](https://pipx.pypa.io):

```bash
pipx install git+https://github.com/jesussb-dev/gestor    # deja la orden `gestor` en ~/.local/bin
```

Para desarrollarlo, basta con un enlace: `ln -s "$PWD/bin/gestor" ~/.local/bin/gestor`. Usa una
forma o la otra, porque las dos ocupan el mismo sitio. Los servicios y el tope de tiempo de los
agentes usan systemd.

## Uso

```bash
gestor                 # arranca en 127.0.0.1, en un puerto libre, y abre el navegador
gestor --no-abrir      # solo imprime el enlace
gestor --demo          # lo prueba con proyectos inventados: no lee ni toca los tuyos
```

La demostración vive en una carpeta temporal que se borra al salir. En lugar de Claude Code abre
un programa de mentira que enseña el resumen con el que arrancaría la sesión y simula un turno
cuando le escribes algo, así que no gasta tokens ni necesita tenerlo instalado.

Para usarlo con tus proyectos, copia la bóveda de [`gestor/ejemplo/Boveda`](gestor/ejemplo/Boveda)
como modelo (en la demo, `{{proyectos}}` y `{{hace:N}}` se cambian por la carpeta y por fechas: pon
las tuyas). La configuración es opcional; hay un ejemplo en
[`gestor/ejemplo/config.json`](gestor/ejemplo/config.json), que iría en
`~/.config/gestor/config.json`.

## La skill `/bitacora`

El resumen con el que arranca cada sesión sale de la bóveda, así que alguien tiene que ponerla al
día. De eso se encarga [`skills/bitacora`](skills/bitacora/SKILL.md), una skill de Claude Code: al
acabar de trabajar escribes `/bitacora` (o «cerramos») y Claude deja apuntado lo necesario para
seguir otro día en una sesión nueva, en lugar de reanudar la anterior con todo su contexto.

En la carpeta del proyecto dentro de la bóveda:

| Nota | Qué hace |
|---|---|
| `Bitacora.md` | Añade arriba una entrada de 8 líneas como máximo: qué se hizo, qué se comprobó, qué queda, por dónde seguir y en qué rama y commit |
| `Tareas.md` | Pasa las terminadas a `Tareas-hechas.md` y añade las nuevas, con las urgentes primero |
| `Mapa.md` | Apunta dónde está lo que costó encontrar en el repo |
| `Ficha.md` | Actualiza el estado, solo si ha cambiado |

Si ha salido una lección que sirva para otros proyectos, te la propone y solo la guarda si aceptas.
Al final hace un commit en el repo de la bóveda; el del proyecto no lo toca.

El panel enseña lo que escribe: «Seguir por» sale en la cabina como «Por dónde seguir», y la última
entrada y las cinco primeras tareas entran en el resumen de la sesión siguiente.

La instalación con pipx no la incluye. Para tenerla en todos tus proyectos:

```bash
mkdir -p ~/.claude/skills/bitacora
curl -fsSL https://raw.githubusercontent.com/jesussb-dev/gestor/main/skills/bitacora/SKILL.md \
  -o ~/.claude/skills/bitacora/SKILL.md
```

Da por hecho que la bóveda está en `~/Boveda` y que es un repo de git (`git init`). Si la tuya está
en otro sitio, cambia la ruta en ese fichero.

## Desarrollo

```bash
python3 -m unittest discover -s tests -t .
```

Los estilos son de Tailwind y ya están compilados en `gestor/web/estilo.css`. Solo si cambias
clases de la interfaz o `estilos/entrada.css`:

```bash
npm install            # una vez: instala Tailwind como herramienta de desarrollo
npm run css            # vuelve a generar gestor/web/estilo.css
```

El diseño y sus decisiones están en
[`docs/diseno.md`](docs/diseno.md); las de la sesión dentro del panel, en
[`docs/diseno-sesion-en-navegador.md`](docs/diseno-sesion-en-navegador.md).

## Licencia

[MIT](LICENSE). Lo que hay en `gestor/web/vendor/` conserva la suya, en los `LICENSE-*.txt` de esa
carpeta.
