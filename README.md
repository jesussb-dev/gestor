<h1 align="center"><img src="docs/imagenes/cabecera.svg" alt="ManAgents" width="100%"></h1>

<p align="center"><strong>All your projects and their coding agents, on one screen</strong></p>

<p align="center">
  <a href="README.md"><img src="docs/imagenes/idiomas/en-actual.svg" alt="English" height="32"></a>
  <a href="README.es.md"><img src="docs/imagenes/idiomas/es.svg" alt="Español" height="32"></a>
  <a href="README.fr.md"><img src="docs/imagenes/idiomas/fr.svg" alt="Français" height="32"></a>
  <a href="README.de.md"><img src="docs/imagenes/idiomas/de.svg" alt="Deutsch" height="32"></a>
  <a href="README.pt.md"><img src="docs/imagenes/idiomas/pt.svg" alt="Português" height="32"></a>
</p>

Desktop app for Linux to run several projects with terminal coding agents such as
[Claude Code](https://claude.com/claude-code) and [OpenCode](https://opencode.ai). On one screen it shows
what each project is about, its tasks, its sessions, its services and the **autonomous agents** working
on it. It is in English and Spanish.

[Install it](#installation) · [Try it with made-up projects](#getting-started) · [Use it from the browser](#web-panel)

![The cockpit: projects, sessions by context, tasks and services](docs/imagenes/en/cabina.webp)

*The cockpit. Each planet is a session: the further from the star, the more context it carries. After a
`/clear` it is still the same planet.*

## Why

A long session with an agent is expensive: on a large project it can go over 500,000 tokens of context,
and resuming it sends all of them again. ManAgents suggests short sessions that do not start from scratch:

1. **You open a session** from the app and it starts with a short summary of the project: what it is,
   the open tasks and where to pick up.
2. **You work** in it without leaving the app, seeing how much context it carries.
3. **You close it** with `/bitacora`, which writes down what was done and the next step.
4. **Another day you open a new one**, instead of dragging the whole previous conversation along.

The state of each project is kept in the **vault**, a folder of Markdown notes that you can open and edit
with Obsidian. The notes are yours and can be read without ManAgents.

## What it does

- **Projects and tasks.** Shows each project's overview, tasks and journal, and where to pick up. Boxes
  are ticked from the app.
- **New projects.** “+” creates the folder with git and its notes. If you like, Claude asks you questions
  and fills in the overview and the first tasks. “Delete project…” sends the folder and the notes to the system
  trash.
- **Sessions.** Lists the ones you already have with their context and cost, and warns about the ones
  that are too heavy. Opens and resumes them in a tab of the app or in your terminal.
- **Live.** Next to the session, it shows the context, the files and the skills it is using.
- **Autonomous agents.** You give them a task and they work alone, with limits and a report of what they
  did.
- **Enforced rules.** Whatever a program can check is always rejected the same way, instead of staying as an
  instruction the agent may overlook.
- **Services.** Starts, stops and shows the log of whatever the project needs: docker compose, or
  processes such as a backend or a frontend.
- **Cost and quota.** Keeps what was spent per project, even if you delete the conversations, and shows
  how much of your quota is used.

![A session inside the app, with the files and skills it uses live](docs/imagenes/en/sesion.webp)

*A session in the app. On the right, the context, the skills and the files as it touches them.*

The app starts ManAgents by itself. Closing the window leaves the sessions open, and they are still there when you open it
again; “Quit” closes them. It is written in Rust with GTK 4 and has its own terminal (VTE), so it needs no browser.

### The project's notes

![A project's journal, overview and tasks, the search box and archiving done tasks](docs/imagenes/en/notas.webp)

*The journal, the overview and the tasks come from the vault. The search box filters tasks and sessions,
and what you tick is saved in your notes.*

### Services

![Starting a project's website, reading its log and stopping it](docs/imagenes/en/servicios.webp)

*Starting a project's website, reading its log live and stopping it.*

### Web panel

The same work can be done from the browser, for instance where the app cannot be installed. The `managents` command starts
the panel and opens it; Ctrl+C stops it:

```bash
managents                 # starts on a free port and opens the browser
managents --no-open       # only prints the link
managents --port 8800     # on a fixed port
```

![Two sessions from different projects open in tabs, with each one's tasks](docs/imagenes/en/varias-sesiones.webp)

*One tab per session, from any project. While one works you can go back to the cockpit or open another,
and keep the project's tasks beside it.*

The app and the panel are two faces of the same server. To use both at once, start `managents` first: the app joins it and
both show the same sessions. [What changes between them](escritorio/PARIDAD.md) (in Spanish) is kept up to date.

The images were recorded on the demo (`managents-escritorio --demo`): the projects are made up and the models are
simulated.

ManAgents only listens on your computer (`127.0.0.1`) and calls no model: browsing it spends no tokens.
The sessions and agents you open do.

## Autonomous agents

An autonomous agent takes a task and works on it without you being there.

![Launching an agent on a task, following its log, reading its report and keeping it](docs/imagenes/en/agente.webp)

*Launching an agent, following its log, reading the report and keeping it. The model is simulated; the
report is written by ManAgents.*

To use one:

1. **Mark the task** with `#auto` in `Tareas.md`. Small, closed tasks work well: ones that can be checked
   and do not need a decision from you:

   ```markdown
   - [ ] Add a test for the importer's empty dates #auto
   ```

2. **Press “Launch agent”** on that task and choose the model.
3. **Read its report** when it finishes. The task will have gone from `#auto` to `#revisar` (to review).
4. **Review its branch** and merge it yourself, if it convinces you.

With Claude Code, first open `claude` once in the project's folder and once in the vault's, and accept the
trust prompt: otherwise it refuses to launch the agent.

Each agent works within these limits:

- It has its own git *worktree* and branch, and does not touch your working copy.
- It is instructed not to `git push`, merge or open a PR.
- It stops when it reaches its time limit, 30 minutes by default, even if you close ManAgents.
- If it needs a decision, it leaves the question in the journal and finishes.

The **report** is not what the agent says, but what ManAgents checks in its session and in git: commands it
ran and which ones failed, commits, files, duration and cost. Each of the agent's claims is marked
according to whether its proof was found. “Keep” saves it in the vault.

These limits prevent slips, but they are not a sandbox: the agent runs commands on your computer as your
user. With OpenCode, systemd also makes the disk it does not need read-only.

## Enforced rules

A skill is text: the agent reads it and decides whether to follow it. ManAgents can turn the instructions a
program is able to check into rules. They are enabled project by project and no model is involved: the same
action always gets the same answer.

| Control | What it rejects | When |
|---|---|---|
| Required reading | Editing a type of file without having loaded its skill | Before the edit |
| Commands and content | A command or a line that breaks a rule | Before it is run or written |
| Git | A commit that adds a line that breaks a rule, even with `--no-verify` | When the branch moves |

The first two are Claude Code hooks and also apply to its subagents and to the autonomous agent. The git one
applies to any tool, OpenCode included, and lives alongside the hooks the repo already has. The agent is told
the reason, so that it can correct itself. If a control fails, the action is blocked.

The rules go in the vault, in `Agente/Skills/<skill>/reglas.json`, next to each `SKILL.md`. The keys are in
Spanish:

```json
{
  "lectura": ["*.sql"],
  "reglas": [
    {
      "id": "merge-with-commit",
      "tipo": "orden",
      "patron": "^gh pr merge(?!.*--match-head-commit)",
      "motivo": "Pass --match-head-commit with the commit that passed CI.",
      "salta": ["gh pr merge 31 --squash"],
      "no_salta": ["gh pr merge 31 --match-head-commit c3f41cd"]
    }
  ]
}
```

`lectura` (reading) says which files require that skill, which must also be in `~/.claude/skills/`. Each rule
has a case that must be caught (`salta`) and one that must not (`no_salta`): if it does not meet them, nothing
is enabled. `tipo` is `orden` (a command) or `contenido` (added lines, in the files listed in `ficheros`).

```bash
managents reglas activar MyProject            # put the controls in place
managents reglas estado MyProject             # which ones are really in place
managents reglas permitir merge-with-commit   # one exception, for one time only
managents reglas apagar merge-with-commit     # stop applying it in this folder's project; `encender` turns it back on
managents reglas desactivar MyProject
```

“Rules…”, at the bottom of the project card, shows that same state and can enable them too. It
also lists each rule with what it does, when it triggers and its examples, and turns on the ones that are off. Turning
them off is done only from the terminal.

**Merging only with passing tests.** If GitHub protects the main branch, the server requires the tests. If the repo
is private and its plan does not allow protection, `activar` sets a local gate: nothing is pushed directly to the
main branch, and `gh pr merge` only goes through if the tests of that exact commit passed. You say which ones count,
a GitHub Actions workflow or commands that run on your machine:

```bash
managents reglas pruebas MyProject --ci CI --orden "npm test"
managents reglas probar                       # runs the commands and records the commit
```

You grant exceptions from your own terminal; the agent is refused that command. It needs Claude Code 2.1.295
or later and a git that supports hooks in its configuration (tested with 2.56). None of this is added to the
project's repo.

**What it does not guarantee.** A pattern sees the form, not the intention: the same mistake written another
way gets through. And the agent works as your user, so the known ways of turning the controls off are watched,
not every possible one. Whatever must never fail, require it on the server too, with CI and branch protection.

## Compatibility

### Agent tools

| | Claude Code | OpenCode | Codex |
|---|---|---|---|
| Open and resume sessions | Yes | Yes | No |
| List with context and cost | Yes | Yes | No |
| Live | Context, files and skills | Context and files | No |
| Autonomous agents | Yes, choosing the model | Yes, with the configured model | No |
| Quota | 5 hours and weekly (Pro or Max) | Usage in the last 5 hours | 5 hours and weekly ¹ |
| Cost ledger | Yes | Yes | Tokens only ¹ |
| Latest version tested | 2.1.354 | 1.19.6 | None with an account |

¹ Read from Codex's local logs. The format has not been checked with a real account.

OpenCode is detected on start and needs a model set in its configuration. ManAgents depends on options and
formats that these tools change often: with another version, something may stop working.

### System and programs

| Program | Needed? | What for |
|---|---|---|
| Linux | Yes | Not tested on macOS or Windows (nor with WSL) |
| Python 3.11 or later | Yes | Tested from 3.11 to 3.14 |
| GTK 4.14, libadwaita 1.5 and VTE 0.76, or later | For the app | Ubuntu 24.04 and Arch have them. To build it, also Rust 1.92 |
| A browser | For the web panel | Tested on Chrome and Firefox. The 3D scene uses WebGL; without it, the rest works |
| Claude Code or OpenCode | For sessions | “Create overview” and “Define it with Claude” always use Claude Code |
| git | For agents | Their worktrees and branches; `/bitacora` uses it too |
| User-level systemd | For agents and `proceso` services | The time limit and the background processes |
| Docker with Compose v2 | Optional | `compose` services |
| Konsole or another terminal | Optional | Opening sessions outside ManAgents and “Attach” on an agent. Konsole is the default; change it with `terminal` in the configuration |
| Obsidian | Optional | Reading and editing the vault comfortably; any editor will do |

## Installation

There are two pieces: the `managents` command, which does the work, and the app, which is its window.

### The `managents` command

With [pipx](https://pipx.pypa.io):

```bash
pipx install git+https://github.com/jesussb-dev/managents    # puts the `managents` command in ~/.local/bin
```

It installs no Python dependencies. The web libraries (three.js, xterm.js) and the typeface (Outfit) are
included, with no CDN.

To work on it, a link is enough: `ln -s "$PWD/bin/managents" ~/.local/bin/managents`. Use one way or the other,
because both take the same place.

Without the app, the command is enough to use the [web panel](#web-panel).

### Installing the desktop app

Install the command above first: the app needs it. Then download the `.tar.gz` from
[Releases](https://github.com/jesussb-dev/managents/releases) (x86_64, Ubuntu 24.04 or newer, or Arch) and run its installer:

```bash
sudo pacman -S --needed gtk4 libadwaita vte4    # Arch
sudo apt install libgtk-4-1 libadwaita-1-0 libvte-2.91-gtk4-0    # Ubuntu 24.04
tar xzf managents-escritorio-*.tar.gz
managents-escritorio-*/instalar.sh
```

It goes into `~/.local`, without `sudo`, and shows up in your menu as “ManAgents”. To update it, do the same with the new
download; `instalar.sh --uninstall` removes it and leaves your notes and sessions alone.

### Building the app

```bash
sudo pacman -S --needed base-devel rust gtk4 libadwaita vte4    # Arch
sudo apt install build-essential pkg-config libgtk-4-dev libadwaita-1-dev libvte-2.91-gtk4-dev    # Ubuntu 24.04; Rust, with rustup
git clone https://github.com/jesussb-dev/managents && cd managents
escritorio/abrir.sh           # made-up projects
escritorio/abrir.sh --real    # your projects
escritorio/instalar.sh        # builds it and adds it to the menu
```

The first time it takes a couple of minutes to compile. With `--real` it uses your vault and your projects, so follow
[Getting started](#getting-started) first.

## Getting started

Try it first with made-up projects:

```bash
managents-escritorio --demo    # in the app
managents --demo               # in the browser
```

The demo lives in a temporary folder that is deleted on exit. It does not read or touch your projects,
spends no tokens and does not need Claude Code: it opens a program in its place that simulates a turn when
you type something.

To use it with your own:

1. **Create the vault** in `~/Boveda`, using [`managents/ejemplo/en/Boveda`](managents/ejemplo/en/Boveda) as a
   model. Copy at least `Agente/`, `Plantillas/` and `Inicio.md`; the example projects show you the format
   (`{{proyectos}}` and `{{hace:N}}` are placeholders that the demo fills in).
2. **Open ManAgents** from your menu; it starts what it needs. To use the browser instead, run `managents`.
3. **Choose a project.** Every folder in `~/Projects` is listed. In those with no overview, “Create
   overview” opens a session that writes it from the repo. To start one from scratch, press “+”.
4. **Press “New session”** and work. When you finish, type `/bitacora` (installed separately, see below).

### Language

ManAgents starts in your system's language, or in English if it has no texts in it. The round button in the
header changes it, keeps open sessions running and remembers your choice. New notes, the agents'
instructions and their reports are written in that language; the notes you already have are not touched.

Names inside the vault stay in Spanish in every language, because ManAgents looks for them:

| Name | What it is |
|---|---|
| `Boveda/` | The vault |
| `Ficha.md` | The project's overview. Its header has `proyecto` (name), `resumen` (summary; optionally `resumen_en` and `resumen_es`, for each language of the interface), `ruta` (path of the repo), `estado` (status) and `actualizada` (updated) |
| `Tareas.md`, `Tareas-hechas.md` | Open tasks and done tasks |
| `Bitacora.md` | The journal |
| `Mapa.md` | The map: where each thing is in the repo |
| `Informes/` | The agents' reports you kept |
| `Plantillas/`, `Agente/` | Templates; rules and lessons for the agent |
| `#auto`, `#revisar` | A task an agent can take; one it left for you to review |

### Configuration

Optional, in `~/.config/managents/config.json`. There is an [example](managents/ejemplo/en/config.json). The keys
are in Spanish too:

| Key | What it is | Default |
|---|---|---|
| `boveda`, `proyectos` | Folders of the notes and of the repos | `~/Boveda`, `~/Projects` |
| `sesiones`, `codex`, `opencode` | Where each tool keeps its data | Their usual places |
| `cache`, `datos` | What can be regenerated and what is kept | `~/.cache/managents`, `~/.local/share/managents` |
| `papelera` | The system trash, where deleted projects go | `~/.local/share/Trash` |
| `terminal` | Command that opens the external terminal; `{dir}` is the project | Konsole |
| `aviso_contexto` | Tokens from which a session counts as heavy | 150000 |
| `tope_resumen` | Characters of the startup summary | 7000 |
| `servicios` | Services of each project | None |
| `tope_agente` | Minutes an agent can work | 30 |
| `modelo_agente` | Model preselected when launching an agent | None |
| `herramienta`, `herramientas` | Default tool; OpenCode's model and executable | `claude-code`; whatever is detected |

## The `/bitacora` skill

The summary each session starts with comes from the vault, so someone has to keep it up to date. That is
the job of [`skills/en/bitacora`](skills/en/bitacora/SKILL.md), a Claude Code skill (*bitácora* is Spanish
for logbook): when you finish working you type `/bitacora` (or “let's wrap up”) and Claude writes down what
is needed to carry on another day in a new session, instead of resuming the previous one with all its
context.

In the project's folder inside the vault:

| Note | What it does |
|---|---|
| `Bitacora.md` | Adds an entry of 8 lines at most at the top: what was done, what was checked, what is left, the next step, and the branch and commit |
| `Tareas.md` | Moves the finished tasks to `Tareas-hechas.md` and adds the new ones, most urgent first |
| `Mapa.md` | Writes down where the things that were hard to find in the repo are |
| `Ficha.md` | Updates the status, only if it changed |

If a lesson came up that is useful for other projects, it suggests it and only saves it if you accept. If a
program can check it, it asks whether to add it as a [rule](#enforced-rules) too.
At the end it commits in the vault's repo; it does not touch the project's.

ManAgents shows what it writes: “Next step” appears in the cockpit as “Where to pick up”, and the latest
entry and the first five tasks go into the summary of the next session.

Installing with pipx does not include it. To have it in all your projects:

```bash
mkdir -p ~/.claude/skills/bitacora
curl -fsSL https://raw.githubusercontent.com/jesussb-dev/managents/main/skills/en/bitacora/SKILL.md \
  -o ~/.claude/skills/bitacora/SKILL.md
```

It assumes that the vault is in `~/Boveda` and is a git repo (`git init`). If yours is somewhere else,
change the path in that file.

## Development

```bash
python3 -m unittest discover -s tests -t .
```

The code and its comments are in Spanish. Each text on screen is written in Spanish in the code and
translated in `managents/textos/en.json`; a test fails if one is missing. To add a language, see the start of
[`managents/idioma.py`](managents/idioma.py).

The styles use Tailwind and are already compiled in `managents/web/estilo.css`. Only if you change classes in
the interface or `estilos/entrada.css`:

```bash
npm install            # once: installs Tailwind as a development tool
npm run css            # generates managents/web/estilo.css again
```

The desktop app is in `escritorio/`, with its own tests:

```bash
cd escritorio && cargo test --locked
```

## Documentation

In Spanish:

- [Design](docs/diseno.md): how it is made and why, the API and the configuration.
- [The session in the browser](docs/diseno-sesion-en-navegador.md): the terminal, “Live” and the orbit.
- [Enforced rules](docs/diseno-reglas.md): what each control covers and what it does not.
- [Desktop app](escritorio/PARIDAD.md): what it already does and what is missing compared with the web.
- [Claude Code](docs/herramientas/claude-code.md), [OpenCode](docs/herramientas/opencode.md) and
  [Codex](docs/herramientas/codex.md): how each one is integrated and what its limits are.

## Licence

[MIT](LICENSE). What is in `managents/web/vendor/` keeps its own, in the `LICENSE-*.txt` files in that folder.
