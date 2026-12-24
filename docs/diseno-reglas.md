# Diseño · Reglas que el agente no se puede saltar

Estado (2026-12-23): hechos los controles A, B y los ganchos de git de D, con su orden
`managents reglas activar|desactivar|estado|apagar|encender|permitir`, la puerta local de fusión, con `pruebas` y `probar`, y la
ventana del panel. La rama `main` de este repo está protegida. «Ensayado» quiere decir probado ese día en un
repo desechable, con git 2.56.0 y sesiones reales de Claude Code 2.1.357.

El código: `managents/guardian.py` decide (un solo fichero, que se copia a los datos de ManAgents y corre
suelto), `managents/reglas.py` lo pone y lo quita en cada proyecto y `managents/puerta.py` mira qué puede exigir
GitHub y ejecuta el pase local.

## Para qué

Las lecciones de las skills son texto: el agente las lee y decide si las sigue. Las que se pueden
comprobar con un programa pasan a ser reglas: un programa mira la acción o el resultado y lo rechaza,
siempre igual y sin que intervenga un modelo.

- **Objetivo:** que una regla activada dé siempre el mismo resultado ante la misma entrada.
- **Fuera:** las lecciones de criterio, que solo tienen lectura obligatoria; otro modelo como juez,
  porque no es determinista; los controles A y B en OpenCode, que solo tendría D.
- **Sería un fracaso:** creer que algo está protegido cuando no lo está. El panel enseña qué controles
  están puestos de verdad en cada proyecto, comprobándolo, no recordándolo.

## Alternativas

| Vía | Qué da | Decisión |
|---|---|---|
| A. Lectura obligatoria de la skill | La regla está en el contexto; no asegura que se cumpla | Sí |
| B. Gancho de Claude Code antes de cada acción | Para lo irreversible antes de que ocurra | Sí |
| C. Otro modelo que juzga | Cubre las de criterio, pero no es determinista | No |
| D. Ganchos de git y protección de rama | Mira el resultado, venga de la herramienta que venga | Sí |

Se eligió A + B + D, activadas por proyecto.

## Las reglas

`Agente/Skills/<skill>/reglas.json`, al lado de su `SKILL.md`. Lo leen los tres controles.

```json
{
  "lectura": ["*.java", "pom.xml"],
  "reglas": [
    {
      "id": "git-fusion-con-commit",
      "tipo": "orden",
      "patron": "^gh pr merge(?!.*--match-head-commit)",
      "motivo": "Pasa --match-head-commit <sha> con el commit que pasó la CI.",
      "salta": ["gh pr merge 31 --squash"],
      "no_salta": ["gh pr merge 31 --squash --match-head-commit c3f41cd"]
    }
  ]
}
```

- `lectura`: ficheros que no se tocan sin haber cargado esa skill (control A).
- `tipo: orden`: se compara con cada orden de una línea de terminal, separadas las compuestas (B).
- `tipo: contenido`: se compara con las líneas **añadidas** en los `ficheros` que diga la regla (B y D).
  El código que ya estaba no salta.
- Lo que no cabe en un patrón usa `comprobacion`, el nombre de una función de ManAgents: por ejemplo,
  si un worktree guarda ficheros ignorados o si lo que pide `npx` es dependencia del proyecto.
- Una regla sin `salta` y `no_salta`, o que no los cumpla, impide activar, con su motivo a la vista.

`/bitacora` pregunta, al aceptar una lección, si es «bloquea» o «solo lectura».

### Una a una

Al activar un proyecto se aplican todas, también las que lleguen después. La persona puede apagar una en un proyecto,
desde su terminal: `managents reglas apagar <regla> [proyecto]`; `encender` la devuelve. Las lecturas se nombran
`lectura:<skill>`. Lo nota también una sesión ya abierta, porque el guardián lo mira en cada acción.

- **Dónde se guarda.** En `apagadas/` de la carpeta del guardián, un fichero por repo: es parte de los controles, así
  que al agente se le pregunta o se le rechaza, y la orden se la rechaza B.
- **De qué proyecto es.** El repo donde se abrió la sesión (`CLAUDE_PROJECT_DIR`), no la carpeta de ahora: con un `cd` a
  otro que la tenga apagada se apagaría también en este. En git, el repo que lanza el gancho. Un worktree cuenta como su
  repo. Si no se sabe cuál es, se aplican todas, y si el fichero está roto se rechaza la acción.
- **Lo que no se apaga:** lo que B rechaza siempre (`--no-verify`, los ganchos y los propios controles) y la puerta de fusión.

## A y B: ganchos de Claude Code

Un guion nuevo, aparte de `gancho.py`, que es solo de apuntar y sale siempre con 0.

- **A.** Antes de editar un fichero de `lectura` sin su skill cargada, se rechaza y se dice cuál cargar.
  Lo cargado se guarda por sesión y por subagente, porque cada uno tiene su contexto, y se olvida al
  compactar. Cuenta tanto si la invoca el agente como si la persona escribe `/skill`.
- **B.** Rechaza las órdenes y los contenidos que incumplen una regla. Además, siempre: `--no-verify`,
  tocar `hook.managents` o `core.hooksPath`, y editar los ajustes, las reglas o el guion.
- **Si falla, bloquea** (`onFailure: "block"`, Claude Code 2.1.295 o posterior). Ensayado: también si el
  guion falta o se cuelga. Una regla mal escrita lo para todo hasta que se arregla.
- **Se respeta** en modo automático, con `bypassPermissions` y en los subagentes (ensayado).
- **Una regla incumplida se rechaza siempre**, también con la persona delante: así el agente lee el motivo y
  se corrige solo. Solo se pregunta al cambiar los propios controles, que es lo que hace `/bitacora` al
  añadir una regla; al agente autónomo, eso también se le rechaza. La pregunta, sin comprobar en vivo.
- **Excepciones.** Las da la persona desde su terminal con `managents reglas permitir <regla>`, para una sola
  vez. Es la misma orden para B y para D, y B se la prohíbe al agente.
- **Dónde.** En `.claude/settings.local.json` del proyecto, conservando lo que haya, y anotado en
  `.git/info/exclude` si git no lo ignora. No se sube: a otra persona le bloquearía el trabajo. El
  agente autónomo lo recibe con `--settings`, porque trabaja en un worktree.

## D: ganchos de git

Se instalan en la configuración local del repo (`hook.managents.command` y `hook.managents.event`), no
en `.git/hooks`. Ensayado: funcionan junto a un `core.hooksPath` propio del proyecto, sin tocarlo, y
también en sus worktrees. Al activar se comprueba con `git hook list`; si ese git no los admite, D no se
da por puesta.

El suceso es `reference-transaction`, el que git lanza al mover una rama, y no `pre-commit`:

| Intento | `pre-commit` | `reference-transaction` |
|---|---|---|
| `git commit` normal que incumple | Rechazado | Rechazado |
| `git commit --no-verify` | **Pasa** | Rechazado |
| `git commit-tree` y `git update-ref` | No se ejecuta | Rechazado |
| `-c core.hooksPath=/dev/null` | Sin ensayar | Rechazado |
| `-c hook.managents.enabled=false` | **Pasa** | **Pasa**: lo rechaza B |

Mira solo los commits nuevos (`git rev-list <nuevo> --not --all`). Ensayado: no estorba a `fetch`,
`reset`, `amend`, `rebase` ni a la fusión de un commit ajeno ya traído. Un commit de prueba tardó 0,15 s.

El programa se copia a los datos de ManAgents, en una ruta que no cambia al actualizar: si faltara, git
no podría mover ninguna rama en ese proyecto. Desactivar lo quita entero.

No se usa `--all` porque incluye la posición actual: un commit hecho sin rama se colaría al ponérsela.

## D en cada tipo de proyecto

Los ganchos de git son iguales en todos. Lo que cambia es cómo se exigen las pruebas en verde:

| Proyecto | Cómo se exige | Firmeza |
|---|---|---|
| Público en GitHub | Protección de rama con las pruebas obligatorias, también para administradores | La decide el servidor |
| Privado con un plan que admita protección | Lo mismo | La decide el servidor |
| Privado sin ella | La puerta local: `gh pr merge` solo pasa si las pruebas del commit exacto están en verde, y la subida directa a la rama principal se rechaza | Local: no cubre un clic en la web |
| Sin GitHub | La orden de pruebas del proyecto, antes de subir. Sin hacer: `estado` dice que nadie las exige | Local |

ManAgents detecta el caso con `gh` y lo enseña en `managents reglas estado`. La protección la activa la persona. Con
ella se deja de subir directamente a la rama principal y se pasa por PR.

### La puerta local de fusión

`activar` la pone solo si GitHub contesta que el plan no admite proteger la rama. Si el plan la admite y no está
puesta, lo dice y no pone nada. Si GitHub no contesta, la deja como estaba.

**Qué es «en verde».** Lo dice la persona con `managents reglas pruebas`, y hasta entonces no se fusiona. Vale
cualquiera de los dos, siempre del commit que se fusiona:

- `--ci <flujo>`: todas las comprobaciones de ese flujo de GitHub Actions han acabado bien y alguna ha llegado a
  correr. Se pide su nombre porque un verde suelto puede ser de un revisor que no prueba nada: visto en una PR
  real, con ese único verde.
- `--orden <orden>`: el pase local, para cuando la CI no puede correr. `managents reglas probar` ejecuta las órdenes
  de una en una, con el árbol limpio, y apunta cada una que acaba con código 0 si ni el commit ni los ficheros han
  cambiado. Lo que ya pasó no se repite, y `--solo N` permite ir por tandas: sale con 0 si la suya ha
  pasado y dice cuántas faltan. Ese 0 no abre la puerta, que mira el apunte de cada orden y las pide todas. El
  agente puede lanzarlo; no puede cambiar la lista ni el apunte.

**Dónde se decide.** Al fusionar, B: exige `--match-head-commit` con el commit entero, y rechaza las otras vías
conocidas (`gh api` y las herramientas MCP de GitHub). Al subir, un gancho `pre-push` en la configuración de git
(`hook.managents-puerta`), junto al que tenga el proyecto. Estrenar la rama principal en un remoto vacío sí se puede.

**Sus excepciones:** `managents reglas permitir puerta-fusion` o `puerta-subida`.

**Lo que no cubre:** la web y otros equipos; `git push --no-verify` desde la terminal de la persona (al agente se lo
rechaza B); una fusión hecha a mano por la persona, que no pasa por B; y que la rama esté al día con la principal: las
pruebas son del commit de la PR, no del resultado de fusionarlo. Tampoco vigila que un commit no cambie las propias
pruebas, igual que una CI cuyo flujo está en el repo.

## El panel

«Reglas…» enseña lo mismo que `managents reglas estado` (`reglas.revisar` es de los dos) y deja activar o reponer lo
que falte. Lista además cada regla con cuándo salta, quién la mira, su patrón y sus ejemplos (`reglas.lista`), y deja
encender las apagadas. No deja nada más: el agente tiene la misma cuenta que la persona y podría conseguir la llave del panel y
llamar a su API, que B no mira. Activar y encender solo aprietan; desactivar, apagar, permitir y decir qué pruebas valen siguen en la
terminal, donde B se los rechaza al agente. La ventana da las órdenes de desactivar y de apagar para copiarlas.

## Lo que no garantiza

- El agente usa la misma cuenta del sistema y de GitHub que la persona. B vigila los caminos conocidos
  para apagar los controles, no todos los posibles. Cerrarlo del todo pide otro usuario del sistema y un
  token sin permisos de administración, que queda fuera de este diseño.
- Un patrón ve la forma que busca, no la intención: el mismo error escrito de otro modo pasa.
- El guardián mira cada línea de terminal por separado y no sigue valores: no ve lo que un shell ejecuta desde una
  variable (`x='…'; bash -c "$x"`) ni desde un fichero (`echo '…' > f; bash f`). Es a propósito: en 12 415 órdenes
  reales salieron 37 así y ninguna escondía una orden vigilada, y un guion creado con otra herramienta se escaparía
  igual. Lo que mueve una rama lo sigue mirando D.
- Tampoco ve dos formas raras con `$(…)`: un documento abierto dentro, con el cuerpo después de cerrarlo y otro
  documento detrás; y un shell de dentro, en otra línea, que lee el documento de la orden de fuera.
- Una sesión abierta a mano dentro de un worktree puede no llevar A y B; D sí está.

## Orden de trabajo

1. Hecho: ensayo con Claude Code real, lector de reglas, A, B, los ganchos de git, la orden de la terminal, el
   agente autónomo y el paso de `/bitacora`.
2. Hecho: protección de `main` en ManAgents, con PR obligatoria y las seis comprobaciones de la CI, también para
   administradores. Si cambia el nombre de una comprobación o las versiones de Python, hay que cambiarlo en GitHub.
3. Hecho: ventana «Reglas…» en el panel, para ver el estado y activar.
4. Hecho: puerta local de fusión, para los repos privados sin protección de rama. Se activa proyecto a proyecto.
5. Los demás proyectos, uno a uno.

Cada regla y cada control se ven fallar quitando solo lo que prueban.
