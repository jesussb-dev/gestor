# Paridad con la web

Lo que hace la web y tiene que hacer la aplicación. Sale de `docs/diseno.md`, `docs/diseno-sesion-en-navegador.md`,
`managents/web/` y los guiones de `herramientas/navegador/`. Se marca al comprobarlo en la aplicación en marcha, no al
escribirlo. Lo que cambie a propósito se dice aquí.

## Arranque y conexión

- [x] Encuentra el ManAgents en marcha y, si no lo hay, arranca uno
- [x] Si se corta el flujo reintenta a 1, 2 y 5 s; con otra llave, deja de insistir
- [ ] Al perder la conexión lo dice en la sesión («Reintentando…») y al volver repinta sin restos
- [ ] Si el servidor es otro (se reinició), se conecta a él sin cerrar la ventana
- [ ] Cerrar la ventana no cierra las sesiones; «Salir» sí, con confirmación si hay alguna viva (en la web, parar `managents`)
- [ ] Al volver, está elegido el último proyecto

## Sesiones abiertas

- [ ] «Nueva sesión» con la herramienta del proyecto; «Abrir con» solo enseña lo detectado, y tachado con su motivo lo que no se puede usar
- [ ] Nace con el tamaño del hueco; al cambiarlo, la sesión se entera
- [ ] Teclas en orden y en trozos de 8.192; pegar largo; tildes con tecla muerta; emojis de dos columnas
- [ ] Ctrl+Mayús+C y Ctrl+Mayús+V; el resto de atajos llega a la herramienta
- [ ] Repintar una sesión no le escribe nada (las respuestas de VTE a consultas antiguas se tiran)
- [ ] Una entrada por sesión, de cualquier proyecto; la terminada se ve apagada, conserva su pantalla y dice con qué código o señal acabó
- [ ] Cerrar una viva pide confirmación, que caduca a los 4 s; al cerrarla se pasa a la vecina
- [ ] Reanudar una sesión ya abierta lleva a la suya; la lista ofrece «Volver»
- [ ] «Abrir en Konsole», al crear y al reanudar
- [ ] Barra de carga mientras la herramienta instala lo de sus plugins, con cancelar
- [ ] Terminal a todo lo ancho
- [ ] Modelo y rama en la cabecera; tras `/clear`, la terminal pasa a ser la de la sesión nueva
- [ ] La sesión de OpenCode, con todo lo anterior

## Proyecto

- [ ] Lista de proyectos con tareas abiertas, «sin ficha» y carpeta que falta
- [ ] Nombre, resumen (en su idioma), estado, ruta y tamaño del resumen de arranque
- [ ] «Por dónde seguir» y salto a su entrada de la bitácora; sin ficha, «Crear ficha»
- [ ] Indicadores: gasto por sesión, acumulado del libro y tokens sin precio
- [ ] Sesiones por recientes, contexto o coste, con su barra, el umbral y la herramienta si no es Claude Code
- [ ] Borrar una conversación con confirmación en el sitio; nunca la que está abierta
- [ ] Tareas por ámbito: número de las que entran en el resumen, casilla, detalle, punteros, `#auto` y `#revisar`
- [ ] Marcar una tarea cuya línea ha cambiado no escribe nada y lo dice
- [ ] Archivar las hechas y ver las archivadas por fecha
- [ ] Bitácora con sus campos en cualquier idioma, y ficha en Markdown
- [ ] Buscador sin tildes ni mayúsculas en tareas y sesiones; Escape lo quita y devuelve el foco
- [ ] Crear un proyecto, con «Definirlo con Claude»
- [ ] Borrar un proyecto: impedimentos, avisos y escribir el nombre
- [ ] Reglas: controles, activar, encender una y las órdenes para copiar

## Trabajo en marcha

- [ ] «En vivo»: contexto y subida, archivos, los de ahora, skills y «hace 20 s»
- [ ] Pestañas «En vivo» y «Tareas»; al acabar un turno se releen las tareas y el gasto
- [ ] Cuota de la herramienta en uso: ventanas, reinicio, aviso al 85 %, y columnas por media hora en OpenCode
- [ ] Servicios: estado, puerto, contenedores, arrancar, parar y registro que se sigue leyendo
- [ ] Agentes: elegir modelo y lanzar, estado, tope, parar, adjuntar, registro y borrar
- [ ] Informes: borrador, conservar, guardados con su registro, marcas ✓ ✗ —
- [ ] Vigilancia solo con la ventana a la vista, más deprisa si algo cambia
- [ ] Español e inglés, sin cerrar sesiones al cambiar

## Escena

- [ ] Astro, planetas por contexto, coste y color; umbral, halo de abierta, fijación de la elegida y leyenda
- [ ] Girar arrastrando, doble clic para volver, elegir en la escena o en la lista
- [ ] Órbita en vivo: aro, umbral, 12 lunas, 6 rombos y rótulos
- [ ] Apagarla; sin gráfica, medidor plano; quieta con «reducir movimiento» y si la ventana no se ve
- [ ] Baja sola de resolución si el equipo va justo

## Diferencias a propósito

- Una sola ventana: las sesiones abiertas cuelgan de su proyecto en la lista de la izquierda, y no hay modo cabina y modo sesión.
