// Fase 3 de OpenCode con el `opencode` de verdad: la lista mezclada, la etiqueta, el buscador,
// «Reanudar» una sesión de OpenCode (que la recuerde), «Volver» y una sesión nueva que pasa a ser la suya.
//
// ManAgents, con `lanzar.py falso` y OPENCODE, OPENCODE_MODELO, OPENCODE_DATOS y RUTA_DEL_PROYECTO
// sobre una carpeta con sesiones de OpenCode; HOME y XDG_* de una instalación desechable (ver LEEME.md).
// Envía dos mensajes al modelo de OPENCODE_MODELO.
import { readFileSync } from 'node:fs';
import { conectar, escucharFlujo, fotoDeTerminales } from './cdp.mjs';

const P = process.argv[2]; // carpeta de trabajo: registros de ManAgents y capturas
const TITULO = process.argv[3] || 'prueba uno'; // la sesión de OpenCode que se reanuda
const PALABRA = process.argv[4] || 'vale'; // lo que respondió en ella
if (!P) throw new Error('Falta la carpeta de trabajo (ver LEEME.md)');
const PUERTO = 8791;
const token = readFileSync(`${P}/managents-falso.log`, 'utf8').match(/#t=([\w-]+)/)[1];
const paso = (texto) => console.log(`· ${texto}`);
const filas = `[...document.querySelectorAll('section[aria-label="Sesiones"] li[data-id]')]`;
const resumenDeFilas = `${filas}.map((li) => li.innerText.replace(/\\s+/g, ' ').trim()).join(' ‖ ')`;
const enSesion = `document.getElementById('sesiones-abiertas')?.hidden === false`;
const enCabina = `document.getElementById('sesiones-abiertas').hidden`;
const botonDeFila = (titulo, texto) => `(() => {
  const li = ${filas}.find((l) => l.innerText.includes(${JSON.stringify(titulo)}));
  return li && [...li.querySelectorAll('button')].find((b) => b.textContent.trim() === ${JSON.stringify(texto)});
})()`;
// La interfaz de OpenCode tarda en pintarse: se espera a que haya pintado bastante y un poco más.
const pintada = async (id, que) => {
  await flujo.hasta(() => sinEscapes(flujo.texto(id)).length > 1500, 40000, que);
  await c.dormir(6000);
};
const sinEscapes = (texto) => texto.replace(/\x1b\[[0-9;?]*[ -/]*[@-~]/g, '').replace(/\x1b\][^\x07]*\x07/g, '');

const flujo = escucharFlujo(PUERTO, token);
const c = await conectar(9333);
await c.tamano(1500, 950);
await c.ir(`http://127.0.0.1:${PUERTO}/#t=${token}`);
await c.hasta(`${filas}.length > 1`, 20000, 'lista de sesiones');
await c.dormir(1500);
paso(`lista: ${await c.evaluar(resumenDeFilas)}`);
paso(`etiquetas: ${await c.evaluar(`[...document.querySelectorAll('section[aria-label="Sesiones"] span[title^="Sesión de"]')].length`)}`);
await c.captura(`${P}/o3-lista.png`);

// El buscador también encuentra por la herramienta.
await c.evaluar(`(() => { const b = document.getElementById('buscar'); b.value = 'opencode'; b.dispatchEvent(new Event('input', { bubbles: true })); })()`);
await c.dormir(800);
paso(`buscando «opencode»: ${await c.evaluar(`${filas}.length`)} filas; cabecera ${await c.evaluar(`document.querySelector('section[aria-label="Sesiones"] header').innerText.replace(/\\s+/g, ' ')`)}`);
await c.captura(`${P}/o3-buscar.png`);
await c.evaluar(`(() => { const b = document.getElementById('buscar'); b.value = ''; b.dispatchEvent(new Event('input', { bubbles: true })); })()`);
await c.dormir(500);

// «Reanudar» una sesión de OpenCode: su interfaz en la terminal del panel, con esa conversación.
await c.evaluar(`${botonDeFila(TITULO, 'Reanudar')}.click()`);
await c.hasta(`${enSesion} && [...document.querySelectorAll('.xterm')].some((x) => x.offsetParent)`, 15000, 'modo sesión');
const [reanudada] = await fotoDeTerminales(PUERTO, token);
paso(`terminal: «${reanudada.titulo}», sesión ${reanudada.sesion}`);
paso(`orden: …${sinEscapes(flujo.texto(reanudada.id)).split('\n')[0].slice(-60).trim()}`);
await pintada(reanudada.id, 'interfaz de OpenCode');
await c.captura(`${P}/o3-reanudada.png`);
await c.teclear('¿Qué palabra respondiste en tu mensaje anterior? Responde solo esa palabra, en mayúsculas.');
await c.dormir(500);
await c.tecla('Enter', 'Enter', 13, { text: '\r' });
await flujo.hasta(() => sinEscapes(flujo.texto(reanudada.id)).includes(PALABRA.toUpperCase()), 90000, `${PALABRA.toUpperCase()} en la respuesta`);
await c.dormir(3000);
paso(`la reanudada recuerda: aparece «${PALABRA.toUpperCase()}»`);
await c.captura(`${P}/o3-recuerda.png`);

// En la cabina, su fila ofrece «Volver», que lleva a la misma terminal.
await c.clic('Cabina');
await c.hasta(enCabina, 5000, 'cabina');
await c.dormir(1800);
paso(`botones de «${TITULO}»: ${await c.evaluar(`(() => { const li = ${filas}.find((l) => l.innerText.includes(${JSON.stringify(TITULO)})); return [...li.querySelectorAll('button')].map((b) => b.textContent.trim() || b.title).join(' | '); })()`)}`);
await c.captura(`${P}/o3-volver.png`);
await c.evaluar(`${botonDeFila(TITULO, 'Volver')}.click()`);
await c.hasta(enSesion, 8000, 'modo sesión');
await c.dormir(1000);
paso(`tras «Volver», terminales: ${(await fotoDeTerminales(PUERTO, token)).length}`);

// Una sesión nueva con OpenCode: tras su primer mensaje, la terminal pasa a ser la suya.
await c.clic('Cabina');
await c.hasta(enCabina, 5000, 'cabina');
await c.dormir(1800);
await c.clic('OpenCode');
await c.dormir(300);
await c.clic('Nueva sesión');
await c.hasta(`document.querySelectorAll('#sesiones-abiertas > div').length === 2`, 15000, 'dos pestañas');
const nueva = (await fotoDeTerminales(PUERTO, token)).find((t) => t.id !== reanudada.id);
await pintada(nueva.id, 'interfaz nueva');
await c.teclear('Responde solo con la palabra hola, en mayúsculas.');
await c.dormir(500);
await c.tecla('Enter', 'Enter', 13, { text: '\r' });
await flujo.hasta(() => sinEscapes(flujo.texto(nueva.id)).includes('HOLA'), 90000, 'respuesta de la nueva');
const deadline = Date.now() + 20000;
let suya = null;
while (Date.now() < deadline && !suya) {
  suya = (await fotoDeTerminales(PUERTO, token)).find((t) => t.id === nueva.id)?.sesion || null;
  if (!suya) await c.dormir(500);
}
paso(`la terminal nueva es la de la sesión: ${suya}`);
await c.dormir(2000);
await c.captura(`${P}/o3-nueva.png`);
await c.clic('Cabina');
await c.hasta(enCabina, 5000, 'cabina');
await c.clic('#actualizar');
await c.dormir(2500);
paso(`lista tras la nueva: ${await c.evaluar(resumenDeFilas)}`);
await c.captura(`${P}/o3-lista-final.png`);
process.exit(0);
