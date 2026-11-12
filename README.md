# Gestor

Panel web local para gestionar proyectos: de qué trata cada uno, sus tareas y su bitácora
(guardadas en una bóveda de Obsidian), sus sesiones de Claude Code con el contexto que arrastra
cada una, y un botón para abrir o reanudar una sesión con un resumen corto ya cargado.

Solo usa la biblioteca estándar de Python. La web no se compila; su única dependencia es
three.js, copiada en `gestor/web/vendor/` (sin CDN). No llama a ningún modelo: navegar por él
no gasta tokens.

```bash
gestor                 # arranca en 127.0.0.1, en un puerto libre, y abre el navegador
gestor --no-abrir      # solo imprime el enlace
python3 -m unittest discover -s tests -t .
```

`gestor` es un enlace en `~/.local/bin` a `bin/gestor`. El diseño y sus decisiones están en
[`docs/diseno.md`](docs/diseno.md).
