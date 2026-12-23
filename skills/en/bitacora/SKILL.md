---
name: bitacora
description: Closes the working session by leaving a record in the Obsidian vault (~/Boveda) — adds the project's journal entry, updates its tasks and its map, and suggests general lessons. Use it when the user types /bitacora, says “let's wrap up” or “log the session”, or asks to save the state so that another session can pick it up.
---

# Closing journal

Goal: let the next session pick this work up by reading about 2k tokens, instead of resuming this
session with all its context. Write little and be concrete: every extra line is paid for on every
future start.

The file names, the header keys, `#auto` and `#revisar` are in Spanish in every language, because
ManAgents looks for them by name. Write everything else in the language the notes are already in.

## Steps

1. **Project.** It is the one in the working folder. Its folder in the vault is
   `~/Boveda/Proyectos/<Name>/`: the one whose `Ficha.md` has a `ruta:` in its header equal to the
   root of the repo. If there is none, say so and write nothing.

2. **`Bitacora.md`** (the journal). Read only its first 30 lines. Insert an entry **above** the
   previous ones, below the title and the comment, in this format and with **8 lines at most**:

   ```markdown
   ## YYYY-MM-DD · <short title of the session>

   - Done: <what was finished>
   - Checked: <what was verified and with which command, or “not checked”>
   - Pending: <what is missing, if anything>
   - Next step: <the specific file, command or decision to start from>
   - Branch and commit: <branch> · <short hash, or “uncommitted”>
   ```

3. **`Tareas.md`** (open tasks). Take out the lines of the finished tasks and put them at the top of
   `Tareas-hechas.md` with the date in front (`- YYYY-MM-DD · text`). Add the new tasks that came
   up, one line each, in their area (Development, Production or Other). The first five go into the
   startup summary: leave the most urgent ones at the top.

4. **`Mapa.md`** (the map). If you had to explore the repo during the session to find something the
   map did not say, add its line (`topic → path · part to read`). Fix the ones that are no longer true.

5. **`Ficha.md`** (the overview). Only if the status of the project changed: update the “Status”
   section and the `actualizada:` date in the header. The file must not go over 5,000 characters.

6. **Lessons.** If the session leaves a lesson that is valid for other projects, suggest it to the
   user in one line, saying where it would go: the skill of the tool it is about
   (`~/Boveda/Agente/Skills/<tool>/SKILL.md`) or `~/Boveda/Agente/Lecciones/Proceso.md` if it does
   not depend on any. Add it there only if they accept. If the tool is new, create its skill by
   copying the format of another one, link it from `~/.claude/skills/` and add its row to
   `Agente/Lecciones.md`. If a program can check it by looking at a command or a line of code,
   without judging the intention, ask whether it “blocks” or is “read only”. If it blocks, also add its
   rule to that skill's `reglas.json`, with a real case that must be caught and a similar one that must
   not, and first `grep` the projects for legitimate uses it would reject. Lessons that are only valid for this project go to Claude Code's memory,
   not to the vault.

7. **History of the vault.** Commit what you wrote in the vault's repo, never in the project's:

   ```bash
   git -C ~/Boveda add -A && git -C ~/Boveda commit -q -m "Journal · <Name> · YYYY-MM-DD"
   ```

8. **Answer** with a short summary of what you wrote and where.

## Rules

- Never put secrets, credentials or personal data in the vault.
- Do not copy content from the repo into the vault: point to it (path and section).
- Do not touch the project's repo when closing: no commits and no changes.
