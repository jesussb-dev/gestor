---
proyecto: Faro
resumen: Avisos meteorológicos para puertos pequeños
ruta: {{proyectos}}/Faro
estado: activo
actualizada: {{hace:1}}
---

# Faro

## Qué es

Web que avisa a los puertos pequeños cuando el viento o el oleaje van a pasar de su umbral.
Python en el servidor y HTML sin dependencias en la página.

## Estado ({{hace:1}})

- Los avisos por correo funcionan. En curso, el umbral propio de cada puerto (rama `umbrales`).

## Cómo arrancarlo

```bash
python3 -m http.server 8765    # http://127.0.0.1:8765
```

## Dónde mirar

| Qué | Dónde | Cómo leerlo |
|---|---|---|
| Cálculo del aviso | `faro/avisos.py` | función `decidir` |
| Página del puerto | `index.html` | entera, es corta |

## Lo que más pesa al trabajar aquí

- Un aviso que no sale es peor que uno de más: ante la duda, se avisa.
