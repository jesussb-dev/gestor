import { readFileSync } from 'node:fs';
import { conectar, escucharFlujo, fotoDeTerminales } from './cdp.mjs';

const P = process.argv[2]; // carpeta de trabajo: registros de ManAgents y capturas
if (!P) throw new Error('Falta la carpeta de trabajo (ver LEEME.md)');
const PUERTO = 8790;
const token = readFileSync(`${P}/managents-real.log`, 'utf8').match(/#t=([\w-]+)/)[1];
const paso = (texto) => console.log(`· ${texto}`);
const pestanas = `[...document.querySelectorAll('#sesiones-abiertas > div')].map((d) => d.innerText.trim() + (d.dataset.activa === 'true' ? ' [activa]' : '') + (d.dataset.viva === 'false' ? ' [terminada]' : '')).join(' | ')`;
const enSesion = `!document.getElementById('sesiones-abiertas').hidden && [...document.querySelectorAll('.xterm')].some(x => x.offsetParent)`;
const limpio = (texto) => texto.replace(/\x1b\[[0-9;?]*[ -\/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)/g, '');

const flujo = escucharFlujo(PUERTO, token);
const c = await conectar(9333);
await c.tamano(1500, 950);
await c.enviar('Page.navigate', { url: 'about:blank' });
await c.dormir(300);
c.consola.length = 0;
await c.enviar('Page.navigate', { url: `http://127.0.0.1:${PUERTO}/#t=${token}` });
await c.hasta(`document.querySelector('h1')?.textContent === 'ManAgents'`, 20000, 'cabina pintada');
await c.dormir(1000);

// 1. Nueva sesión: la bienvenida de Claude Code, con colores
await c.clic('Nueva sesión');
await c.hasta(enSesion, 10000, 'modo sesión');
const [t1] = await flujo.hasta(() => (flujo.terminales.size ? [...flujo.terminales.values()] : null), 5000, 'alta');
await flujo.hasta(() => /Claude Code/.test(limpio(flujo.texto(t1.id))), 30000, 'bienvenida de Claude Code');
await c.dormir(2500);
await c.captura(`${P}/r1-bienvenida.png`);
paso(`sesión abierta: ${t1.titulo} · ${t1.sesion} · ${(await fotoDeTerminales(PUERTO, token)).map((t) => `${t.filas}×${t.columnas}`)}`);
paso(`bienvenida (texto): ${limpio(flujo.texto(t1.id)).replace(/\s+/g, ' ').slice(0, 260)}`);

// 2. /help y Escape
await c.teclear('/help');
await c.dormir(600);
await c.tecla('Enter', 'Enter', 13, { text: '\r' });
await c.dormir(2500);
await c.captura(`${P}/r1-ayuda.png`);
await c.tecla('Escape', 'Escape', 27);
await c.dormir(1500);
await c.captura(`${P}/r1-tras-escape.png`);

// 3. Cambiar el tamaño de la ventana
await c.tamano(1150, 720);
await c.dormir(2500);
await c.captura(`${P}/r1-pequena.png`);
paso(`tamaño con 1150×720: ${(await fotoDeTerminales(PUERTO, token)).map((t) => `${t.filas}×${t.columnas}`)}`);
await c.tamano(1500, 950);
await c.dormir(2500);

// 4. Recargar
await c.enviar('Page.reload');
await c.hasta(enSesion, 20000, 'modo sesión tras recargar');
await c.dormir(3000);
await c.captura(`${P}/r1-recargada.png`);
paso(`tras recargar: ${await c.evaluar(pestanas)}`);

// 6. Otra sesión con «+» y cambio de pestaña
await c.clic('[data-foco="otra"]');
await c.hasta(`document.querySelectorAll('#sesiones-abiertas > div').length === 2`, 10000, 'dos pestañas');
const t2 = await flujo.hasta(() => [...flujo.terminales.values()].find((t) => t.id !== t1.id), 5000, 'segunda alta');
await flujo.hasta(() => /Claude Code/.test(limpio(flujo.texto(t2.id))), 30000, 'bienvenida de la segunda');
await c.dormir(2500);
await c.teclear('segunda');
await c.dormir(800);
await c.captura(`${P}/r1-segunda.png`);
paso(`dos sesiones: ${await c.evaluar(pestanas)}`);
await c.evaluar(`document.querySelector('#sesiones-abiertas > div button').click()`);
await c.dormir(1500);
await c.teclear('primera');
await c.dormir(800);
await c.captura(`${P}/r1-primera.png`);
await c.evaluar(`document.querySelectorAll('#sesiones-abiertas > div')[1].querySelector('button').click()`);
await c.dormir(1500);
await c.captura(`${P}/r1-segunda-otra-vez.png`);

// 7. /exit en la segunda: pestaña terminada con su aviso
for (let i = 0; i < 7; i += 1) await c.tecla('Backspace', 'Backspace', 8);
await c.teclear('/exit');
await c.dormir(600);
await c.tecla('Enter', 'Enter', 13, { text: '\r' });
await flujo.hasta(() => flujo.sucesos.some((s) => s.t === 'fin' && s.id === t2.id), 20000, 'fin de la segunda');
await c.dormir(800);
await c.captura(`${P}/r1-terminada.png`);
paso(`tras /exit: ${await c.evaluar(pestanas)} · fin: ${JSON.stringify(flujo.sucesos.find((s) => s.t === 'fin'))}`);

console.log('--- consola del navegador ---');
console.log(c.consola.join('\n') || '(vacía)');
flujo.cerrar();
c.cerrar();
