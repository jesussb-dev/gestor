<h1 align="center"><img src="docs/imagenes/cabecera.svg" alt="ManAgents" width="100%"></h1>

<p align="center"><strong>Todos tus proyectos y sus agentes de programación, en una pantalla</strong></p>

<p align="center">
  <a href="README.md"><img src="docs/imagenes/idiomas/en.svg" alt="English" height="32"></a>
  <a href="README.es.md"><img src="docs/imagenes/idiomas/es-actual.svg" alt="Español" height="32"></a>
  <a href="README.fr.md"><img src="docs/imagenes/idiomas/fr.svg" alt="Français" height="32"></a>
  <a href="README.de.md"><img src="docs/imagenes/idiomas/de.svg" alt="Deutsch" height="32"></a>
  <a href="README.pt.md"><img src="docs/imagenes/idiomas/pt.svg" alt="Português" height="32"></a>
</p>

Aplicación de escritorio para Linux con la que llevar varios proyectos con agentes de programación en la
terminal, como [Claude Code](https://claude.com/claude-code) y [OpenCode](https://opencode.ai). Reúne en una
pantalla de qué trata cada proyecto, sus tareas, sus sesiones, sus servicios y los **agentes autónomos** que
trabajan en él. Está en español y en inglés.

[Instalarla](#instalación) · [Probarla con proyectos inventados](#primeros-pasos) · [Usarla desde el navegador](#panel-web)

![La cabina: proyectos, sesiones según su contexto, tareas y servicios](docs/imagenes/cabina.webp)

*La cabina. Cada planeta es una sesión: cuanto más lejos del astro, más contexto arrastra. Tras un
`/clear` sigue siendo el mismo planeta.*

## Por qué

Una sesión larga con un agente gasta mucho: en un proyecto grande puede pasar de 500.000 tokens de
contexto, y reanudarla vuelve a enviarlos todos. ManAgents propone sesiones cortas que no empiezan de
cero:

1. **Abres una sesión** desde la aplicación y arranca con un resumen corto del proyecto: qué es, las tareas
   abiertas y por dónde seguir.
2. **Trabajas** en ella sin salir de la aplicación, viendo cuánto contexto lleva.
3. **La cierras** con `/bitacora`, que apunta lo hecho y el siguiente paso.
4. **Otro día abres una nueva**, en lugar de cargar con toda la conversación anterior.

El estado de cada proyecto se guarda en la **bóveda**, una carpeta de notas en Markdown que puedes abrir y
editar con Obsidian. Las notas son tuyas y se leen sin ManAgents.

## Qué hace

- **Proyectos y tareas.** Enseña la ficha, las tareas y la bitácora de cada proyecto, y por dónde seguir.
  Las casillas se marcan desde la aplicación.
- **Proyectos nuevos.** Con «+» creas la carpeta con git y sus notas. Si quieres, Claude te pregunta y
  completa la ficha y las primeras tareas. «Borrar proyecto…» manda la carpeta y las notas a la papelera del
  sistema.
- **Sesiones.** Lista las que ya tienes con su contexto y su coste, y avisa de las que pesan demasiado.
  Las abre y reanuda en una pestaña de la aplicación o en tu terminal.
- **En vivo.** Junto a la sesión, enseña el contexto, los archivos y las skills que está usando.
- **Agentes autónomos.** Les encargas una tarea y trabajan solos, con límites y un informe de lo que
  hicieron.
- **Reglas que se cumplen.** Lo que un programa puede comprobar se rechaza siempre igual, en vez de quedar en una
  instrucción que el agente puede pasar por alto.
- **Servicios.** Arranca, para y enseña el registro de lo que el proyecto necesita: docker compose o
  procesos como un backend o un frontend.
- **Coste y cuota.** Guarda lo gastado por proyecto, aunque borres las conversaciones, y enseña cuánta
  cuota llevas usada.

![Una sesión dentro de la aplicación, con los archivos y las skills que usa en vivo](docs/imagenes/sesion.webp)

*Una sesión en la aplicación. A la derecha, el contexto, las skills y los archivos que va tocando.*

La aplicación arranca ManAgents por su cuenta. Cerrar la ventana deja las sesiones abiertas, y siguen ahí al volver a
abrirla; «Salir» las cierra. Está escrita en Rust con GTK 4 y lleva su propia terminal (VTE), así que no necesita navegador.

### Las notas del proyecto

![La bitácora, la ficha y las tareas de un proyecto, el buscador y el archivado de tareas hechas](docs/imagenes/notas.webp)

*La bitácora, la ficha y las tareas salen de la bóveda. El buscador filtra tareas y sesiones, y lo que
marcas se guarda en tus notas.*

### Los servicios

![Arrancar la web de un proyecto, ver su registro y pararla](docs/imagenes/servicios.webp)

*Arrancar la web de un proyecto, ver su registro en directo y pararla.*

### Panel web

El mismo trabajo se puede hacer desde el navegador, por ejemplo donde no se pueda instalar la aplicación. La orden
`managents` arranca el panel y lo abre; se para con Ctrl+C:

```bash
managents                 # arranca en un puerto libre y abre el navegador
managents --no-abrir      # solo imprime el enlace
managents --puerto 8800   # en un puerto fijo
```

![Dos sesiones de proyectos distintos abiertas en pestañas, con las tareas de cada una](docs/imagenes/varias-sesiones.webp)

*Una pestaña por sesión, de cualquier proyecto. Mientras una trabaja puedes volver a la cabina o abrir
otra, y tener al lado las tareas del proyecto.*

La aplicación y el panel son dos caras del mismo servidor. Para usar las dos a la vez, arranca antes `managents`: la
aplicación se une a él y las dos enseñan las mismas sesiones. [Lo que cambia entre ellas](escritorio/PARIDAD.md) está al día.

Las imágenes están grabadas sobre la demostración (`managents-escritorio --demo`): los proyectos son inventados y los
modelos, simulados.

ManAgents escucha solo en tu equipo (`127.0.0.1`) y no llama a ningún modelo: navegar por él no gasta
tokens. Los gastan las sesiones y los agentes que abras.

## Agentes autónomos

Un agente autónomo toma una tarea y trabaja en ella sin que estés delante.

![Lanzar un agente sobre una tarea, seguir su registro, leer su informe y conservarlo](docs/imagenes/agente.webp)

*Lanzar un agente, seguir su registro, leer el informe y conservarlo. El modelo está simulado; el informe
lo escribe ManAgents.*

Para usarlo:

1. **Marca la tarea** con `#auto` en `Tareas.md`. Van bien las pequeñas y cerradas, que se puedan
   comprobar y no necesiten una decisión tuya:

   ```markdown
   - [ ] Añadir una prueba para las fechas vacías del importador #auto
   ```

2. **Pulsa «Lanzar agente»** en esa tarea y elige con qué modelo.
3. **Lee su informe** cuando termine. La tarea habrá pasado de `#auto` a `#revisar`.
4. **Revisa su rama** y mézclala tú, si te convence.

Con Claude Code, abre antes `claude` una vez en la carpeta del proyecto y otra en la de la bóveda, y acepta
el aviso de confianza: sin eso se niega a lanzar el agente.

Cada agente trabaja con estos límites:

- Tiene su propio *worktree* de git y su rama, sin tocar tu copia de trabajo.
- Tiene instrucciones de no hacer `git push`, ni mezclar, ni abrir una PR.
- Se para al llegar a su tope de tiempo, 30 minutos por defecto, aunque cierres ManAgents.
- Si le falta una decisión, la deja escrita en la bitácora y termina.

El **informe** no es lo que cuenta el agente, sino lo que ManAgents comprueba en su sesión y en git: órdenes
que ejecutó y cuáles fallaron, commits, ficheros, duración y coste. Cada afirmación del agente sale marcada
según se haya encontrado o no su prueba. Con «Conservar» lo guardas en la bóveda.

Estos límites evitan descuidos, pero no son un entorno aislado: el agente ejecuta órdenes en tu equipo
con tu usuario. Con OpenCode, además, systemd deja en solo lectura el disco que no necesita.

## Reglas que se cumplen

Una skill es texto: el agente la lee y decide si le hace caso. ManAgents puede convertir en reglas las
instrucciones que un programa sabe comprobar. Se activan proyecto a proyecto y ningún modelo interviene:
ante la misma acción, la respuesta es siempre la misma.

| Control | Qué rechaza | Cuándo |
|---|---|---|
| Lectura obligatoria | Editar un tipo de fichero sin haber cargado su skill | Antes de editar |
| Órdenes y contenido | Una orden o una línea que incumple una regla | Antes de ejecutarla o escribirla |
| Git | Un commit que añade una línea que incumple una regla, también con `--no-verify` | Al mover la rama |

Los dos primeros son ganchos de Claude Code y valen también en sus subagentes y en el agente autónomo. El
de git vale para cualquier herramienta, OpenCode incluido, y convive con los ganchos que ya tenga el repo.
Al agente se le dice el motivo, para que se corrija solo. Si un control falla, la acción se bloquea.

Las reglas van en la bóveda, en `Agente/Skills/<skill>/reglas.json`, junto al `SKILL.md` de cada una:

```json
{
  "lectura": ["*.sql"],
  "reglas": [
    {
      "id": "fusion-con-commit",
      "tipo": "orden",
      "patron": "^gh pr merge(?!.*--match-head-commit)",
      "motivo": "Pasa --match-head-commit con el commit que pasó la CI.",
      "salta": ["gh pr merge 31 --squash"],
      "no_salta": ["gh pr merge 31 --match-head-commit c3f41cd"]
    }
  ]
}
```

`lectura` dice qué ficheros piden esa skill, que tiene que estar también en `~/.claude/skills/`. Cada regla
lleva un caso que debe saltar y otro que no: si no los cumple, no se activa nada. `tipo` es `orden` o
`contenido` (las líneas añadidas, en los ficheros que diga `ficheros`).

```bash
managents reglas activar MiProyecto           # pone los controles
managents reglas estado MiProyecto            # los que están puestos de verdad
managents reglas permitir fusion-con-commit   # una excepción, para una sola vez
managents reglas apagar fusion-con-commit     # deja de aplicarla en el proyecto de esta carpeta; `encender` la devuelve
managents reglas desactivar MiProyecto
```

«Reglas…», al final de la ficha del proyecto, enseña ese mismo estado y también los activa. Lista
además cada regla con lo que hace, cuándo salta y sus ejemplos, y enciende las apagadas. Apagarlas va solo por la terminal.

**Fusionar solo con las pruebas en verde.** Si GitHub protege la rama principal, las pruebas las exige el servidor. Si
el repo es privado y su plan no admite protegerla, `activar` pone una puerta local: no se sube directamente a la rama
principal, y `gh pr merge` solo pasa si las pruebas de ese commit exacto están en verde. Tú dices cuáles valen, un
flujo de GitHub Actions u órdenes que se ejecutan en tu equipo:

```bash
managents reglas pruebas MiProyecto --ci CI --orden "npm test"
managents reglas probar                       # ejecuta las órdenes y apunta el commit
```

Las excepciones las das tú desde tu terminal; al agente se le rechaza esa orden. Hace falta Claude Code
2.1.295 o posterior y un git que admita ganchos en su configuración (probado con 2.56). Nada de esto se sube
al repo del proyecto.

**Lo que no garantiza.** Un patrón ve la forma, no la intención: el mismo error escrito de otro modo pasa. Y
el agente trabaja con tu usuario, así que se vigilan los caminos conocidos para apagar los controles, no
todos los posibles. Lo que no pueda fallar, exígelo también en el servidor, con la CI y la protección de rama.

## Compatibilidad

### Herramientas de agentes

| | Claude Code | OpenCode | Codex |
|---|---|---|---|
| Abrir y reanudar sesiones | Sí | Sí | No |
| Lista con contexto y coste | Sí | Sí | No |
| En vivo | Contexto, archivos y skills | Contexto y archivos | No |
| Agentes autónomos | Sí, eligiendo modelo | Sí, con el modelo configurado | No |
| Cuota | 5 horas y semanal (Pro o Max) | Uso de las últimas 5 horas | 5 horas y semanal ¹ |
| Libro de coste | Sí | Sí | Solo tokens ¹ |
| Última versión probada | 2.1.354 | 1.19.6 | Ninguna con cuenta |

¹ Se leen de los registros locales de Codex. El formato no se ha podido comprobar con una cuenta real.

OpenCode se detecta al arrancar y necesita un modelo fijado en su configuración. ManAgents depende de
opciones y formatos que estas herramientas cambian a menudo: con otra versión, algo puede dejar de
funcionar.

### Sistema y programas

| Programa | ¿Hace falta? | Para qué |
|---|---|---|
| Linux | Sí | No se ha probado en macOS ni en Windows (tampoco con WSL) |
| Python 3.11 o posterior | Sí | Probado de 3.11 a 3.14 |
| GTK 4.14, libadwaita 1.5 y VTE 0.76, o posteriores | Para la aplicación | Ubuntu 24.04 y Arch los traen. Para compilarla, también Rust 1.92 |
| Un navegador | Para el panel web | Probado en Chrome y Firefox. La escena 3D usa WebGL; sin él, el resto funciona |
| Claude Code u OpenCode | Para las sesiones | «Crear ficha» y «Definirlo con Claude» usan siempre Claude Code |
| git | Para los agentes | Sus worktrees y ramas; también lo usa `/bitacora` |
| systemd de usuario | Para agentes y servicios de tipo `proceso` | El tope de tiempo y los procesos en segundo plano |
| Docker con Compose v2 | Opcional | Los servicios de tipo `compose` |
| Konsole u otra terminal | Opcional | Abrir sesiones fuera de ManAgents y «Adjuntar» a un agente. Konsole es la de por defecto; se cambia con `terminal` en la configuración |
| Obsidian | Opcional | Leer y editar la bóveda con comodidad; vale cualquier editor |

## Instalación

Son dos piezas: la orden `managents`, que hace el trabajo, y la aplicación, que es su ventana.

### La orden `managents`

Con [pipx](https://pipx.pypa.io):

```bash
pipx install git+https://github.com/jesussb-dev/managents    # deja la orden `managents` en ~/.local/bin
```

No instala dependencias de Python. Las bibliotecas de la web (three.js, xterm.js) y la tipografía (Outfit)
van incluidas, sin CDN.

Para desarrollarlo, basta con un enlace: `ln -s "$PWD/bin/managents" ~/.local/bin/managents`. Usa una
forma o la otra, porque las dos ocupan el mismo sitio.

Sin la aplicación, con la orden basta para usar el [panel web](#panel-web).

### Instalar la aplicación de escritorio

Instala antes la orden de arriba: la aplicación la necesita. Después, descarga el `.tar.gz` de
[Releases](https://github.com/jesussb-dev/managents/releases) (x86_64, desde Ubuntu 24.04, o Arch) y ejecuta su instalador:

```bash
sudo pacman -S --needed gtk4 libadwaita vte4    # Arch
sudo apt install libgtk-4-1 libadwaita-1-0 libvte-2.91-gtk4-0    # Ubuntu 24.04
tar xzf managents-escritorio-*.tar.gz
managents-escritorio-*/instalar.sh
```

Va a `~/.local`, sin `sudo`, y sale en el menú como «ManAgents». Para actualizarla, haz lo mismo con la descarga nueva;
`instalar.sh --quitar` la quita y no toca tus notas ni tus sesiones.

### Compilar la aplicación

```bash
sudo pacman -S --needed base-devel rust gtk4 libadwaita vte4    # Arch
sudo apt install build-essential pkg-config libgtk-4-dev libadwaita-1-dev libvte-2.91-gtk4-dev    # Ubuntu 24.04; Rust, con rustup
git clone https://github.com/jesussb-dev/managents && cd managents
escritorio/abrir.sh           # proyectos inventados
escritorio/abrir.sh --real    # los tuyos
escritorio/instalar.sh        # la compila y la pone en el menú
```

La primera vez tarda un par de minutos en compilar. Con `--real` usa tu bóveda y tus proyectos, así que sigue antes los
[primeros pasos](#primeros-pasos).

## Primeros pasos

Pruébalo antes con proyectos inventados:

```bash
managents-escritorio --demo    # en la aplicación
managents --demo               # en el navegador
```

La demostración vive en una carpeta temporal que se borra al salir. No lee ni toca tus proyectos, no
gasta tokens y no necesita Claude Code: abre en su lugar un programa que simula un turno cuando le
escribes algo.

Para usarlo con los tuyos:

1. **Crea la bóveda** en `~/Boveda`, con [`managents/ejemplo/es/Boveda`](managents/ejemplo/es/Boveda) como modelo.
   Copia al menos `Agente/`, `Plantillas/` e `Inicio.md`; los proyectos de ejemplo te enseñan el formato
   (`{{proyectos}}` y `{{hace:N}}` son huecos que rellena la demostración).
2. **Abre ManAgents** desde el menú; arranca solo lo que necesita. Si prefieres el navegador, ejecuta `managents`.
3. **Elige un proyecto.** Salen todas las carpetas de `~/Projects`. En las que no tienen ficha, «Crear
   ficha» abre una sesión que la redacta a partir del repo. Para empezar uno de cero, pulsa «+».
4. **Pulsa «Nueva sesión»** y trabaja. Al acabar, escribe `/bitacora` (se instala aparte, ver abajo).

ManAgents arranca en el idioma del sistema, o en inglés si no tiene textos en él. El botón redondo de la
cabecera lo cambia sin cerrar las sesiones y lo recuerda. Las notas nuevas, los encargos a los agentes y sus
informes salen en ese idioma; las notas que ya tienes no se tocan. La frase bajo el nombre del proyecto también
cambia si la cabecera de su `Ficha.md` trae `resumen_en` además de `resumen`.

La configuración es opcional y va en `~/.config/managents/config.json`: otras carpetas, los servicios de cada
proyecto, el tope de los agentes o la terminal. Hay un
[ejemplo](managents/ejemplo/es/config.json) y una [tabla con todas las claves](docs/diseno.md#configuración-y-ficheros).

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

Si ha salido una lección que sirva para otros proyectos, te la propone y solo la guarda si aceptas. Si un
programa puede comprobarla, te pregunta si la añade también como [regla](#reglas-que-se-cumplen).
Al final hace un commit en el repo de la bóveda; el del proyecto no lo toca.

ManAgents enseña lo que escribe: «Seguir por» sale en la cabina como «Por dónde seguir», y la última
entrada y las cinco primeras tareas entran en el resumen de la sesión siguiente.

La instalación con pipx no la incluye. Para tenerla en todos tus proyectos:

```bash
mkdir -p ~/.claude/skills/bitacora
curl -fsSL https://raw.githubusercontent.com/jesussb-dev/managents/main/skills/bitacora/SKILL.md \
  -o ~/.claude/skills/bitacora/SKILL.md
```

Da por hecho que la bóveda está en `~/Boveda` y que es un repo de git (`git init`). Si la tuya está
en otro sitio, cambia la ruta en ese fichero.

## Desarrollo

```bash
python3 -m unittest discover -s tests -t .
```

Cada texto de la pantalla está en español en el código y traducido en `managents/textos/en.json`; una prueba
falla si falta alguno. Para añadir un idioma, mira el principio de [`managents/idioma.py`](managents/idioma.py).

Los estilos son de Tailwind y ya están compilados en `managents/web/estilo.css`. Solo si cambias
clases de la interfaz o `estilos/entrada.css`:

```bash
npm install            # una vez: instala Tailwind como herramienta de desarrollo
npm run css            # vuelve a generar managents/web/estilo.css
```

La aplicación de escritorio está en `escritorio/`, con sus propias pruebas:

```bash
cd escritorio && cargo test --locked
```

## Documentación

- [Diseño](docs/diseno.md): cómo está hecho y por qué, la API y la configuración.
- [La sesión en el navegador](docs/diseno-sesion-en-navegador.md): la terminal, «En vivo» y la órbita.
- [Reglas que se cumplen](docs/diseno-reglas.md): qué cubre cada control y qué no.
- [Aplicación de escritorio](escritorio/PARIDAD.md): qué hace ya y qué le falta respecto a la web.
- [Claude Code](docs/herramientas/claude-code.md), [OpenCode](docs/herramientas/opencode.md) y
  [Codex](docs/herramientas/codex.md): cómo se integra cada una y qué límites tiene.

## Licencia

[MIT](LICENSE). Lo que hay en `managents/web/vendor/` conserva la suya, en los `LICENSE-*.txt` de esa
carpeta.
