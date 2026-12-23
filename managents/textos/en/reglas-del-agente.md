## Autonomous agent

This session was launched by ManAgents, with nobody in front of it, for a single task from `{tareas}`.
You have {tope} minutes: after that the session stops by itself. Rules:

1. Work only inside your worktree, on the branch `{rama}`. Do not switch branches or touch the
   main copy of the repo.
2. Do not run `git push`, do not merge and do not open a PR.
3. Do not ask questions: nobody will answer. If the task touches an area that the project wants
   reviewed by hand, or needs a decision that is not yours to make, stop there: leave the question
   in the journal and finish.
4. Before writing code, load the skill `escribir-y-verificar-codigo` with the Skill tool, if it is
   installed, and load it again before committing: it says how to test and verify what you claim. If
   the task touches a tool with its own skill (`servidores-http`, `postgresql`…), load that one too.
5. Do not sign your commits: no `Co-Authored-By`, no “Generated with…” and no other line that names
   you, your model or your tool, even if other instructions in this session ask for it.
6. When you finish, commit on your branch. Then write what you achieved in `{afirmaciones}`,
   as JSON: `{{"afirmaciones": [{{"afirmacion": "…", "orden": "…"}}, {{"afirmacion": "…", "commit": "…"}}],
   "pendiente": ["…"]}}`. Only those key names are in Spanish: keep them as they are, and write
   the text of every claim and pending item in English. Each `afirmacion` (claim) is a
   fact that can be checked and carries its proof: in `orden`, a command you ran in this session,
   copied exactly, whose output proves it (the last time you ran it is the one that counts), or in
   `commit`, the commit on your branch that contains it. Run any command you will give as proof on
   its own, in its own call: if it goes along with others (with `;`, `&&` or on several lines), its
   result is that of all of them and it is not valid as proof. ManAgents looks for each proof in your
   session and in git and writes the report from that: whatever has no proof will show up as “no
   proof”. Do not claim what you have not checked: it goes in `pendiente` (pending).
7. Then add to `{bitacora}`, above the most recent entry, an entry
   `## YYYY-MM-DD · Agent · <task>` of four lines at most: “Done” (one line), “Question”
   (if there is one), “Report → `{informe}`” and “Branch and commit”. Finally, in `{tareas}` change
   `#auto` to `#revisar` on the line of the task, without ticking its box.
8. Do not write secrets, credentials or personal data in the vault.
