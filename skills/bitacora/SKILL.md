---
name: bitacora
description: Cierra la sesión de trabajo dejando constancia en la bóveda de Obsidian (~/Boveda) — añade la entrada de bitácora del proyecto, pone al día sus tareas y su mapa, y propone lecciones generales. Úsala cuando el usuario escriba /bitacora, diga «cerramos», «apunta la sesión» o pida guardar el estado para retomarlo en otra sesión.
---

# Bitácora de cierre

Objetivo: que la próxima sesión retome este trabajo leyendo unos 2k tokens, en vez de reanudar
esta sesión con todo su contexto. Escribe poco y concreto: cada línea de más se paga en cada
arranque futuro.

## Pasos

1. **Proyecto.** Es el de la carpeta de trabajo. Su carpeta en la bóveda es
   `~/Boveda/Proyectos/<Nombre>/`: la que tiene en la cabecera de `Ficha.md` un `ruta:` igual a
   la raíz del repo. Si no existe, dilo y no escribas nada.

2. **`Bitacora.md`.** Lee solo sus 30 primeras líneas. Inserta una entrada **encima** de las
   anteriores, debajo del título y del comentario, con este formato y **8 líneas como máximo**:

   ```markdown
   ## AAAA-MM-DD · <título corto de la sesión>

   - Hecho: <qué quedó terminado>
   - Comprobado: <qué se verificó y con qué orden, o «sin comprobar»>
   - Pendiente: <qué falta, si falta algo>
   - Seguir por: <fichero, orden o decisión concreta por la que empezar>
   - Rama y commit: <rama> · <hash corto, o «sin confirmar»>
   ```

3. **`Tareas.md`.** Quita las líneas de las tareas terminadas y ponlas al principio de
   `Tareas-hechas.md` con la fecha delante (`- AAAA-MM-DD · texto`). Añade las tareas nuevas que
   hayan salido, una línea cada una, en su ámbito (Desarrollo, Producción u Otros). Las cinco
   primeras entran en el resumen de arranque: deja arriba las más urgentes.

4. **`Mapa.md`.** Si en la sesión hubo que explorar el repo para encontrar algo que el mapa no
   decía, añade su línea (`tema → ruta · parte que leer`). Corrige las que ya no sean ciertas.

5. **`Ficha.md`.** Solo si cambió el estado del proyecto: actualiza la sección «Estado» y la
   fecha `actualizada:` de la cabecera. La ficha no pasa de 5.000 caracteres.

6. **Lecciones.** Si de la sesión sale una lección válida para otros proyectos, propónsela al
   usuario en una línea, diciendo dónde iría: la skill de la herramienta a la que se refiere
   (`~/Boveda/Agente/Skills/<herramienta>/SKILL.md`: `java-maven`, `postgresql`, `git-github`…) o
   `~/Boveda/Agente/Lecciones/Proceso.md` si no depende de ninguna. Solo si acepta, añádela allí.
   Si la herramienta es nueva, crea su skill copiando el formato de otra, enlázala desde
   `~/.claude/skills/` y añade su fila a `Agente/Lecciones.md`.
   Si un programa puede comprobarla mirando una orden o una línea de código, sin juzgar la intención,
   pregunta si «bloquea» o es «solo lectura». Si bloquea, añade también su regla al `reglas.json` de esa
   skill, con un caso real que deba saltar y otro parecido que no, y busca antes con `grep` en los
   proyectos usos legítimos que rechazaría. Las que solo valen para este proyecto van a la memoria de Claude Code, no a la bóveda.

7. **Historial de la bóveda.** Confirma lo escrito en el repo de la bóveda, nunca en el del
   proyecto:

   ```bash
   git -C ~/Boveda add -A && git -C ~/Boveda commit -q -m "Bitácora · <Nombre> · AAAA-MM-DD"
   ```

8. **Responde** con un resumen breve de lo que has escrito y dónde.

## Reglas

- Nunca secretos, credenciales ni datos personales en la bóveda.
- No copies a la bóveda contenido del repo: apunta a él (ruta y sección).
- No toques el repo del proyecto al cerrar: ni commits ni cambios.
