# Cuota restante por herramienta y libro de coste por proyecto

Aprobado por el usuario el 2026-12-19. Tamaño: proyecto pequeño (dos piezas).

## Intención
Saber cuánto queda de la ventana de 5 h (y la semanal) de cada herramienta sin abrirla, para
decidir a quién dar trabajo; y tener una contabilidad de coste por proyecto que no dependa de que
Claude Code borre sus `.jsonl` (30 días por defecto) ni de que el usuario borre conversaciones.

## Objetivos
- Mostrar en cada sesión y en la cabina: ventana 5 h, semanal y hora de reinicio.
- Libro de coste por proyecto, solo se añade, que sobrevive al borrado de sesiones.
- Misma interfaz de lector de cuota para Claude Code, Codex y OpenCode.

## No objetivos / anti-objetivos
- Recuperar costes ya borrados.
- Tocar la línea de estado personal del usuario si ya tiene una.
- Inventar un porcentaje: sin dato fiable se muestra «sin datos».

## Enfoque (elegido)
1. **Cuota, Claude Code.** Las sesiones lanzadas por el Gestor llevan una línea de estado propia
   (`--settings`) que escribe el último `rate_limits` (`five_hour`, `seven_day`:
   `used_percentage`, `resets_at`; solo Pro/Max y tras la primera respuesta) en un fichero del
   Gestor. Ausente a veces (issue anthropics/claude-code#45133): «sin datos».
2. **Cuota, Codex.** Leer `$CODEX_HOME/sessions/AAAA/MM/DD/rollout-*.jsonl`: último evento
   `token_count` con `rate_limits` no nulo (`primary` 300 min, `secondary` 10 080 min, `used_percent`,
   `resets_at`). Dato tan fresco como la última actividad; si `resets_at` ya pasó, «sin datos».
   Esquema inestable entre versiones: fallar con mensaje claro. **Sin probar con un Codex real**
   (no hay cuenta): pruebas con rollouts de ejemplo.
3. **Cuota, OpenCode.** Sin ventana propia: solo gasto de las últimas 5 h (`export`/`stats`).
4. **Libro de coste.** Fichero que solo se añade en `~/.local/share/gestor/`, una línea por
   (proyecto, herramienta, sesión, coste, tokens, instante). Se actualiza al listar sesiones, al
   cerrarlas y con una importación inicial de lo existente; por sesión vale el máximo acumulado
   (Codex: total acumulado, no `last_token_usage`). Codex sin precio: tokens y «sin precio».
   El panel suma por proyecto y mes.

Alternativas descartadas: llamar a `account/rateLimits/read` de Codex (más complejo; solo si el
retraso molesta); leer coste solo de los `.jsonl` (se pierde al borrarlos).

## Orden
Claude Code (cuota) y libro de coste primero; Codex después; OpenCode (gasto 5 h) al final.

## Para el constructor
Cada herramienta ya vive tras `gestor/herramientas/`: el lector de cuota es una capacidad más del
adaptador. Servidor solo con biblioteca estándar. Pruebas vistas fallar antes de darlas por buenas.
