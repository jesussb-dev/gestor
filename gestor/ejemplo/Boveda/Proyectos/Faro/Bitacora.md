# Bitácora — Faro

## {{hace:1}} · Aviso cuando falta una lectura

- Hecho: si la previsión no llega, el puerto recibe un aviso de «sin datos».
- Comprobado: 42 pruebas; un corte simulado de la previsión envía un solo correo.
- Pendiente: el umbral sigue siendo el mismo para todos los puertos.
- Seguir por: guardar el umbral de cada puerto en `faro/avisos.py`
- Rama y commit: `umbrales`

## {{hace:6}} · Avisos por correo

- Hecho: el aviso sale por correo con la hora y el motivo.
- Seguir por: decidir qué pasa cuando falta una lectura
- Rama y commit: `main`
