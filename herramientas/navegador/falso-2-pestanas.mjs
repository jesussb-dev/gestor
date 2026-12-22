import { readFileSync, existsSync } from 'node:fs';
import { conectar, escucharFlujo, fotoDeTerminales } from './cdp.mjs';

const P = process.argv[2]; // carpeta de trabajo: registros de ManAgents y capturas
if (!P) throw new Error('Falta la carpeta de trabajo (ver LEEME.md)');
const PUERTO = 8791;
const token = readFileSync(`${P}/managents-falso.log`, 'utf8').match(/#t=([\w-]+)/)[1];
const paso = (texto) => console.log(`· ${texto}`);
const pestanas = `[...document.querySelectorAll('#sesiones-abiertas > div')].map((d) => d.innerText.trim() + (d.dataset.activa === 'true' ? ' [activa]' : '') + (d.dataset.viva === 'false' ? ' [terminada]' : '')).join(' | ')`;
// Con `?.`: justo después de recargar, la página aún no tiene nada.
const enSesion = `document.getElementById('sesiones-abiertas')?.hidden === false`;
const pie = `(() => { const p = document.querySelector('section[aria-label="Sesión"] p[role="status"]'); return p && !p.hidden ? p.textContent : ''; })()`;

const flujo = escucharFlujo(PUERTO, token);
const c = await conectar(9333);
await c.tamano(1500, 950);
await c.enviar('Page.reload');
await c.hasta(`${enSesion} && [...document.querySelectorAll('.xterm')].some(x => x.offsetParent)`, 20000, 'modo sesión tras recargar');
await c.dormir(1200);
await c.captura(`${P}/f2-borde.png`);

// 5. Cabina ↔ «N abiertas»
await c.clic('Cabina');
await c.hasta(`document.getElementById('sesiones-abiertas').hidden && document.querySelector('h1')?.offsetParent !== null`, 8000, 'cabina a la vista');
await c.dormir(600);
paso(`en la cabina: acceso «${await c.evaluar(`(() => { const b = document.getElementById('ir-a-sesiones'); return b.hidden ? '(oculto)' : b.innerText.trim(); })()`)}»; barra de proyectos a la vista: ${await c.evaluar(`!document.getElementById('proyectos').hidden`)}`);
await c.captura(`${P}/f2-cabina-con-acceso.png`);
await c.clic('#ir-a-sesiones');
await c.hasta(enSesion, 5000, 'vuelta al modo sesión');
paso(`vuelta al modo sesión: ${await c.evaluar(pestanas)}; acceso oculto: ${await c.evaluar(`document.getElementById('ir-a-sesiones').hidden`)}`);

// Reanudar una sesión y volver a ella desde la cabina: una sola terminal. Una vez abierta en el
// panel, su fila ya no ofrece «Reanudar», sino «Volver».
await c.clic('Cabina');
await c.hasta(`document.getElementById('sesiones-abiertas').hidden`, 5000, 'cabina');
await c.dormir(500);
await c.clic('Reanudar');
await c.hasta(`${enSesion} && document.querySelectorAll('#sesiones-abiertas > div').length === 2`, 8000, 'dos pestañas');
await c.dormir(800);
paso(`tras «Reanudar»: ${await c.evaluar(pestanas)}`);
await c.clic('Cabina');
await c.hasta(`document.getElementById('sesiones-abiertas').hidden`, 5000, 'cabina');
await c.dormir(1700); // el botón queda desactivado 1,5 s tras pulsarlo
paso(`botones de la sesión abierta en la cabina: ${await c.evaluar(`[...new Set([...document.querySelectorAll('button')].filter((b) => b.offsetParent && /^(Volver|Reanudar)$/.test(b.textContent.trim())).map((b) => b.textContent.trim()))].join(' | ')`)}`);
await c.clic('Volver');
await c.hasta(enSesion, 8000, 'modo sesión');
await c.dormir(800);
paso(`tras «Volver»: ${await c.evaluar(pestanas)}`);
const abiertas = await fotoDeTerminales(PUERTO, token);
paso(`terminales en el servidor: ${abiertas.map((t) => `${t.titulo} (${t.sesion.slice(0, 8)})`).join(', ')}`);
const reanudada = abiertas.find((t) => t.titulo === 'Sesión de mentira');
paso(`orden de la reanudada: …${flujo.texto(reanudada.id).split('\n')[0].slice(-60).trim()}`);
await c.captura(`${P}/f2-dos-pestanas.png`);

// 6. Cambiar de pestaña conserva cada pantalla
await c.teclear('xxx');
await c.tecla('Enter', 'Enter', 13, { text: '\r' });
await flujo.hasta(() => flujo.texto(reanudada.id).includes('total=3\r\n'), 5000, 'total=3 en la reanudada');
await c.evaluar(`document.querySelector('#sesiones-abiertas > div button').click()`);
await c.dormir(900);
paso(`primera pestaña elegida: ${await c.evaluar(pestanas)}`);
await c.captura(`${P}/f2-primera.png`);
await c.evaluar(`document.querySelectorAll('#sesiones-abiertas > div')[1].querySelector('button').click()`);
await c.dormir(900);
await c.captura(`${P}/f2-segunda.png`);

// 7. La sesión acaba sola: pestaña terminada con su aviso
await c.teclear('q');
await flujo.hasta(() => flujo.sucesos.some((s) => s.t === 'fin' && s.id === reanudada.id), 5000, 'fin de la reanudada');
await c.dormir(600);
paso(`tras salir la sesión: ${await c.evaluar(pestanas)} · pie: «${await c.evaluar(pie)}»`);
await c.captura(`${P}/f2-terminada.png`);
await c.teclear('xx'); // teclas a una terminada: no se envían
await c.dormir(400);

// Cerrar una viva pide dos pulsaciones
const cierres = `[...document.querySelectorAll('#sesiones-abiertas > div')].map((d) => d.lastElementChild)`;
await c.evaluar(`${cierres}[0].click()`);
await c.dormir(300);
paso(`primera pulsación del aspa en la viva: ${await c.evaluar(pestanas)}`);
await c.captura(`${P}/f2-confirmar.png`);
await c.evaluar(`${cierres}[0].click()`);
await c.hasta(`document.querySelectorAll('#sesiones-abiertas > div').length === 1`, 5000, 'una pestaña menos');
paso(`segunda pulsación: ${await c.evaluar(pestanas)}; en el servidor quedan ${(await fotoDeTerminales(PUERTO, token)).length}`);
// La terminada se cierra a la primera; al quedarse vacío se vuelve a la cabina
await c.evaluar(`${cierres}[0].click()`);
await c.hasta(`document.getElementById('sesiones-abiertas').hidden && document.querySelector('h1')?.offsetParent !== null`, 5000, 'vuelta sola a la cabina');
paso(`al cerrar la última: cabina a la vista, acceso ${await c.evaluar(`document.getElementById('ir-a-sesiones').hidden ? 'oculto' : 'visible'`)}, en el servidor quedan ${(await fotoDeTerminales(PUERTO, token)).length}`);

// «Abrir en Konsole» no abre nada dentro: va a la terminal de fuera (aquí, apuntada)
await c.dormir(500);
await c.clic('Abrir en Konsole');
await c.dormir(800);
const fuera = `${P}/datos-falso/fuera.log`;
paso(`«Abrir en Konsole»: ${existsSync(fuera) ? readFileSync(fuera, 'utf8').trim().split('\n').length + ' lanzamiento(s) fuera' : 'NADA'}; aviso: «${await c.evaluar(`document.getElementById('aviso').hidden ? '' : document.getElementById('aviso').textContent`)}»; sigue en la cabina: ${await c.evaluar(`document.getElementById('sesiones-abiertas').hidden`)}`);
await c.clic('[title="Reanudar en Konsole"]');
await c.dormir(800);
paso(`«Reanudar en Konsole»: última orden fuera …${JSON.parse(readFileSync(fuera, 'utf8').trim().split('\n').pop()).orden.slice(-2).join(' ')}`);

console.log('--- consola del navegador ---');
console.log(c.consola.join('\n') || '(vacía)');
flujo.cerrar();
c.cerrar();
