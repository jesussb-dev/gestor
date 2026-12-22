import { readFileSync } from 'node:fs';
import { conectar, escucharFlujo } from './cdp.mjs';

// «En vivo» y la órbita, con el `claude` de mentira: «v» hace que trabaje (lee, usa skills, edita
// y se queda escribiendo un fichero) y «w» acaba el turno.
const P = process.argv[2]; // carpeta de trabajo: registros de ManAgents y capturas
if (!P) throw new Error('Falta la carpeta de trabajo (ver LEEME.md)');
const PUERTO = 8791;
const token = readFileSync(`${P}/managents-falso.log`, 'utf8').match(/#t=([\w-]+)/)[1];
const paso = (texto) => console.log(`· ${texto}`);
const TEXTO = (selector) => `(document.querySelector(${JSON.stringify(selector)})?.innerText || '').replace(/\\s*\\n\\s*/g, ' | ')`;
const VIVO = '[aria-label="En vivo"]';

const flujo = escucharFlujo(PUERTO, token);
const ultimoVivo = () => flujo.sucesos.filter((s) => s.t === 'vivo').pop()?.vivo;
const c = await conectar(9333);
await c.tamano(1500, 950);
await c.ir(`http://127.0.0.1:${PUERTO}/#t=${token}`);
await c.hasta(`document.querySelector('h1')?.textContent === 'ManAgents'`, 20000, 'cabina pintada');
await c.dormir(1200);

// 1. Sesión nueva: la columna está, vacía
await c.clic('Nueva sesión');
await c.hasta(`!document.getElementById('sesiones-abiertas').hidden && [...document.querySelectorAll('.xterm')].some(x => x.offsetParent)`, 10000, 'modo sesión');
await flujo.hasta(() => flujo.texto().includes('falso-claude listo'), 10000, 'bienvenida');
await flujo.hasta(() => ultimoVivo(), 5000, 'primera foto de «En vivo»');
await c.dormir(1500);
await c.captura(`${P}/f3-vacia.png`);
paso(`columna al abrir: ${await c.evaluar(TEXTO(VIVO))}`);
paso(`cabecera de la terminal: ${await c.evaluar(TEXTO('section[aria-label="Sesión"] header'))}`);
paso(`botones de la cabecera: ${await c.evaluar(`[...document.querySelectorAll('section[aria-label="Sesión"] header button')].map(b => b.title).join(' | ')`)}`);

// 2. La sesión trabaja: archivos, skills, contexto y un fichero a medio escribir
await c.teclear('v');
await flujo.hasta(() => ultimoVivo()?.archivos.lista.some((a) => a.ruta === 'managents/terminal.py' && a.ahora), 15000, 'terminal.py escribiéndose');
await c.dormir(2500);
await c.captura(`${P}/f3-trabajando.png`);
paso(`columna trabajando: ${await c.evaluar(TEXTO(VIVO))}`);
paso(`cabecera con modelo y rama: ${await c.evaluar(TEXTO('section[aria-label="Sesión"] header'))}`);
paso(`rótulos de la órbita: ${await c.evaluar(`[...document.querySelectorAll('.orbita-viva .capa > *')].filter(n => !n.hidden).map(n => n.className + '=' + n.textContent.replace(/\\n/g, '/')).join(' | ')`)}`);
paso(`lienzo de la escena: ${await c.evaluar(`(() => { const l = document.getElementById('cielo').getBoundingClientRect(); const a = document.querySelector('.orbita-viva').getBoundingClientRect(); return JSON.stringify({ lienzo: [l.x, l.y, l.width, l.height].map(Math.round), hueco: [a.x, a.y, a.width, a.height].map(Math.round) }); })()`)}`);
const v = ultimoVivo();
paso(`resumen: contexto ${v.contexto}, aumento ${v.aumento}, modelo ${v.modelo}, rama ${v.rama}, trabajando ${v.trabajando}, skills ${v.skills.usadas.map((s) => s.nombre + (s.ahora ? '*' : ''))} de ${v.skills.cargadas}, archivos ${v.archivos.editados}+${v.archivos.leidos}`);

// 3. Acaba el turno
await c.teclear('w');
await flujo.hasta(() => ultimoVivo() && !ultimoVivo().trabajando && ultimoVivo().archivos.lista.every((a) => !a.ahora), 15000, 'turno acabado');
await c.dormir(1200);
await c.captura(`${P}/f3-acabado.png`);
paso(`columna al acabar: ${await c.evaluar(TEXTO(VIVO))}`);

// 4. Terminal a todo lo ancho y vuelta
await c.clic('button[title="Terminal a todo lo ancho"]');
await c.dormir(1000);
await c.captura(`${P}/f3-ancha.png`);
paso(`ancha: columna oculta ${await c.evaluar(`document.querySelector(${JSON.stringify(VIVO)}).offsetParent === null`)}, lienzo ${await c.evaluar(`getComputedStyle(document.getElementById('cielo')).visibility`)}`);
await c.clic('button[title="Mostrar la columna"]');
await c.dormir(1000);

// 5. Recargar: «En vivo» vuelve con la foto
await c.enviar('Page.reload');
await c.hasta(`!document.getElementById('sesiones-abiertas')?.hidden && document.querySelector(${JSON.stringify(VIVO)})?.innerText.includes('managents/servidor.py')`, 20000, '«En vivo» tras recargar');
await c.dormir(2000);
await c.captura(`${P}/f3-recargada.png`);
paso(`tras recargar: ${await c.evaluar(TEXTO(VIVO))}`);

// 6. En la cabina: la sesión abierta se distingue
await c.clic('Cabina');
await c.hasta(`document.querySelector('h1')?.offsetParent !== null`, 10000, 'cabina a la vista');
await c.dormir(2500);
await c.captura(`${P}/f3-cabina.png`);
paso(`cabina: lienzo ${await c.evaluar(`(() => { const l = document.getElementById('cielo').getBoundingClientRect(); return [l.x, l.y, l.width, l.height].map(Math.round).join(','); })()`)}; botones de las filas: ${await c.evaluar(`[...document.querySelectorAll('section[aria-label="Sesiones"] li[data-id] button:not(.fila)')].map(b => b.textContent.trim() || b.title).join(' | ')`)}`);
paso(`rótulos del visor: ${await c.evaluar(`[...document.querySelectorAll('.visor .capa .cifra-cuerpo')].filter(n => !n.hidden).map(n => n.textContent).join(' | ')`)}`);

// 7. Pantalla estrecha: la columna va debajo
await c.clic('#ir-a-sesiones');
await c.dormir(800);
await c.tamano(1000, 800);
await c.dormir(1500);
await c.captura(`${P}/f3-estrecha.png`);
paso(`estrecha: ${await c.evaluar(`(() => { const t = document.querySelector('section[aria-label="Sesión"]').getBoundingClientRect(); const v = document.querySelector(${JSON.stringify(VIVO)}).getBoundingClientRect(); return JSON.stringify({ terminal: [t.x, t.y, t.width, t.height].map(Math.round), vivo: [v.x, v.y, v.width, v.height].map(Math.round) }); })()`)}`);
await c.tamano(1500, 950);
await c.dormir(800);

paso(`consola del navegador: ${c.consola.length ? c.consola.join(' ¦ ') : 'sin mensajes'}`);
flujo.cerrar();
c.cerrar();
process.exit(0);
