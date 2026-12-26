<h1 align="center"><img src="docs/imagenes/cabecera.svg" alt="ManAgents" width="100%"></h1>

<p align="center"><strong>Alle deine Projekte und ihre Coding-Agenten auf einem Bildschirm</strong></p>

<p align="center">
  <a href="README.md"><img src="docs/imagenes/idiomas/en.svg" alt="English" height="32"></a>
  <a href="README.es.md"><img src="docs/imagenes/idiomas/es.svg" alt="Español" height="32"></a>
  <a href="README.fr.md"><img src="docs/imagenes/idiomas/fr.svg" alt="Français" height="32"></a>
  <a href="README.de.md"><img src="docs/imagenes/idiomas/de-actual.svg" alt="Deutsch" height="32"></a>
  <a href="README.pt.md"><img src="docs/imagenes/idiomas/pt.svg" alt="Português" height="32"></a>
</p>

Desktop-App für Linux, um mehrere Projekte mit Coding-Agenten im Terminal zu führen, etwa mit
[Claude Code](https://claude.com/claude-code) und [OpenCode](https://opencode.ai). Auf einem Bildschirm zeigt
sie, worum es in jedem Projekt geht, seine Aufgaben, Sitzungen und Dienste und die **autonomen Agenten**, die
daran arbeiten. Es gibt sie auf Englisch und Spanisch; diese Anleitung nennt die Schaltflächen auf Englisch.

[Installieren](#installation) · [Mit erfundenen Projekten ausprobieren](#erste-schritte) · [Im Browser nutzen](#web-panel)

![Das Cockpit: Projekte, Sitzungen nach Kontext, Aufgaben und Dienste](docs/imagenes/en/cabina.webp)

*Das Cockpit. Jeder Planet ist eine Sitzung: je weiter vom Stern entfernt, desto mehr Kontext schleppt sie
mit. Nach einem `/clear` bleibt es derselbe Planet.*

## Warum

Eine lange Sitzung mit einem Agenten ist teuer: In einem großen Projekt kann sie 500.000 Tokens Kontext
überschreiten, und beim Fortsetzen werden alle erneut gesendet. ManAgents setzt auf kurze Sitzungen, die nicht
bei null anfangen:

1. **Du öffnest eine Sitzung** in der App, und sie startet mit einer kurzen Zusammenfassung des Projekts:
   worum es geht, welche Aufgaben offen sind und wo es weitergeht.
2. **Du arbeitest** darin, ohne die App zu verlassen, und siehst, wie viel Kontext sie trägt.
3. **Du schließt sie ab** mit `/bitacora`, das festhält, was erledigt wurde und was als Nächstes kommt.
4. **An einem anderen Tag öffnest du eine neue**, statt das ganze bisherige Gespräch mitzuschleppen.

Der Stand jedes Projekts liegt im **Vault**, einem Ordner mit Markdown-Notizen, den du mit Obsidian öffnen
und bearbeiten kannst. Die Notizen gehören dir und sind auch ohne ManAgents lesbar.

## Was es kann

- **Projekte und Aufgaben.** Zeigt Übersicht, Aufgaben und Logbuch jedes Projekts und wo es weitergeht.
  Kästchen werden direkt in der App abgehakt.
- **Neue Projekte.** „+“ legt den Ordner mit git und seinen Notizen an. Wenn du willst, stellt Claude dir
  Fragen und füllt die Übersicht und die ersten Aufgaben aus. „Delete project…“ verschiebt den Ordner und die Notizen
  in den Papierkorb des Systems.
- **Sitzungen.** Listet die vorhandenen mit Kontext und Kosten auf und warnt vor zu schweren. Öffnet sie und
  setzt sie fort, in einem Tab der App oder in deinem Terminal.
- **Live.** Zeigt neben der Sitzung den Kontext, die Dateien und die Skills, die sie gerade nutzt.
- **Autonome Agenten.** Du gibst ihnen eine Aufgabe, und sie arbeiten allein, mit Grenzen und einem Bericht
  über das Erledigte.
- **Durchgesetzte Regeln.** Was ein Programm prüfen kann, wird immer gleich abgelehnt, statt eine Anweisung zu
  bleiben, die der Agent übersehen kann.
- **Dienste.** Startet und stoppt, was das Projekt braucht, und zeigt das Protokoll: docker compose oder
  Prozesse wie ein Backend oder Frontend.
- **Kosten und Kontingent.** Bewahrt die Ausgaben pro Projekt auf, auch wenn du die Gespräche löschst, und
  zeigt, wie viel deines Kontingents verbraucht ist.

![Eine Sitzung in der App, mit den Dateien und Skills, die sie live nutzt](docs/imagenes/en/sesion.webp)

*Eine Sitzung in der App. Rechts der Kontext, die Skills und die Dateien, sobald sie angefasst werden.*

Die App startet ManAgents von selbst. Schließt du das Fenster, bleiben die Sitzungen offen und sind beim nächsten Öffnen
noch da; „Quit“ beendet sie. Sie ist in Rust mit GTK 4 geschrieben und hat ihr eigenes Terminal (VTE), braucht also keinen
Browser.

### Die Notizen des Projekts

![Logbuch, Übersicht und Aufgaben eines Projekts, die Suche und das Archivieren erledigter Aufgaben](docs/imagenes/en/notas.webp)

*Logbuch, Übersicht und Aufgaben kommen aus dem Vault. Die Suche filtert Aufgaben und Sitzungen, und was du
abhakst, wird in deinen Notizen gespeichert.*

### Dienste

![Die Website eines Projekts starten, ihr Protokoll lesen und sie stoppen](docs/imagenes/en/servicios.webp)

*Die Website eines Projekts starten, ihr Protokoll live lesen und sie stoppen.*

### Web-Panel

Dieselbe Arbeit geht auch im Browser, etwa dort, wo sich die App nicht installieren lässt. Der Befehl `managents` startet
das Panel und öffnet es; Strg+C beendet es:

```bash
managents                 # startet auf einem freien Port und öffnet den Browser
managents --no-open       # gibt nur den Link aus
managents --port 8800     # auf einem festen Port
```

![Zwei Sitzungen aus verschiedenen Projekten in Tabs, jeweils mit ihren Aufgaben](docs/imagenes/en/varias-sesiones.webp)

*Ein Tab pro Sitzung, aus jedem Projekt. Während eine arbeitet, kannst du zum Cockpit zurück oder eine
weitere öffnen und die Aufgaben des Projekts daneben behalten.*

App und Panel sind zwei Gesichter desselben Servers. Um beide gleichzeitig zu nutzen, starte zuerst `managents`: Die App
verbindet sich damit, und beide zeigen dieselben Sitzungen. [Was sich unterscheidet](escritorio/PARIDAD.md) (auf Spanisch),
wird aktuell gehalten.

Die Bilder wurden mit der Demo (`managents-escritorio --demo`) aufgenommen: Die Projekte sind erfunden, die Modelle
simuliert.

ManAgents lauscht nur auf deinem Rechner (`127.0.0.1`) und ruft kein Modell auf: Darin zu navigieren
verbraucht keine Tokens. Die Sitzungen und Agenten, die du öffnest, schon.

## Autonome Agenten

Ein autonomer Agent übernimmt eine Aufgabe und arbeitet daran, ohne dass du dabei bist.

![Einen Agenten auf eine Aufgabe ansetzen, sein Protokoll verfolgen, seinen Bericht lesen und behalten](docs/imagenes/en/agente.webp)

*Einen Agenten starten, sein Protokoll verfolgen, den Bericht lesen und behalten. Das Modell ist simuliert;
den Bericht schreibt ManAgents.*

So geht es:

1. **Markiere die Aufgabe** mit `#auto` in `Tareas.md`. Gut geeignet sind kleine, abgeschlossene Aufgaben,
   die sich prüfen lassen und keine Entscheidung von dir brauchen:

   ```markdown
   - [ ] Einen Test für leere Datumswerte im Importer hinzufügen #auto
   ```

2. **Klicke auf „Launch agent“** bei dieser Aufgabe und wähle das Modell.
3. **Lies seinen Bericht**, wenn er fertig ist. Die Aufgabe ist dann von `#auto` zu `#revisar` (zu prüfen)
   gewechselt.
4. **Prüfe seinen Branch** und führe ihn selbst zusammen, wenn er dich überzeugt.

Öffne bei Claude Code vorher `claude` einmal im Ordner des Projekts und einmal in dem des Vaults und bestätige
die Vertrauensabfrage: Sonst weigert es sich, den Agenten zu starten.

Jeder Agent arbeitet innerhalb dieser Grenzen:

- Er hat einen eigenen git-*Worktree* und Branch und fasst deine Arbeitskopie nicht an.
- Er ist angewiesen, weder `git push` auszuführen noch zu mergen oder einen PR zu öffnen.
- Er stoppt bei Erreichen seines Zeitlimits, standardmäßig 30 Minuten, auch wenn du ManAgents schließt.
- Fehlt ihm eine Entscheidung, hinterlässt er die Frage im Logbuch und beendet die Arbeit.

Der **Bericht** ist nicht das, was der Agent erzählt, sondern das, was ManAgents in seiner Sitzung und in git
prüft: ausgeführte Befehle und welche davon fehlschlugen, Commits, Dateien, Dauer und Kosten. Jede Aussage des
Agenten ist danach markiert, ob ihr Beleg gefunden wurde. „Keep“ speichert ihn im Vault.

Diese Grenzen verhindern Versehen, sind aber keine Sandbox: Der Agent führt Befehle auf deinem Rechner mit
deinem Benutzer aus. Bei OpenCode macht systemd zusätzlich den nicht benötigten Teil der Festplatte
schreibgeschützt.

## Durchgesetzte Regeln

Ein Skill ist Text: Der Agent liest ihn und entscheidet, ob er sich daran hält. ManAgents kann Anweisungen, die
ein Programm prüfen kann, in Regeln verwandeln. Sie werden pro Projekt aktiviert, und kein Modell ist
beteiligt: Dieselbe Aktion bekommt immer dieselbe Antwort.

| Kontrolle | Was sie ablehnt | Wann |
|---|---|---|
| Pflichtlektüre | Einen Dateityp zu bearbeiten, ohne dessen Skill geladen zu haben | Vor der Bearbeitung |
| Befehle und Inhalt | Einen Befehl oder eine Zeile, die gegen eine Regel verstößt | Vor dem Ausführen oder Schreiben |
| Git | Einen Commit, der eine regelwidrige Zeile hinzufügt, auch mit `--no-verify` | Wenn sich der Branch bewegt |

Die ersten beiden sind Hooks von Claude Code und gelten auch für seine Subagenten und den autonomen Agenten.
Die von git gilt für jedes Werkzeug, auch OpenCode, und verträgt sich mit den Hooks, die das Repo schon hat.
Der Agent erfährt den Grund, damit er sich selbst korrigieren kann. Fällt eine Kontrolle aus, wird die Aktion
blockiert.

Die Regeln liegen im Vault unter `Agente/Skills/<skill>/reglas.json`, neben der jeweiligen `SKILL.md`. Die
Schlüssel sind auf Spanisch:

```json
{
  "lectura": ["*.sql"],
  "reglas": [
    {
      "id": "merge-mit-commit",
      "tipo": "orden",
      "patron": "^gh pr merge(?!.*--match-head-commit)",
      "motivo": "Gib --match-head-commit mit dem Commit an, der die CI bestanden hat.",
      "salta": ["gh pr merge 31 --squash"],
      "no_salta": ["gh pr merge 31 --match-head-commit c3f41cd"]
    }
  ]
}
```

`lectura` (Lektüre) nennt die Dateien, die diesen Skill verlangen; er muss auch in `~/.claude/skills/` liegen.
Jede Regel hat einen Fall, der anschlagen muss (`salta`), und einen, der es nicht darf (`no_salta`): Erfüllt sie
das nicht, wird nichts aktiviert. `tipo` ist `orden` (ein Befehl) oder `contenido` (hinzugefügte Zeilen, in den
unter `ficheros` genannten Dateien).

```bash
managents reglas activar MeinProjekt         # setzt die Kontrollen
managents reglas estado MeinProjekt          # welche wirklich aktiv sind
managents reglas permitir merge-mit-commit   # eine Ausnahme, nur für ein Mal
managents reglas apagar merge-mit-commit     # im Projekt dieses Ordners nicht mehr anwenden; `encender` schaltet sie wieder ein
managents reglas desactivar MeinProjekt
```

„Rules…“ unten auf der Projektkarte zeigt denselben Zustand und kann sie ebenfalls aktivieren.
Dort steht auch jede Regel mit dem, was sie tut, wann sie greift und ihren Beispielen, und ausgeschaltete lassen sich
wieder einschalten. Ausschalten geht nur im Terminal.

**Mergen nur mit bestandenen Tests.** Schützt GitHub den Hauptbranch, verlangt der Server die Tests. Ist das Repo
privat und erlaubt der Tarif keinen Schutz, richtet `activar` eine lokale Schranke ein: Direkt auf den Hauptbranch
wird nicht gepusht, und `gh pr merge` geht nur durch, wenn die Tests genau dieses Commits bestanden sind. Du legst
fest, welche zählen, ein GitHub-Actions-Workflow oder Befehle, die auf deinem Rechner laufen:

```bash
managents reglas pruebas MeinProjekt --ci CI --orden "npm test"
managents reglas probar                       # führt die Befehle aus und vermerkt den Commit
```

Ausnahmen gewährst du in deinem eigenen Terminal; dem Agenten wird dieser Befehl verweigert. Nötig sind Claude
Code 2.1.295 oder neuer und ein git, das Hooks in seiner Konfiguration unterstützt (getestet mit 2.56). Nichts
davon landet im Repo des Projekts.

**Was das nicht garantiert.** Ein Muster sieht die Form, nicht die Absicht: Derselbe Fehler, anders geschrieben,
kommt durch. Und der Agent arbeitet mit deinem Benutzer: Überwacht werden die bekannten Wege, die Kontrollen
abzuschalten, nicht alle denkbaren. Was nie schiefgehen darf, verlange auch auf dem Server, mit CI und
Branch-Schutz.

## Kompatibilität

### Agenten-Werkzeuge

| | Claude Code | OpenCode | Codex |
|---|---|---|---|
| Sitzungen öffnen und fortsetzen | Ja | Ja | Nein |
| Liste mit Kontext und Kosten | Ja | Ja | Nein |
| Live | Kontext, Dateien und Skills | Kontext und Dateien | Nein |
| Autonome Agenten | Ja, mit Modellwahl | Ja, mit dem konfigurierten Modell | Nein |
| Kontingent | 5 Stunden und wöchentlich (Pro oder Max) | Nutzung der letzten 5 Stunden | 5 Stunden und wöchentlich ¹ |
| Kostenbuch | Ja | Ja | Nur Tokens ¹ |
| Zuletzt getestete Version | 2.1.354 | 1.19.6 | Keine mit Konto |

¹ Aus den lokalen Protokollen von Codex gelesen. Das Format wurde nicht mit einem echten Konto geprüft.

OpenCode wird beim Start erkannt und braucht ein in seiner Konfiguration festgelegtes Modell. ManAgents hängt von
Optionen und Formaten ab, die diese Werkzeuge oft ändern: Mit einer anderen Version kann etwas nicht mehr
funktionieren.

### System und Programme

| Programm | Nötig? | Wofür |
|---|---|---|
| Linux | Ja | Nicht unter macOS oder Windows getestet (auch nicht mit WSL) |
| Python 3.11 oder neuer | Ja | Getestet von 3.11 bis 3.14 |
| GTK 4.14, libadwaita 1.5 und VTE 0.76 oder neuer | Für die App | In Ubuntu 24.04 und Arch enthalten. Zum Kompilieren auch Rust 1.92 |
| Ein Browser | Für das Web-Panel | Getestet mit Chrome und Firefox. Die 3D-Szene nutzt WebGL; ohne funktioniert der Rest |
| Claude Code oder OpenCode | Für Sitzungen | „Create overview“ und „Define it with Claude“ nutzen immer Claude Code |
| git | Für Agenten | Ihre Worktrees und Branches; `/bitacora` nutzt es ebenfalls |
| systemd auf Benutzerebene | Für Agenten und `proceso`-Dienste | Das Zeitlimit und die Hintergrundprozesse |
| Docker mit Compose v2 | Optional | `compose`-Dienste |
| Konsole oder ein anderes Terminal | Optional | Sitzungen außerhalb von ManAgents öffnen und „Attach“ bei einem Agenten. Standard ist Konsole; änderbar mit `terminal` in der Konfiguration |
| Obsidian | Optional | Den Vault bequem lesen und bearbeiten; jeder Editor geht |

## Installation

Es sind zwei Teile: der Befehl `managents`, der die Arbeit macht, und die App, die sein Fenster ist.

### Der Befehl `managents`

Mit [pipx](https://pipx.pypa.io):

```bash
pipx install git+https://github.com/jesussb-dev/managents    # legt den Befehl `managents` in ~/.local/bin ab
```

Es werden keine Python-Abhängigkeiten installiert. Die Web-Bibliotheken (three.js, xterm.js) und die Schrift
(Outfit) sind enthalten, ohne CDN.

Zum Entwickeln genügt ein Link: `ln -s "$PWD/bin/managents" ~/.local/bin/managents`. Nimm entweder das eine oder das
andere, denn beide belegen denselben Platz.

Ohne die App genügt der Befehl für das [Web-Panel](#web-panel).

### Die Desktop-App installieren

Installiere zuerst den Befehl von oben: Die App braucht ihn. Lade dann das `.tar.gz` von
[Releases](https://github.com/jesussb-dev/managents/releases) herunter (x86_64, ab Ubuntu 24.04, oder Arch) und starte das Installationsskript:

```bash
sudo pacman -S --needed gtk4 libadwaita vte4    # Arch
sudo apt install libgtk-4-1 libadwaita-1-0 libvte-2.91-gtk4-0    # Ubuntu 24.04
tar xzf managents-escritorio-*.tar.gz
managents-escritorio-*/instalar.sh
```

Sie landet in `~/.local`, ohne `sudo`, und erscheint im Menü als „ManAgents“. Zum Aktualisieren machst du dasselbe mit dem
neuen Download; `instalar.sh --uninstall` entfernt sie und lässt deine Notizen und Sitzungen unberührt.

### Die App kompilieren

```bash
sudo pacman -S --needed base-devel rust gtk4 libadwaita vte4    # Arch
sudo apt install build-essential pkg-config libgtk-4-dev libadwaita-1-dev libvte-2.91-gtk4-dev    # Ubuntu 24.04; Rust mit rustup
git clone https://github.com/jesussb-dev/managents && cd managents
escritorio/abrir.sh           # erfundene Projekte
escritorio/abrir.sh --real    # deine Projekte
escritorio/instalar.sh        # kompiliert sie und fügt sie dem Menü hinzu
```

Beim ersten Mal dauert das Kompilieren ein paar Minuten. Mit `--real` nutzt sie deinen Vault und deine Projekte; geh also
vorher die [ersten Schritte](#erste-schritte) durch.

## Erste Schritte

Probier es zuerst mit erfundenen Projekten aus:

```bash
managents-escritorio --demo    # in der App
managents --demo               # im Browser
```

Die Demo lebt in einem temporären Ordner, der beim Beenden gelöscht wird. Sie liest und berührt deine Projekte
nicht, verbraucht keine Tokens und braucht kein Claude Code: Stattdessen öffnet sie ein Programm, das eine
Antwort simuliert, wenn du etwas eingibst.

Mit deinen eigenen Projekten:

1. **Leg den Vault an** in `~/Boveda`, mit [`managents/ejemplo/en/Boveda`](managents/ejemplo/en/Boveda) (auf
   Englisch) als Vorlage. Kopiere mindestens `Agente/`, `Plantillas/` und `Inicio.md`; die Beispielprojekte
   zeigen das Format (`{{proyectos}}` und `{{hace:N}}` sind Platzhalter, die die Demo ausfüllt).
2. **Öffne ManAgents** über dein Menü; die App startet, was sie braucht. Wenn dir der Browser lieber ist, führe `managents` aus.
3. **Wähle ein Projekt.** Alle Ordner in `~/Projects` werden aufgelistet. Bei denen ohne Übersicht öffnet
   „Create overview“ eine Sitzung, die sie anhand des Repos schreibt. Um eines neu anzufangen, klicke auf „+“.
4. **Klicke auf „New session“** und arbeite. Gib am Ende `/bitacora` ein (wird separat installiert, siehe
   unten).

### Sprache

ManAgents startet in der Sprache deines Systems oder auf Englisch, wenn es dafür keine Texte hat; das gilt für
Deutsch. Der runde Knopf in der Kopfzeile wechselt sie, lässt offene Sitzungen weiterlaufen und merkt sich
deine Wahl. Neue Notizen, die Anweisungen an die Agenten und ihre Berichte werden in dieser Sprache
geschrieben; vorhandene Notizen bleiben unberührt.

Die Namen im Vault bleiben in jeder Sprache spanisch, weil ManAgents nach ihnen sucht:

| Name | Was es ist |
|---|---|
| `Boveda/` | Der Vault |
| `Ficha.md` | Die Übersicht des Projekts. Ihr Kopf enthält `proyecto` (Name), `resumen` (Zusammenfassung; optional `resumen_en` und `resumen_es` für jede Sprache der Oberfläche), `ruta` (Pfad des Repos), `estado` (Status) und `actualizada` (aktualisiert) |
| `Tareas.md`, `Tareas-hechas.md` | Offene und erledigte Aufgaben |
| `Bitacora.md` | Das Logbuch |
| `Mapa.md` | Die Karte: wo was im Repo liegt |
| `Informes/` | Die Berichte der Agenten, die du behalten hast |
| `Plantillas/`, `Agente/` | Vorlagen; Regeln und Lektionen für den Agenten |
| `#auto`, `#revisar` | Eine Aufgabe, die ein Agent übernehmen kann; eine, die er dir zum Prüfen hinterlassen hat |

### Konfiguration

Optional, in `~/.config/managents/config.json`. Es gibt ein [Beispiel](managents/ejemplo/en/config.json). Auch die
Schlüssel sind spanisch:

| Schlüssel | Was es ist | Standard |
|---|---|---|
| `boveda`, `proyectos` | Ordner der Notizen und der Repos | `~/Boveda`, `~/Projects` |
| `sesiones`, `codex`, `opencode` | Wo jedes Werkzeug seine Daten ablegt | Ihre üblichen Orte |
| `cache`, `datos` | Was neu erzeugt werden kann und was aufbewahrt wird | `~/.cache/managents`, `~/.local/share/managents` |
| `papelera` | Der Papierkorb des Systems, in den gelöschte Projekte kommen | `~/.local/share/Trash` |
| `terminal` | Befehl, der das externe Terminal öffnet; `{dir}` ist das Projekt | Konsole |
| `aviso_contexto` | Tokens, ab denen eine Sitzung als schwer gilt | 150000 |
| `tope_resumen` | Zeichen der Startzusammenfassung | 7000 |
| `servicios` | Dienste jedes Projekts | Keine |
| `tope_agente` | Minuten, die ein Agent arbeiten darf | 30 |
| `modelo_agente` | Vorausgewähltes Modell beim Start eines Agenten | Keines |
| `herramienta`, `herramientas` | Standardwerkzeug; Modell und Programm von OpenCode | `claude-code`; was erkannt wird |

## Der Skill `/bitacora`

Die Zusammenfassung, mit der jede Sitzung startet, kommt aus dem Vault, also muss ihn jemand aktuell halten.
Das übernimmt [`skills/en/bitacora`](skills/en/bitacora/SKILL.md), ein Skill für Claude Code (*bitácora* ist
Spanisch für Logbuch): Wenn du mit der Arbeit fertig bist, gibst du `/bitacora` ein, und Claude hält fest, was
nötig ist, um an einem anderen Tag in einer neuen Sitzung weiterzumachen, statt die vorige mit ihrem ganzen
Kontext fortzusetzen.

Im Ordner des Projekts innerhalb des Vaults:

| Notiz | Was er tut |
|---|---|
| `Bitacora.md` | Fügt oben einen Eintrag mit höchstens 8 Zeilen hinzu: was erledigt und was geprüft wurde, was offen ist, der nächste Schritt sowie Branch und Commit |
| `Tareas.md` | Verschiebt erledigte Aufgaben nach `Tareas-hechas.md` und ergänzt neue, die dringendsten zuerst |
| `Mapa.md` | Notiert, wo im Repo liegt, was schwer zu finden war |
| `Ficha.md` | Aktualisiert den Status, nur wenn er sich geändert hat |

Hat sich eine Lektion ergeben, die auch anderen Projekten nützt, schlägt er sie vor und speichert sie nur,
wenn du zustimmst. Kann ein Programm sie prüfen, fragt er, ob er sie auch als
[Regel](#durchgesetzte-regeln) hinzufügen soll. Am Ende macht er einen Commit im Repo des Vaults; das des Projekts rührt er nicht an.

ManAgents zeigt, was er schreibt: „Next step“ erscheint im Cockpit als „Where to pick up“, und der letzte
Eintrag und die ersten fünf Aufgaben gehen in die Zusammenfassung der nächsten Sitzung ein.

Die Installation mit pipx enthält ihn nicht. So hast du ihn in allen Projekten:

```bash
mkdir -p ~/.claude/skills/bitacora
curl -fsSL https://raw.githubusercontent.com/jesussb-dev/managents/main/skills/en/bitacora/SKILL.md \
  -o ~/.claude/skills/bitacora/SKILL.md
```

Er setzt voraus, dass der Vault in `~/Boveda` liegt und ein git-Repo ist (`git init`). Liegt deiner woanders,
ändere den Pfad in dieser Datei.

## Entwicklung

```bash
python3 -m unittest discover -s tests -t .
```

Der Code und seine Kommentare sind auf Spanisch. Jeder Text auf dem Bildschirm steht auf Spanisch im Code und
ist in `managents/textos/en.json` übersetzt; ein Test schlägt fehl, wenn einer fehlt. Wie man der Oberfläche eine
Sprache hinzufügt, steht am Anfang von [`managents/idioma.py`](managents/idioma.py).

Die Styles nutzen Tailwind und liegen fertig kompiliert in `managents/web/estilo.css`. Nur wenn du Klassen der
Oberfläche oder `estilos/entrada.css` änderst:

```bash
npm install            # einmalig: installiert Tailwind als Entwicklungswerkzeug
npm run css            # erzeugt managents/web/estilo.css neu
```

Die Desktop-App liegt in `escritorio/`, mit eigenen Tests:

```bash
cd escritorio && cargo test --locked
```

## Dokumentation

Auf Spanisch:

- [Entwurf](docs/diseno.md): wie es gebaut ist und warum, die API und die Konfiguration.
- [Die Sitzung im Browser](docs/diseno-sesion-en-navegador.md): das Terminal, „Live“ und die Umlaufbahn.
- [Durchgesetzte Regeln](docs/diseno-reglas.md): was jede Kontrolle abdeckt und was nicht.
- [Desktop-App](escritorio/PARIDAD.md): was sie schon kann und was ihr gegenüber dem Web noch fehlt.
- [Claude Code](docs/herramientas/claude-code.md), [OpenCode](docs/herramientas/opencode.md) und
  [Codex](docs/herramientas/codex.md): wie jedes eingebunden ist und wo seine Grenzen liegen.

## Lizenz

[MIT](LICENSE). Was in `managents/web/vendor/` liegt, behält seine eigene, in den Dateien `LICENSE-*.txt` in
diesem Ordner.
