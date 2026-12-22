import { readFileSync } from 'node:fs';
import { conectar, escucharFlujo } from './cdp.mjs';

// La otra cara de la columna del modo sesión (las tareas del proyecto) y el buscador, en el
// modo sesión y en la cabina. Con el `claude` de mentira.
const P = process.argv[2]; // carpeta de trabajo: registros de ManAgents y capturas
if (!P) throw new Error('Falta la carpeta de trabajo (ver LEEME.md)');
const PUERTO = 8791;
const token = readFileSync(`${P}/managents-falso.log`, 'utf8').match(/#t=([\w-]+)/)[1];
const paso = (texto) => console.log(`· ${texto}`);
const TEXTO = (selector) => `(document.querySelector(${JSON.stringify(selector)})?.innerText || '').replace(/\\s*\\n\\s*/g, ' | ')`;
const TAREAS = '[aria-label="Tareas del proyecto"]';
const VIVO = '[aria-label="En vivo"]';
const CARAS = `[...document.querySelectorAll('aside [role="tab"]')].map((b) => b.innerText.replace(/\\s+/g, ' ').trim() + (b.getAttribute('aria-selected') === 'true' ? ' [elegida]' : '')).join(' | ')`;
const aLaVista = (selector) => `document.querySelector(${JSON.stringify(selector)})?.offsetParent != null`;
const pestanas = `[...document.querySelectorAll('#sesiones-abiertas > div')].map((d) => d.innerText.trim() + (d.dataset.activa === 'true' ? ' [activa]' : '')).join(' | ')`;
const notaDeTareas = () => readFileSync(`${P}/datos-falso/Boveda/Proyectos/ManAgents/Tareas.md`, 'utf8').split('\n').filter((linea) => linea.startsWith('- [')).join(' ¦ ');
const buscar = async (texto) => {
  await c.evaluar(`(() => { const b = document.getElementById('buscar'); b.focus(); b.select(); })()`);
  if (texto) await c.teclear(texto);
  else await c.tecla('Backspace', 'Backspace', 8);
  await c.dormir(500);
};

const flujo = escucharFlujo(PUERTO, token);
const c = await conectar(9333);
await c.tamano(1500, 950);
await c.ir(`http://127.0.0.1:${PUERTO}/#t=${token}`);
await c.hasta(`document.querySelector('h1')?.textContent === 'ManAgents'`, 20000, 'cabina pintada');
await c.dormir(1500);
if (!(await c.evaluar(aLaVista('.xterm')))) {
  if (await c.evaluar(aLaVista('#ir-a-sesiones'))) await c.clic('#ir-a-sesiones');
  else await c.clic('Nueva sesión');
}
await c.hasta(`document.getElementById('sesiones-abiertas')?.hidden === false && ${aLaVista('.xterm')}`, 10000, 'modo sesión');
await flujo.hasta(() => flujo.texto().includes('falso-claude listo'), 10000, 'bienvenida');
await c.dormir(1500);
c.consola.length = 0;

// 1. Las dos caras de la columna
if (await c.evaluar(aLaVista(TAREAS))) await c.evaluar(`[...document.querySelectorAll('aside [role="tab"]')][0].click()`);
await c.dormir(600);
paso(`caras al entrar: ${await c.evaluar(CARAS)}`);
await c.evaluar(`[...document.querySelectorAll('aside [role="tab"]')][1].click()`);
await c.hasta(`${aLaVista(TAREAS)} && document.querySelector(${JSON.stringify(TAREAS)}).innerText.includes('Una tarea de prueba')`, 8000, 'tareas a la vista');
await c.dormir(1200);
await c.captura(`${P}/f4-tareas.png`);
paso(`caras con «Tareas»: ${await c.evaluar(CARAS)}`);
paso(`tareas: ${await c.evaluar(TEXTO(TAREAS))}`);
paso(`«En vivo» oculto: ${!(await c.evaluar(aLaVista(VIVO)))}; lienzo de la órbita: ${await c.evaluar(`getComputedStyle(document.getElementById('cielo')).visibility`)}`);

// 2. Marcar una tarea desde el modo sesión llega a la bóveda
await c.evaluar(`document.querySelector(${JSON.stringify(`${TAREAS} input.casilla`)}).click()`);
await c.hasta(`[...document.querySelectorAll('aside [role="tab"]')][1].innerText.replace(/\\s+/g, ' ').trim() === 'Tareas 0'`, 8000, 'tarea marcada');
await c.dormir(600);
paso(`marcada: ${await c.evaluar(CARAS)} · en la bóveda: ${notaDeTareas()} · foco: ${await c.evaluar(`document.activeElement?.className`)}`);
paso(`botón de archivar: ${await c.evaluar(`document.querySelector(${JSON.stringify(`${TAREAS} button.archivar`)})?.innerText.trim() || '(no está)'`)}`);
await c.evaluar(`document.querySelector(${JSON.stringify(`${TAREAS} input.casilla`)}).click()`);
await c.hasta(`[...document.querySelectorAll('aside [role="tab"]')][1].innerText.replace(/\\s+/g, ' ').trim() === 'Tareas 1'`, 8000, 'tarea desmarcada');
paso(`desmarcada: ${await c.evaluar(CARAS)} · en la bóveda: ${notaDeTareas()}`);

// 3. El buscador con la columna en «Tareas»
await buscar('prueba');
await c.captura(`${P}/f4-busca-tarea.png`);
paso(`«prueba»: ${await c.evaluar(TEXTO(TAREAS))}`);
await buscar('mentira');
await c.captura(`${P}/f4-busca-sesion.png`);
paso(`«mentira»: ${await c.evaluar(TEXTO(TAREAS))}`);

// 4. Con la columna en «En vivo»: la búsqueda enseña las tareas y Escape lo devuelve todo
await c.evaluar(`[...document.querySelectorAll('aside [role="tab"]')][0].click()`);
await c.dormir(600);
paso(`pulsar «En vivo» quita la búsqueda: «${await c.evaluar(`document.getElementById('buscar').value`)}» · ${await c.evaluar(CARAS)}`);
await buscar('tarea');
paso(`buscando desde «En vivo»: ${await c.evaluar(CARAS)} · tareas a la vista: ${await c.evaluar(aLaVista(TAREAS))}`);
await c.tecla('Escape', 'Escape', 27);
await c.dormir(600);
paso(`tras Escape: ${await c.evaluar(CARAS)} · «En vivo» a la vista: ${await c.evaluar(aLaVista(VIVO))} · foco: ${await c.evaluar(`document.activeElement?.className`)}`);

// 5. Con la terminal a todo lo ancho: la búsqueda trae la columna y se la lleva
await c.clic('button[title="Terminal a todo lo ancho"]');
await c.dormir(800);
const sinColumna = !(await c.evaluar(aLaVista('aside[aria-label="En vivo y tareas del proyecto"]')));
await buscar('tarea');
const conBusqueda = await c.evaluar(aLaVista(TAREAS));
await c.tecla('Escape', 'Escape', 27);
await c.dormir(600);
paso(`a todo lo ancho: sin columna ${sinColumna}; buscando, tareas a la vista ${conBusqueda}; tras Escape, sin columna ${!(await c.evaluar(aLaVista('aside[aria-label="En vivo y tareas del proyecto"]')))}`);
await c.clic('button[title="Mostrar la columna"]');
await c.dormir(800);

// 6. Reanudar una sesión encontrada: se abre en otra pestaña y la búsqueda se quita
await buscar('mentira');
await c.clic('Reanudar');
await c.hasta(`document.querySelectorAll('#sesiones-abiertas > div').length === 2`, 10000, 'dos pestañas');
await c.dormir(1500);
paso(`tras «Reanudar» lo encontrado: ${await c.evaluar(pestanas)} · búsqueda: «${await c.evaluar(`document.getElementById('buscar').value`)}» · ${await c.evaluar(CARAS)}`);
await c.captura(`${P}/f4-reanudada.png`);

// 7. En la cabina: la búsqueda enseña las tareas aunque esté otra pestaña
await c.clic('Cabina');
await c.hasta(`document.getElementById('sesiones-abiertas').hidden && document.querySelector('h1')?.offsetParent !== null`, 8000, 'cabina a la vista');
await c.dormir(1200);
const lateral = 'section[aria-label="Notas del proyecto"]';
const elegida = `[...document.querySelectorAll(${JSON.stringify(`${lateral} [role="tab"]`)})].find((b) => b.getAttribute('aria-selected') === 'true')?.innerText.replace(/\\s+/g, ' ').trim()`;
await c.evaluar(`[...document.querySelectorAll(${JSON.stringify(`${lateral} [role="tab"]`)})].find((b) => b.innerText.includes('Bitácora')).click()`);
await c.dormir(500);
const antes = await c.evaluar(elegida);
await buscar('prueba');
await c.captura(`${P}/f4-cabina-busca.png`);
paso(`cabina: pestaña ${antes}; buscando «prueba»: ${await c.evaluar(elegida)} · ${await c.evaluar(TEXTO(`${lateral} [role="tabpanel"]`))} · sesiones: ${await c.evaluar(TEXTO('section[aria-label="Sesiones"] header'))}`);
await c.tecla('Escape', 'Escape', 27);
await c.dormir(500);
paso(`cabina tras Escape: pestaña ${await c.evaluar(elegida)}`);

paso(`consola del navegador: ${c.consola.length ? c.consola.join(' ¦ ') : 'sin mensajes'}`);
flujo.cerrar();
c.cerrar();
process.exit(0);
