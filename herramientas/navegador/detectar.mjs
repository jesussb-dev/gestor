// «Abrir con» según lo que ManAgents detecta al arrancar: sin OpenCode no sale; con OpenCode sin modelo
// sale atenuado y dice por qué; con modelo se elige y «Nueva sesión» abre el `opencode` de verdad.
//
// Uso: node detectar.mjs <carpeta> sin-opencode|sin-modelo|con-modelo
// ManAgents, con `lanzar.py falso` y, para los dos últimos, el `bin` de una instalación desechable de
// OpenCode en el PATH y HOME y XDG_* a su carpeta (ver LEEME.md). No envía ningún mensaje al modelo.
import { readFileSync } from 'node:fs';
import { conectar, escucharFlujo, fotoDeTerminales } from './cdp.mjs';

const P = process.argv[2]; // carpeta de trabajo: registros de ManAgents y capturas
const CASO = process.argv[3];
if (!P || !['sin-opencode', 'sin-modelo', 'con-modelo'].includes(CASO)) throw new Error('Uso: detectar.mjs <carpeta> sin-opencode|sin-modelo|con-modelo');
const PUERTO = 8791;
const token = readFileSync(`${P}/managents-falso.log`, 'utf8').match(/#t=([\w-]+)/)[1];
const paso = (texto) => console.log(`· ${texto}`);
const fallo = (texto) => { console.log(`✗ ${texto}`); process.exitCode = 1; };
const GRUPO = `document.querySelector('[aria-label="Herramienta de la sesión nueva"]')`;
const opciones = `[...(${GRUPO}?.querySelectorAll('button') || [])].map((b) => ({ texto: b.textContent.trim(), pulsada: b.getAttribute('aria-pressed'), desactivada: b.getAttribute('aria-disabled'), titulo: b.title }))`;
const boton = (texto) => `[...document.querySelectorAll('button')].find((b) => b.textContent.trim() === ${JSON.stringify(texto)})`;
const sinEscapes = (texto) => texto.replace(/\x1b\[[0-9;?]*[ -/]*[@-~]/g, '').replace(/\x1b\][^\x07]*\x07/g, '');

const flujo = escucharFlujo(PUERTO, token);
const c = await conectar(9333);
await c.tamano(1500, 950);
await c.ir(`http://127.0.0.1:${PUERTO}/#t=${token}`);
await c.hasta(`${boton('Nueva sesión')}`, 20000, 'la cabina con «Nueva sesión»');
await c.dormir(1500);
const vistas = await c.evaluar(opciones);
paso(`«Abrir con»: ${vistas.length ? JSON.stringify(vistas) : 'no sale'}`);
await c.captura(`${P}/detectar-${CASO}.png`);

if (CASO === 'sin-opencode') {
  if (vistas.length) fallo('sin OpenCode en el equipo no debería salir «Abrir con»');
} else if (CASO === 'sin-modelo') {
  const opencode = vistas.find((v) => v.texto === 'OpenCode');
  if (!opencode || opencode.desactivada !== 'true') fallo('OpenCode debería salir atenuado');
  if (vistas.find((v) => v.texto === 'Claude Code')?.pulsada !== 'true') fallo('Claude Code debería seguir elegido');
  await c.evaluar(`[...${GRUPO}.querySelectorAll('button')].find((b) => b.textContent.trim() === 'OpenCode').click()`);
  await c.dormir(600);
  const motivo = await c.evaluar(`document.querySelector('section[aria-label="Proyecto"] [role="status"]')?.textContent || ''`);
  paso(`al pulsarlo: «${motivo}»`);
  if (!motivo.includes('Falta el modelo')) fallo('debería decir que falta el modelo');
  paso(`después: ${JSON.stringify(await c.evaluar(opciones))}`);
  await c.captura(`${P}/detectar-sin-modelo-motivo.png`);
} else {
  await c.evaluar(`[...${GRUPO}.querySelectorAll('button')].find((b) => b.textContent.trim() === 'OpenCode').click()`);
  await c.dormir(600);
  const elegidas = await c.evaluar(opciones);
  paso(`elegido: ${JSON.stringify(elegidas)}`);
  if (elegidas.find((v) => v.texto === 'OpenCode')?.pulsada !== 'true') fallo('OpenCode debería quedar elegido');
  await c.captura(`${P}/detectar-con-modelo-elegido.png`);
  await c.evaluar(`${boton('Nueva sesión')}.click()`);
  // La primera vez puede salir la barra de carga del precalentado (unos minutos); luego, la terminal.
  await c.dormir(2000);
  paso(`barra de carga: ${await c.evaluar(`document.body.innerText.includes('Cargando los plugins de')`)}`);
  await c.captura(`${P}/detectar-con-modelo-esperando.png`);
  await c.hasta(`document.getElementById('sesiones-abiertas')?.hidden === false && [...document.querySelectorAll('.xterm')].some((x) => x.offsetParent)`, 300000, 'la terminal de OpenCode');
  const [abierta] = await fotoDeTerminales(PUERTO, token);
  paso(`terminal: «${abierta.titulo}»`);
  await flujo.hasta(() => sinEscapes(flujo.texto(abierta.id)).length > 1500, 60000, 'la interfaz de OpenCode');
  await c.dormir(6000);
  const orden = sinEscapes(flujo.texto(abierta.id)).split('\n')[0];
  paso(`orden: …${orden.slice(-90).trim()}`);
  await c.captura(`${P}/detectar-con-modelo-opencode.png`);
}
await c.cerrar?.();
process.exit();
