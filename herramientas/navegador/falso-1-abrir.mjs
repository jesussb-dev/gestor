import { readFileSync } from 'node:fs';
import { conectar, escucharFlujo, fotoDeTerminales } from './cdp.mjs';

const P = process.argv[2]; // carpeta de trabajo: registros del gestor y capturas
if (!P) throw new Error('Falta la carpeta de trabajo (ver LEEME.md)');
const PUERTO = 8791;
const token = readFileSync(`${P}/gestor-falso.log`, 'utf8').match(/#t=([\w-]+)/)[1];
const paso = (texto) => console.log(`· ${texto}`);

const flujo = escucharFlujo(PUERTO, token);
const c = await conectar(9333);
await c.tamano(1500, 950);
await c.enviar('Page.navigate', { url: `http://127.0.0.1:${PUERTO}/#t=${token}` });
await c.hasta(`document.querySelector('h1')?.textContent === 'Gestor'`, 20000, 'cabina pintada');
await c.dormir(1500);
await c.captura(`${P}/f1-cabina.png`);
paso(`cabina: botones ${await c.evaluar(`[...document.querySelectorAll('button')].filter(b => b.offsetParent).map(b => b.textContent.trim() || b.title).join(' | ')`)}`);

// 1. Nueva sesión → modo sesión
await c.clic('Nueva sesión');
await c.hasta(`!document.getElementById('sesiones-abiertas').hidden && [...document.querySelectorAll('.xterm')].some(x => x.offsetParent)`, 10000, 'modo sesión con terminal');
await flujo.hasta(() => flujo.texto().includes('falso-claude listo'), 10000, 'bienvenida');
await c.dormir(800);
await c.captura(`${P}/f1-sesion.png`);
const [t1] = [...flujo.terminales.values()];
paso(`terminal abierta: ${JSON.stringify(t1)}`);
paso(`orden recibida: ${flujo.texto(t1.id).split('\n')[0].slice(0, 230)}`);
paso(`pestañas: ${await c.evaluar(`document.getElementById('sesiones-abiertas').innerText.replace(/\\n/g, ' | ')`)}`);
paso(`foco en la terminal: ${await c.evaluar(`document.activeElement?.className`)}`);

// 2. Teclas
await c.teclear('xxxxx');
await c.tecla('Enter', 'Enter', 13, { text: '\r' });
await flujo.hasta(() => flujo.texto(t1.id).includes('total=5\r\n'), 5000, 'total=5');
paso('teclas: llegan (total=5)');

// 3. Pegado largo: 200 000 caracteres de una vez
await c.teclear('x'.repeat(200000));
await c.tecla('Enter', 'Enter', 13, { text: '\r' });
await flujo.hasta(() => flujo.texto(t1.id).includes('total=200000\r\n'), 30000, 'total=200000');
paso('pegado largo: llega entero (total=200000)');

// 4. Tamaño: la sesión tiene el del hueco, y cambia con la ventana
const antes = (await fotoDeTerminales(PUERTO, token))[0];
paso(`tamaño con 1500×950: ${antes.filas}×${antes.columnas}`);
await c.tamano(1100, 700);
await c.dormir(1500);
const despues = (await fotoDeTerminales(PUERTO, token))[0];
paso(`tamaño con 1100×700: ${despues.filas}×${despues.columnas}`);
await c.captura(`${P}/f1-pequena.png`);
await c.tamano(1500, 950);
await c.dormir(1200);
paso(`tamaño de vuelta a 1500×950: ${JSON.stringify((await fotoDeTerminales(PUERTO, token)).map((t) => [t.filas, t.columnas]))}`);

// 5. Recargar: vuelve al modo sesión con lo mismo
await c.enviar('Page.reload');
await c.hasta(`!document.getElementById('sesiones-abiertas')?.hidden && [...document.querySelectorAll('.xterm')].some(x => x.offsetParent)`, 20000, 'modo sesión tras recargar');
await c.dormir(1500);
await c.captura(`${P}/f1-recargada.png`);
paso(`tras recargar: pestañas ${await c.evaluar(`document.getElementById('sesiones-abiertas').innerText.replace(/\\n/g, ' | ')`)}; cabina oculta: ${await c.evaluar(`document.querySelector('h1') === null || document.querySelector('h1').offsetParent === null`)}`);
await c.teclear('xx');
await c.tecla('Enter', 'Enter', 13, { text: '\r' });
await flujo.hasta(() => flujo.texto(t1.id).includes('total=2\r\n'), 5000, 'total=2 tras recargar');
paso('tras recargar: las teclas siguen llegando (total=2)');

console.log('--- consola del navegador ---');
console.log(c.consola.join('\n') || '(vacía)');
flujo.cerrar();
c.cerrar();
