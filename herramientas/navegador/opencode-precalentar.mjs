// Precalentar OpenCode: con ManAgents recién arrancado sobre un HOME nuevo (ver LEEME.md), «Nueva sesión»
// con OpenCode enseña la barra de carga mientras se instala lo que pide el plugin de «En vivo»; «Cancelar»
// la quita; al volver a pedirla sigue donde iba, y al acabar la sesión se abre sola. No envía nada al modelo.
import { readFileSync } from 'node:fs';
import { conectar, escucharFlujo } from './cdp.mjs';

const P = process.argv[2]; // carpeta de trabajo: registros de ManAgents y capturas
if (!P) throw new Error('Falta la carpeta de trabajo (ver LEEME.md)');
const PUERTO = 8791;
const token = readFileSync(`${P}/managents-falso.log`, 'utf8').match(/#t=([\w-]+)/)[1];
const paso = (texto) => console.log(`· ${texto}`);
const barra = `[...document.querySelectorAll('[role=status]')].find((n) => n.innerText.includes('Cargando los plugins'))`;
const textoDeBarra = `(${barra})?.innerText.replace(/\\s+/g, ' ')`;
const barraVisible = `!!(${barra}) && !(${barra}).hidden`;
const enSesion = `document.getElementById('sesiones-abiertas')?.hidden === false`;
const sinEscapes = (texto) => texto.replace(/\x1b\[[0-9;?]*[ -/]*[@-~]/g, '').replace(/\x1b\][^\x07]*\x07/g, '');

const flujo = escucharFlujo(PUERTO, token);
const c = await conectar(9333);
await c.tamano(1500, 950);
await c.ir(`http://127.0.0.1:${PUERTO}/#t=${token}`);
await c.hasta(`document.querySelector('[aria-label="Herramienta de la sesión nueva"]')`, 20000, 'selector de herramienta');
await c.dormir(1000);
await c.clic('OpenCode');
await c.dormir(300);
await c.clic('Nueva sesión');
await c.hasta(barraVisible, 10000, 'barra de carga');
await c.dormir(4000);
paso(`barra: ${await c.evaluar(textoDeBarra)}`);
await c.captura(`${P}/p-barra.png`);

await c.clic('Cancelar');
await c.dormir(2500);
paso(`tras «Cancelar»: barra visible ${await c.evaluar(barraVisible)}, en sesión ${await c.evaluar(enSesion)}`);
await c.clic('Nueva sesión');
await c.hasta(barraVisible, 10000, 'barra de carga otra vez');
await c.dormir(1600);
paso(`otra vez: ${await c.evaluar(textoDeBarra)}`);

const desde = Date.now();
for (let vuelta = 1; !(await c.evaluar(enSesion)); vuelta += 1) {
  if (Date.now() - desde > 600000) throw new Error('La sesión no se abrió en 10 minutos');
  await c.dormir(1000);
  if (vuelta % 30 === 0) paso(`esperando: ${await c.evaluar(textoDeBarra)}`);
}
paso(`sesión abierta tras ${Math.round((Date.now() - desde) / 1000)} s más; barra visible ${await c.evaluar(barraVisible)}`);
const [terminal] = [...flujo.terminales.values()];
const pintada = Date.now();
await flujo.hasta(() => sinEscapes(flujo.texto(terminal.id)).length > 1500, 60000, 'interfaz de OpenCode');
paso(`interfaz de OpenCode pintada en ${Math.round((Date.now() - pintada) / 1000)} s`);
await c.dormir(8000); // la interfaz tarda unos segundos en verse con WebGL por software
await c.captura(`${P}/p-abierta.png`);
process.exit(0);
