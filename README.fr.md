<h1 align="center"><img src="docs/imagenes/cabecera.svg" alt="ManAgents" width="100%"></h1>

<p align="center"><strong>Tous vos projets et leurs agents de programmation, sur un seul écran</strong></p>

<p align="center">
  <a href="README.md"><img src="docs/imagenes/idiomas/en.svg" alt="English" height="32"></a>
  <a href="README.es.md"><img src="docs/imagenes/idiomas/es.svg" alt="Español" height="32"></a>
  <a href="README.fr.md"><img src="docs/imagenes/idiomas/fr-actual.svg" alt="Français" height="32"></a>
  <a href="README.de.md"><img src="docs/imagenes/idiomas/de.svg" alt="Deutsch" height="32"></a>
  <a href="README.pt.md"><img src="docs/imagenes/idiomas/pt.svg" alt="Português" height="32"></a>
</p>

Application de bureau pour Linux qui permet de mener plusieurs projets avec des agents de programmation en
terminal comme [Claude Code](https://claude.com/claude-code) et [OpenCode](https://opencode.ai). Elle réunit sur un écran le
sujet de chaque projet, ses tâches, ses sessions, ses services et les **agents autonomes** qui y
travaillent. Elle est en anglais et en espagnol ; ce guide cite ses boutons en anglais.

[L'installer](#installation) · [L'essayer avec des projets inventés](#premiers-pas) · [L'utiliser dans le navigateur](#panneau-web)

![Le cockpit : projets, sessions selon leur contexte, tâches et services](docs/imagenes/en/cabina.webp)

*Le cockpit. Chaque planète est une session : plus elle est loin de l'étoile, plus elle traîne de contexte.
Après un `/clear`, c'est toujours la même planète.*

## Pourquoi

Une longue session avec un agent coûte cher : sur un gros projet, elle peut dépasser 500 000 tokens de
contexte, et la reprendre les renvoie tous. ManAgents propose des sessions courtes qui ne repartent pas de zéro :

1. **Vous ouvrez une session** depuis l'application et elle démarre avec un court résumé du projet : ce que
   c'est, les tâches ouvertes et où reprendre.
2. **Vous y travaillez** sans quitter l'application, en voyant combien de contexte elle porte.
3. **Vous la fermez** avec `/bitacora`, qui note ce qui a été fait et la prochaine étape.
4. **Un autre jour, vous en ouvrez une nouvelle**, au lieu de traîner toute la conversation précédente.

L'état de chaque projet est conservé dans le **coffre** (*vault*), un dossier de notes Markdown que vous
pouvez ouvrir et modifier avec Obsidian. Les notes sont à vous et se lisent sans ManAgents.

## Ce qu'il fait

- **Projets et tâches.** Affiche la fiche, les tâches et le journal de chaque projet, et où reprendre. Les
  cases se cochent depuis l'application.
- **Nouveaux projets.** « + » crée le dossier avec git et ses notes. Si vous le souhaitez, Claude vous pose
  des questions et remplit la fiche et les premières tâches. « Delete project… » envoie le dossier et les notes à la
  corbeille du système.
- **Sessions.** Liste celles que vous avez déjà, avec leur contexte et leur coût, et signale les plus
  lourdes. Les ouvre et les reprend dans un onglet de l'application ou dans votre terminal.
- **En direct.** À côté de la session, montre le contexte, les fichiers et les skills qu'elle utilise.
- **Agents autonomes.** Vous leur confiez une tâche et ils travaillent seuls, avec des limites et un rapport
  de ce qu'ils ont fait.
- **Règles appliquées.** Ce qu'un programme peut vérifier est toujours refusé de la même façon, au lieu de
  rester une consigne que l'agent peut négliger.
- **Services.** Démarre, arrête et montre le journal de ce dont le projet a besoin : docker compose, ou des
  processus comme un backend ou un frontend.
- **Coût et quota.** Garde ce qui a été dépensé par projet, même si vous supprimez les conversations, et
  montre la part de votre quota déjà utilisée.

![Une session dans l'application, avec les fichiers et les skills qu'elle utilise en direct](docs/imagenes/en/sesion.webp)

*Une session dans l'application. À droite, le contexte, les skills et les fichiers au fur et à mesure.*

L'application démarre ManAgents toute seule. Fermer la fenêtre laisse les sessions ouvertes, et vous les retrouvez en la
rouvrant ; « Quit » les ferme. Elle est écrite en Rust avec GTK 4 et possède son propre terminal (VTE) : pas besoin de
navigateur.

### Les notes du projet

![Le journal, la fiche et les tâches d'un projet, la recherche et l'archivage des tâches terminées](docs/imagenes/en/notas.webp)

*Le journal, la fiche et les tâches viennent du coffre. La recherche filtre tâches et sessions, et ce que
vous cochez est enregistré dans vos notes.*

### Les services

![Démarrer le site d'un projet, lire son journal et l'arrêter](docs/imagenes/en/servicios.webp)

*Démarrer le site d'un projet, lire son journal en direct et l'arrêter.*

### Panneau web

Le même travail peut se faire dans le navigateur, par exemple là où l'application ne peut pas être installée. La commande
`managents` démarre le panneau et l'ouvre ; Ctrl+C l'arrête :

```bash
managents                 # démarre sur un port libre et ouvre le navigateur
managents --no-open       # affiche seulement le lien
managents --port 8800     # sur un port fixe
```

![Deux sessions de projets différents ouvertes dans des onglets, avec les tâches de chacune](docs/imagenes/en/varias-sesiones.webp)

*Un onglet par session, de n'importe quel projet. Pendant que l'une travaille, vous pouvez revenir au
cockpit ou en ouvrir une autre, en gardant les tâches du projet à côté.*

L'application et le panneau sont deux visages du même serveur. Pour utiliser les deux à la fois, démarrez d'abord
`managents` : l'application s'y connecte et les deux montrent les mêmes sessions. [Ce qui change de l'un à l'autre](escritorio/PARIDAD.md)
(en espagnol) est tenu à jour.

Les images ont été enregistrées sur la démonstration (`managents-escritorio --demo`) : les projets sont inventés et les
modèles, simulés.

ManAgents n'écoute que sur votre ordinateur (`127.0.0.1`) et n'appelle aucun modèle : y naviguer ne
consomme pas de tokens. Les sessions et les agents que vous ouvrez, si.

## Agents autonomes

Un agent autonome prend une tâche et y travaille sans que vous soyez là.

![Lancer un agent sur une tâche, suivre son journal, lire son rapport et le conserver](docs/imagenes/en/agente.webp)

*Lancer un agent, suivre son journal, lire le rapport et le conserver. Le modèle est simulé ; le rapport est
écrit par ManAgents.*

Pour en utiliser un :

1. **Marquez la tâche** avec `#auto` dans `Tareas.md`. Les petites tâches bien délimitées conviennent le
   mieux : vérifiables et sans décision à prendre de votre part :

   ```markdown
   - [ ] Ajouter un test pour les dates vides de l'importateur #auto
   ```

2. **Appuyez sur « Launch agent »** sur cette tâche et choisissez le modèle.
3. **Lisez son rapport** quand il a fini. La tâche sera passée de `#auto` à `#revisar` (à relire).
4. **Relisez sa branche** et fusionnez-la vous-même, si elle vous convainc.

Avec Claude Code, ouvrez d'abord `claude` une fois dans le dossier du projet et une fois dans celui du
coffre, et acceptez l'avis de confiance : sans cela, il refuse de lancer l'agent.

Chaque agent travaille dans ces limites :

- Il a son propre *worktree* git et sa branche, et ne touche pas à votre copie de travail.
- Il a pour consigne de ne pas faire de `git push`, ni fusionner, ni ouvrir de PR.
- Il s'arrête à sa limite de temps, 30 minutes par défaut, même si vous fermez ManAgents.
- S'il lui manque une décision, il laisse la question dans le journal et termine.

Le **rapport** n'est pas ce que raconte l'agent, mais ce que ManAgents vérifie dans sa session et dans git :
commandes exécutées et celles qui ont échoué, commits, fichiers, durée et coût. Chaque affirmation de
l'agent est marquée selon que sa preuve a été trouvée ou non. « Keep » l'enregistre dans le coffre.

Ces limites évitent les étourderies, mais ce n'est pas un environnement isolé : l'agent exécute des
commandes sur votre ordinateur avec votre utilisateur. Avec OpenCode, systemd met en plus en lecture seule
le disque dont il n'a pas besoin.

## Règles appliquées

Une skill est du texte : l'agent la lit et décide s'il la suit. ManAgents peut transformer en règles les
consignes qu'un programme sait vérifier. Elles s'activent projet par projet et aucun modèle n'intervient : la
même action reçoit toujours la même réponse.

| Contrôle | Ce qu'il refuse | Quand |
|---|---|---|
| Lecture obligatoire | Modifier un type de fichier sans avoir chargé sa skill | Avant la modification |
| Commandes et contenu | Une commande ou une ligne qui enfreint une règle | Avant de l'exécuter ou de l'écrire |
| Git | Un commit qui ajoute une ligne contraire à une règle, même avec `--no-verify` | Quand la branche bouge |

Les deux premiers sont des hooks de Claude Code et valent aussi pour ses sous-agents et pour l'agent autonome.
Celui de git vaut pour n'importe quel outil, OpenCode compris, et cohabite avec les hooks que le dépôt a déjà.
L'agent reçoit le motif, pour pouvoir se corriger seul. Si un contrôle tombe en panne, l'action est bloquée.

Les règles vont dans le coffre, dans `Agente/Skills/<skill>/reglas.json`, à côté de chaque `SKILL.md`. Les clés
sont en espagnol :

```json
{
  "lectura": ["*.sql"],
  "reglas": [
    {
      "id": "fusion-avec-commit",
      "tipo": "orden",
      "patron": "^gh pr merge(?!.*--match-head-commit)",
      "motivo": "Passez --match-head-commit avec le commit qui a réussi la CI.",
      "salta": ["gh pr merge 31 --squash"],
      "no_salta": ["gh pr merge 31 --match-head-commit c3f41cd"]
    }
  ]
}
```

`lectura` (lecture) indique les fichiers qui exigent cette skill, qui doit aussi se trouver dans
`~/.claude/skills/`. Chaque règle a un cas qui doit être refusé (`salta`) et un autre qui ne doit pas l'être
(`no_salta`) : si elle ne les respecte pas, rien n'est activé. `tipo` vaut `orden` (une commande) ou `contenido`
(les lignes ajoutées, dans les fichiers indiqués par `ficheros`).

```bash
managents reglas activar MonProjet             # met les contrôles en place
managents reglas estado MonProjet              # ceux qui sont vraiment en place
managents reglas permitir fusion-avec-commit   # une exception, pour une seule fois
managents reglas apagar fusion-avec-commit     # ne plus l'appliquer dans le projet de ce dossier ; `encender` la rétablit
managents reglas desactivar MonProjet
```

« Rules… », en bas de la fiche du projet, montre ce même état et permet aussi de les activer.
Elle liste aussi chaque règle avec ce qu'elle fait, quand elle se déclenche et ses exemples, et réactive celles qui sont
désactivées. Les désactiver se fait uniquement depuis le terminal.

**Fusionner seulement si les tests passent.** Si GitHub protège la branche principale, c'est le serveur qui exige les
tests. Si le dépôt est privé et que son offre ne permet pas de la protéger, `activar` met en place une barrière locale :
rien n'est poussé directement sur la branche principale, et `gh pr merge` ne passe que si les tests de ce commit précis
ont réussi. Vous dites lesquels comptent, un workflow GitHub Actions ou des commandes exécutées sur votre machine :

```bash
managents reglas pruebas MonProjet --ci CI --orden "npm test"
managents reglas probar                       # exécute les commandes et note le commit
```

Vous accordez les exceptions depuis votre propre terminal ; cette commande est refusée à l'agent. Il faut Claude
Code 2.1.295 ou plus récent et un git qui accepte des hooks dans sa configuration (testé avec 2.56). Rien de tout
cela n'est ajouté au dépôt du projet.

**Ce que cela ne garantit pas.** Un motif voit la forme, pas l'intention : la même erreur écrite autrement passe.
Et l'agent travaille avec votre utilisateur : les moyens connus de désactiver les contrôles sont surveillés, pas
tous les moyens possibles. Ce qui ne doit jamais échouer, exigez-le aussi sur le serveur, avec la CI et la
protection de branche.

## Compatibilité

### Outils d'agents

| | Claude Code | OpenCode | Codex |
|---|---|---|---|
| Ouvrir et reprendre des sessions | Oui | Oui | Non |
| Liste avec contexte et coût | Oui | Oui | Non |
| En direct | Contexte, fichiers et skills | Contexte et fichiers | Non |
| Agents autonomes | Oui, en choisissant le modèle | Oui, avec le modèle configuré | Non |
| Quota | 5 heures et hebdomadaire (Pro ou Max) | Usage des 5 dernières heures | 5 heures et hebdomadaire ¹ |
| Registre des coûts | Oui | Oui | Tokens seulement ¹ |
| Dernière version testée | 2.1.354 | 1.19.6 | Aucune avec un compte |

¹ Lu dans les journaux locaux de Codex. Le format n'a pas été vérifié avec un vrai compte.

OpenCode est détecté au démarrage et a besoin d'un modèle fixé dans sa configuration. ManAgents dépend
d'options et de formats que ces outils changent souvent : avec une autre version, quelque chose peut cesser
de fonctionner.

### Système et programmes

| Programme | Nécessaire ? | Pour quoi |
|---|---|---|
| Linux | Oui | Non testé sur macOS ni Windows (ni avec WSL) |
| Python 3.11 ou ultérieur | Oui | Testé de 3.11 à 3.14 |
| GTK 4.14, libadwaita 1.5 et VTE 0.76, ou ultérieurs | Pour l'application | Ubuntu 24.04 et Arch les fournissent. Pour la compiler, aussi Rust 1.92 |
| Un navigateur | Pour le panneau web | Testé sur Chrome et Firefox. La scène 3D utilise WebGL ; sans lui, le reste fonctionne |
| Claude Code ou OpenCode | Pour les sessions | « Create overview » et « Define it with Claude » utilisent toujours Claude Code |
| git | Pour les agents | Leurs worktrees et branches ; `/bitacora` l'utilise aussi |
| systemd utilisateur | Pour les agents et les services `proceso` | La limite de temps et les processus en arrière-plan |
| Docker avec Compose v2 | Facultatif | Les services `compose` |
| Konsole ou un autre terminal | Facultatif | Ouvrir des sessions hors de ManAgents et « Attach » sur un agent. Konsole par défaut ; se change avec `terminal` dans la configuration |
| Obsidian | Facultatif | Lire et modifier le coffre confortablement ; tout éditeur convient |

## Installation

Il y a deux éléments : la commande `managents`, qui fait le travail, et l'application, qui en est la fenêtre.

### La commande `managents`

Avec [pipx](https://pipx.pypa.io) :

```bash
pipx install git+https://github.com/jesussb-dev/managents    # installe la commande `managents` dans ~/.local/bin
```

Aucune dépendance Python n'est installée. Les bibliothèques web (three.js, xterm.js) et la police (Outfit)
sont incluses, sans CDN.

Pour le développer, un lien suffit : `ln -s "$PWD/bin/managents" ~/.local/bin/managents`. Choisissez l'une ou
l'autre méthode, car les deux occupent la même place.

Sans l'application, la commande suffit pour utiliser le [panneau web](#panneau-web).

### Installer l'application de bureau

Installez d'abord la commande ci-dessus : l'application en a besoin. Téléchargez ensuite le `.tar.gz` depuis
[Releases](https://github.com/jesussb-dev/managents/releases) (x86_64, à partir d'Ubuntu 24.04, ou Arch) et lancez son installateur :

```bash
sudo pacman -S --needed gtk4 libadwaita vte4    # Arch
sudo apt install libgtk-4-1 libadwaita-1-0 libvte-2.91-gtk4-0    # Ubuntu 24.04
tar xzf managents-escritorio-*.tar.gz
managents-escritorio-*/instalar.sh
```

Elle va dans `~/.local`, sans `sudo`, et apparaît dans le menu sous le nom « ManAgents ». Pour la mettre à jour, faites de
même avec le nouveau téléchargement ; `instalar.sh --uninstall` la retire sans toucher à vos notes ni à vos sessions.

### Compiler l'application

```bash
sudo pacman -S --needed base-devel rust gtk4 libadwaita vte4    # Arch
sudo apt install build-essential pkg-config libgtk-4-dev libadwaita-1-dev libvte-2.91-gtk4-dev    # Ubuntu 24.04; Rust, avec rustup
git clone https://github.com/jesussb-dev/managents && cd managents
escritorio/abrir.sh           # projets inventés
escritorio/abrir.sh --real    # vos projets
escritorio/instalar.sh        # la compile et l'ajoute au menu
```

La première fois, la compilation prend quelques minutes. Avec `--real`, elle utilise votre coffre et vos projets : suivez
d'abord les [premiers pas](#premiers-pas).

## Premiers pas

Essayez-le d'abord avec des projets inventés :

```bash
managents-escritorio --demo    # dans l'application
managents --demo               # dans le navigateur
```

La démonstration vit dans un dossier temporaire supprimé à la sortie. Elle ne lit ni ne touche vos projets,
ne consomme pas de tokens et n'a pas besoin de Claude Code : elle ouvre à sa place un programme qui simule un
tour quand vous écrivez quelque chose.

Pour l'utiliser avec les vôtres :

1. **Créez le coffre** dans `~/Boveda`, en prenant [`managents/ejemplo/en/Boveda`](managents/ejemplo/en/Boveda)
   (en anglais) comme modèle. Copiez au moins `Agente/`, `Plantillas/` et `Inicio.md` ; les projets d'exemple
   montrent le format (`{{proyectos}}` et `{{hace:N}}` sont des emplacements que la démonstration remplit).
2. **Ouvrez ManAgents** depuis votre menu ; l'application démarre ce qu'il lui faut. Si vous préférez le navigateur, lancez
   `managents`.
3. **Choisissez un projet.** Tous les dossiers de `~/Projects` sont listés. Pour ceux qui n'ont pas de fiche,
   « Create overview » ouvre une session qui la rédige à partir du dépôt. Pour partir de zéro, appuyez sur
   « + ».
4. **Appuyez sur « New session »** et travaillez. À la fin, tapez `/bitacora` (installée à part, voir plus
   bas).

### Langue

ManAgents démarre dans la langue de votre système, ou en anglais s'il n'a pas de textes dans celle-ci : c'est le
cas du français. Le bouton rond de l'en-tête la change, garde les sessions ouvertes et retient votre choix.
Les nouvelles notes, les consignes des agents et leurs rapports sont écrits dans cette langue ; vos notes
existantes ne sont pas modifiées.

Les noms à l'intérieur du coffre restent en espagnol dans toutes les langues, car ManAgents les cherche :

| Nom | Ce que c'est |
|---|---|
| `Boveda/` | Le coffre |
| `Ficha.md` | La fiche du projet. Son en-tête contient `proyecto` (nom), `resumen` (résumé ; en option, `resumen_en` et `resumen_es`, pour chaque langue de l'interface), `ruta` (chemin du dépôt), `estado` (état) et `actualizada` (mise à jour) |
| `Tareas.md`, `Tareas-hechas.md` | Tâches ouvertes et tâches terminées |
| `Bitacora.md` | Le journal |
| `Mapa.md` | La carte : où se trouve chaque chose dans le dépôt |
| `Informes/` | Les rapports d'agents que vous avez conservés |
| `Plantillas/`, `Agente/` | Modèles ; règles et leçons pour l'agent |
| `#auto`, `#revisar` | Une tâche qu'un agent peut prendre ; une qu'il vous a laissée à relire |

### Configuration

Facultative, dans `~/.config/managents/config.json`. Il y a un [exemple](managents/ejemplo/en/config.json). Les
clés sont aussi en espagnol :

| Clé | Ce que c'est | Par défaut |
|---|---|---|
| `boveda`, `proyectos` | Dossiers des notes et des dépôts | `~/Boveda`, `~/Projects` |
| `sesiones`, `codex`, `opencode` | Où chaque outil garde ses données | Leurs emplacements habituels |
| `cache`, `datos` | Ce qui peut être régénéré et ce qui est conservé | `~/.cache/managents`, `~/.local/share/managents` |
| `papelera` | La corbeille du système, où vont les projets supprimés | `~/.local/share/Trash` |
| `terminal` | Commande qui ouvre le terminal externe ; `{dir}` est le projet | Konsole |
| `aviso_contexto` | Tokens à partir desquels une session est jugée lourde | 150000 |
| `tope_resumen` | Caractères du résumé de démarrage | 7000 |
| `servicios` | Services de chaque projet | Aucun |
| `tope_agente` | Minutes pendant lesquelles un agent peut travailler | 30 |
| `modelo_agente` | Modèle présélectionné au lancement d'un agent | Aucun |
| `herramienta`, `herramientas` | Outil par défaut ; modèle et exécutable d'OpenCode | `claude-code` ; ce qui est détecté |

## La skill `/bitacora`

Le résumé avec lequel démarre chaque session vient du coffre, il faut donc que quelqu'un le tienne à jour.
C'est le rôle de [`skills/en/bitacora`](skills/en/bitacora/SKILL.md), une skill de Claude Code (*bitácora*
veut dire « journal de bord » en espagnol) : quand vous avez fini de travailler, vous tapez `/bitacora` et
Claude note ce qu'il faut pour continuer un autre jour dans une nouvelle session, au lieu de reprendre la
précédente avec tout son contexte.

Dans le dossier du projet, à l'intérieur du coffre :

| Note | Ce qu'elle fait |
|---|---|
| `Bitacora.md` | Ajoute en haut une entrée de 8 lignes maximum : ce qui a été fait, ce qui a été vérifié, ce qui reste, la prochaine étape, la branche et le commit |
| `Tareas.md` | Déplace les tâches terminées vers `Tareas-hechas.md` et ajoute les nouvelles, les plus urgentes d'abord |
| `Mapa.md` | Note où se trouve ce qui a été difficile à trouver dans le dépôt |
| `Ficha.md` | Met à jour l'état, seulement s'il a changé |

Si une leçon utile à d'autres projets est apparue, elle la propose et ne l'enregistre que si vous acceptez.
Si un programme peut la vérifier, elle demande s'il faut aussi en faire une [règle](#règles-appliquées).
À la fin, elle fait un commit dans le dépôt du coffre ; elle ne touche pas à celui du projet.

ManAgents montre ce qu'elle écrit : « Next step » apparaît dans le cockpit sous « Where to pick up », et la
dernière entrée et les cinq premières tâches entrent dans le résumé de la session suivante.

L'installation avec pipx ne l'inclut pas. Pour l'avoir dans tous vos projets :

```bash
mkdir -p ~/.claude/skills/bitacora
curl -fsSL https://raw.githubusercontent.com/jesussb-dev/managents/main/skills/en/bitacora/SKILL.md \
  -o ~/.claude/skills/bitacora/SKILL.md
```

Elle suppose que le coffre est dans `~/Boveda` et que c'est un dépôt git (`git init`). Si le vôtre est
ailleurs, changez le chemin dans ce fichier.

## Développement

```bash
python3 -m unittest discover -s tests -t .
```

Le code et ses commentaires sont en espagnol. Chaque texte affiché est écrit en espagnol dans le code et
traduit dans `managents/textos/en.json` ; un test échoue s'il en manque un. Pour ajouter une langue à l'interface,
voyez le début de [`managents/idioma.py`](managents/idioma.py).

Les styles utilisent Tailwind et sont déjà compilés dans `managents/web/estilo.css`. Seulement si vous changez
des classes de l'interface ou `estilos/entrada.css` :

```bash
npm install            # une fois : installe Tailwind comme outil de développement
npm run css            # régénère managents/web/estilo.css
```

L'application de bureau se trouve dans `escritorio/`, avec ses propres tests :

```bash
cd escritorio && cargo test --locked
```

## Documentation

En espagnol :

- [Conception](docs/diseno.md) : comment c'est fait et pourquoi, l'API et la configuration.
- [La session dans le navigateur](docs/diseno-sesion-en-navegador.md) : le terminal, « Live » et l'orbite.
- [Règles appliquées](docs/diseno-reglas.md) : ce que chaque contrôle couvre et ce qu'il ne couvre pas.
- [Application de bureau](escritorio/PARIDAD.md) : ce qu'elle fait déjà et ce qui lui manque par rapport au web.
- [Claude Code](docs/herramientas/claude-code.md), [OpenCode](docs/herramientas/opencode.md) et
  [Codex](docs/herramientas/codex.md) : comment chacun est intégré et quelles sont ses limites.

## Licence

[MIT](LICENSE). Ce qui se trouve dans `managents/web/vendor/` conserve la sienne, dans les fichiers
`LICENSE-*.txt` de ce dossier.
