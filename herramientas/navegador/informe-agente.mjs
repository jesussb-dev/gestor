import { readFileSync } from 'node:fs';
import { conectar } from './cdp.mjs';

// El agente autónomo de verdad y su informe: lanza desde el panel las tareas `#auto` que haya,
// espera a que acaben, abre el informe de cada una (en el bloque «Agentes» y en la tarea «por
// revisar») y pulsa «Adjuntar». Gasta tokens: un agente por tarea, con el modelo que salga marcado.
// Uso: node informe-agente.mjs <carpeta> [puerto] [minutos de espera], con ManAgents lanzado así:
//   RUTA_DEL_PROYECTO=<repo de juguete> SESIONES_REALES=1 MODELO_AGENTE=sonnet APUNTAR_TERMINAL=1 \
//   python3 lanzar.py real 8790 <carpeta>/datos > <carpeta>/managents.log
const P = process.argv[2];
if (!P) throw new Error('Falta la carpeta de trabajo');
const PUERTO = Number(process.argv[3] || 8790);
const ESPERA = Number(process.argv[4] || 15) * 60_000;
const SALIDA = process.env.CAPTURAS || P;
const token = readFileSync(`${P}/managents.log`, 'utf8').match(/#t=([\w-]+)/)[1];
const paso = (texto) => console.log(`· ${new Date().toLocaleTimeString()} ${texto}`);
const AGENTES = '[aria-label="Agentes"]';
const textoDe = (selector) => `(document.querySelector(${JSON.stringify(selector)})?.innerText || '').replace(/\\s*\\n\\s*/g, ' | ')`;

const c = await conectar(9333);
await c.tamano(1500, 950);
await c.ir(`http://127.0.0.1:${PUERTO}/?escena=no#t=${token}`);
await c.hasta(`document.querySelector('h1')?.textContent === 'ManAgents'`, 20000, 'cabina pintada');
await c.dormir(1500);

// 1. Lanzar cada tarea #auto con el modelo que sale marcado
// Cada tarea sale dos veces (en la cabina y en la columna del modo sesión): una vez cada una.
const lineas = await c.evaluar(`[...new Set([...document.querySelectorAll('[data-foco^="agente-"]')].map((b) => b.dataset.foco))]`);
paso(`tareas para el agente: ${lineas.join(', ')}`);
for (const foco of lineas) {
  await c.clic(`[data-foco="${foco}"]`);
  await c.hasta(`document.querySelector('[aria-label="Modelo del agente"] [data-defecto="true"]')`, 5000, 'elegir modelo');
  await c.dormir(800);
  await c.captura(`${SALIDA}/ia-1-modelo.png`);
  await c.clic('[aria-label="Modelo del agente"] [data-defecto="true"]');
  await c.hasta(`${textoDe(AGENTES)}.includes('Trabajando')`, 40000, 'agente trabajando');
  paso(`lanzado: ${await c.evaluar(textoDe(AGENTES))}`);
  await c.dormir(2000);
}
await c.captura(`${SALIDA}/ia-2-trabajando.png`);

// 2. Mientras trabaja, su informe se calcula al vuelo y no se guarda
await c.clic('[data-foco^="informe-"]');
await c.hasta(`document.querySelector('dialog[open]')?.innerText.includes('Lo que mide ManAgents')`, 15000, 'informe al vuelo');
paso(`informe al vuelo: ${await c.evaluar(`document.querySelector('dialog[open] p').innerText`)}`);
await c.dormir(1500);
await c.captura(`${SALIDA}/ia-3-al-vuelo.png`);
await c.evaluar(`document.querySelector('dialog[open]').close()`);

// 3. Esperar a que acaben todos
const fin = Date.now() + ESPERA;
while (await c.evaluar(`${textoDe(AGENTES)}.includes('Trabajando')`)) {
  if (Date.now() > fin) throw new Error('Los agentes no acabaron a tiempo');
  await c.dormir(5000);
}
await c.dormir(4000);
paso(`acabados: ${await c.evaluar(textoDe(AGENTES))}`);
await c.captura(`${SALIDA}/ia-4-acabados.png`);

// 4. El informe guardado de cada agente
const informes = await c.evaluar(`[...new Set([...document.querySelectorAll('[data-foco^="informe-"]')].map((b) => b.dataset.foco))]`);
for (const [n, foco] of informes.entries()) {
  await c.clic(`[data-foco="${foco}"]`);
  await c.hasta(`document.querySelector('dialog[open]')?.innerText.includes('Guardado en')`, 15000, 'informe guardado');
  await c.dormir(1500);
  paso(`informe ${foco}:\n${await c.evaluar(`document.querySelector('dialog[open]').innerText`)}`);
  await c.captura(`${SALIDA}/ia-5-informe-${n + 1}.png`);
  await c.evaluar(`(() => { const d = document.querySelector('dialog[open] [tabindex]:not([hidden])'); d.scrollTop = d.scrollHeight; })()`);
  await c.dormir(1500);
  await c.captura(`${SALIDA}/ia-5-informe-${n + 1}-final.png`);
  await c.evaluar(`document.querySelector('dialog[open]').close()`);
  await c.dormir(800);
}

// 5. Las tareas «por revisar» abren su informe
const verInforme = await c.evaluar(`[...document.querySelectorAll('button')].filter((b) => b.textContent.trim() === 'Ver el informe').length`);
paso(`tareas con «Ver el informe»: ${verInforme}`);
if (verInforme) {
  await c.clic('Ver el informe');
  await c.hasta(`document.querySelector('dialog[open]')?.innerText.includes('Lo que mide ManAgents')`, 15000, 'informe de la tarea');
  await c.dormir(1500);
  await c.captura(`${SALIDA}/ia-6-desde-la-tarea.png`);
  paso(`desde la tarea: ${await c.evaluar(`document.querySelector('dialog[open] p').innerText`)}`);
  await c.evaluar(`document.querySelector('dialog[open]').close()`);
}

// 6. «Adjuntar» abre `claude attach <id>` (con APUNTAR_TERMINAL, se apunta en fuera.log)
await c.clic('[data-foco^="adjuntar-"]');
await c.dormir(2500);
paso(`fuera.log: ${(() => { try { return readFileSync(`${P}/datos/fuera.log`, 'utf8').trim(); } catch { return '(vacío)'; } })()}`);
paso(`consola: ${c.consola.filter((l) => !l.includes('[verbose')).join(' ¦ ') || '(nada)'}`);
c.cerrar();
