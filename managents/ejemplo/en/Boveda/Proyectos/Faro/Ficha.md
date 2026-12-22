---
proyecto: Faro
resumen: Weather alerts for small harbours
ruta: {{proyectos}}/Faro
estado: active
actualizada: {{hace:1}}
---

# Faro

## What it is

Website that warns small harbours when wind or waves are about to go over their threshold.
Python on the server and HTML with no dependencies on the page.

## Status ({{hace:1}})

- Email alerts work. In progress, a threshold for each harbour (branch `umbrales`).

## How to run it

```bash
python3 -m http.server 8765    # http://127.0.0.1:8765
```

## Where to look

| What | Where | How to read it |
|---|---|---|
| How an alert is worked out | `faro/avisos.py` | function `decidir` |
| The harbour's page | `index.html` | all of it, it is short |

## What matters most when working here

- An alert that does not go out is worse than one too many: when in doubt, warn.
