// Graba las animaciones del README sobre la demostración (ver LEEME.md): todo lo que sale es inventado.
//   [IDIOMA=en] node grabar-readme.mjs <carpeta con demo.log> [escena…]   → <escena>.webm en esa carpeta; sin decir cuáles, todas
// `IDIOMA` es el de la demostración que se graba (el de su `LC_ALL`).
import { readFileSync } from 'node:fs';
import { conectar } from './cdp.mjs';

const [P, ...pedidas] = process.argv.slice(2);
const [, direccion] = readFileSync(`${P}/demo.log`, 'utf8').match(/(http:\/\/\S+)/);
const di = (es, en) => (process.env.IDIOMA === 'en' ? en : es);
const c = await conectar(Number(process.env.PUERTO_CHROME || 9333));

// `movimiento`: con la escena 3D animada. Sin él se queda quieta, y el fichero pesa mucho menos.
const parte = async (nombre, pasos, { movimiento = false, ancho = 1280 } = {}) => {
  if (pedidas.length && !pedidas.includes(nombre)) return;
  await c.enviar('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: movimiento ? 'no-preference' : 'reduce' }] });
  await c.tamano(ancho, ancho * 0.625);
  await c.ir(direccion);
  await c.hasta(`document.querySelector('h1')?.textContent === 'Faro' && !document.querySelector('[data-foco="arrancar-web"]')?.disabled`, 40000);
  await c.dormir(4000);
  await c.grabar(`${P}/${nombre}.webm`);
  await pasos();
  c.parar();
};
const proyecto = async (nombre) => {
  await c.evaluar(`[...document.querySelectorAll('header button')].find((b) => b.textContent.includes('${nombre}')).click()`);
  await c.hasta(`document.querySelector('h1')?.textContent === '${nombre}'`);
};

await parte('cabina', async () => {
  await c.dormir(2500);
  await c.clic(di('Contexto', 'Context'));
  await c.dormir(1500);
  await proyecto('Marea');
  await c.dormir(3000);
  await proyecto('Faro');
  await c.dormir(2500);
}, { movimiento: true });

await parte('sesion', async () => {
  await c.dormir(500);
  await c.clic(di('Nueva sesión', 'New session'));
  await c.hasta(`[...document.querySelectorAll('.xterm')].some((x) => x.offsetParent)`);
  await c.dormir(2000);
  for (const letra of di('guarda un umbral de viento para cada puerto', 'store a wind threshold for each harbour')) {
    await c.teclear(letra);
    await c.dormir(35);
  }
  await c.tecla('Enter', 'Enter', 13, { text: '\r' });
  await c.dormir(11000);
}, { movimiento: true, ancho: 1440 }); // más estrecha, el texto de la terminal se parte mal

// ---------- Con un cursor pintado, para que se vea qué se pulsa ----------

const NODO = (que) => `(() => {
  const q = ${JSON.stringify(que)};
  const donde = document.querySelector('dialog[open]') || document;
  let n = null;
  try { n = donde.querySelector(q); } catch { /* es un texto */ }
  return n || [...donde.querySelectorAll('button, a')].find((b) => b.offsetParent && b.textContent.trim().startsWith(q)) || null;
})()`;
// Lleva el cursor hasta un botón (por selector o por su texto) y lo pulsa.
const pulsar = async (que, espera = 1200) => {
  await c.hasta(`!!${NODO(que)}`, 15000, que);
  await c.evaluar(`(async () => {
    let n = ${NODO(que)};
    n.scrollIntoView({ block: 'nearest' });
    await new Promise((r) => setTimeout(r, 200));
    let raton = document.getElementById('raton');
    if (!raton) {
      raton = document.createElement('div');
      raton.id = 'raton';
      raton.popover = 'manual'; // en la capa de arriba, también sobre las ventanas
      raton.style.cssText = 'position:fixed;inset:auto;left:640px;top:420px;margin:0;padding:0;border:0;background:none;overflow:visible;pointer-events:none;transition:left .6s ease,top .6s ease';
      raton.innerHTML = '<svg width="26" height="30" viewBox="0 0 26 30" style="display:block;transition:transform .12s"><path d="M3 2v21l5.500-5 3.800 9 4-1.700-3.800-8.800H20z" fill="#fff" stroke="#050816" stroke-width="1.800" stroke-linejoin="round"/></svg>';
      document.body.append(raton);
    }
    if (raton.matches(':popover-open')) raton.hidePopover();
    raton.showPopover();
    await new Promise((r) => setTimeout(r, 60));
    n = ${NODO(que)} || n; // la lista se repinta sola
    const caja = n.getBoundingClientRect();
    raton.style.left = caja.left + Math.min(caja.width / 2, 120) + 'px';
    raton.style.top = caja.top + caja.height / 2 + 'px';
    await new Promise((r) => setTimeout(r, 750));
    raton.firstChild.style.transform = 'scale(.75)';
    await new Promise((r) => setTimeout(r, 160));
    (${NODO(que)} || n).click();
    raton.firstChild.style.transform = '';
  })()`);
  await c.dormir(espera);
};
const escribir = async (texto, pausa = 45) => {
  for (const letra of texto) {
    await c.teclear(letra);
    await c.dormir(pausa);
  }
};
const bajar = (selector, cuanto) => c.evaluar(`document.querySelector(${JSON.stringify(selector)}).scrollBy({ top: ${cuanto}, behavior: 'smooth' })`);
const cerrarVentana = async () => {
  await c.evaluar(`document.querySelector('dialog[open]').close()`);
  await c.dormir(900);
};

await parte('servicios', async () => {
  // Entera a la vista: abajo del todo, sus botones quedan cortados al crecer.
  await c.evaluar(`document.querySelector('[data-foco="arrancar-web"]').closest('li').scrollIntoView({ block: 'center', behavior: 'smooth' })`);
  await c.dormir(1200);
  await pulsar('[data-foco="arrancar-web"]');
  await c.hasta(`!!document.querySelector('[data-foco="parar-web"]') && document.body.innerText.includes('localhost:8765')`, 20000, 'servicio en marcha');
  await c.dormir(1200);
  await pulsar('[data-foco="registro-web"]', 600);
  for (const ruta of ['', 'index.html', 'faro/avisos.py']) {
    await fetch(`http://127.0.0.1:8765/${ruta}`);
    await c.dormir(1500);
  }
  await c.dormir(2500);
  await cerrarVentana();
  await pulsar('[data-foco="parar-web"]');
  await c.hasta(`!!document.querySelector('[data-foco="arrancar-web"]')`, 20000, 'servicio parado');
  await c.dormir(1500);
});

const LATERAL = `section[aria-label="${di('Notas del proyecto', 'Project notes')}"]`;
const AGENTES = `[aria-label="${di('Agentes', 'Agents')}"]`;
const pestana = (texto) => c.evaluar(`[...document.querySelectorAll('${LATERAL} [role="tab"]')].forEach((b) => { if (b.innerText.includes('${texto}')) b.dataset.grabar = '${texto}'; })`)
  .then(() => pulsar(`[data-grabar="${texto}"]`, 2200));

await parte('notas', async () => {
  await c.dormir(800);
  await pestana(di('Bitácora', 'Journal'));
  await pestana(di('Ficha', 'Overview'));
  await pestana(di('Tareas', 'Tasks'));
  await pulsar('#buscar', 200);
  await c.evaluar(`document.getElementById('buscar').focus()`);
  await escribir(di('viento', 'wind'), 110);
  await c.dormir(2500);
  await c.tecla('Escape', 'Escape', 27);
  await c.dormir(900);
  await pulsar(`${LATERAL} input.casilla`, 1800);
  await pulsar(`${LATERAL} button.archivar`, 2000);
  await pulsar(`${LATERAL} [data-foco="archivadas"]`, 300);
  await c.hasta(`!!document.querySelector('dialog[open] ul.filas li')`, 10000, 'tareas archivadas');
  await c.dormir(3500);
});

const abierta = (cuantas) => c.hasta(`document.querySelectorAll('#sesiones-abiertas > div').length === ${cuantas} && [...document.querySelectorAll('.xterm')].some((x) => x.offsetParent)`, 15000, `${cuantas} sesiones`);

await parte('varias-sesiones', async () => {
  await c.dormir(500);
  await pulsar(di('Nueva sesión', 'New session'), 200);
  await abierta(1);
  await c.dormir(1200);
  await escribir(di('guarda un umbral para cada puerto', 'store a threshold for each harbour'), 30);
  await c.tecla('Enter', 'Enter', 13, { text: '\r' });
  await c.dormir(2500);
  await pulsar(di('Cabina', 'Cockpit'), 1500);
  await c.evaluar(`[...document.querySelectorAll('#proyectos button')].find((b) => b.textContent.includes('Marea')).dataset.grabar = 'marea'`);
  await pulsar('[data-grabar="marea"]', 1500);
  await pulsar(di('Reanudar', 'Resume'), 200);
  await abierta(2);
  await c.dormir(1500);
  await c.evaluar(`[...document.querySelectorAll('aside [role="tab"]')][1].dataset.grabar = 'tareas'`);
  await pulsar('[data-grabar="tareas"]', 2200);
  await pulsar('#sesiones-abiertas > div:first-of-type button', 2000);
  await pulsar('aside [role="tab"]', 2500);
}, { ancho: 1272 }); // las pestañas en su fila, enteras las dos: de 1280 a unos 1750 se cortan

await parte('agente', async () => {
  await c.dormir(1000);
  await c.evaluar(`[...document.querySelectorAll('${LATERAL} li')].find((l) => l.innerText.includes('${di('última lectura', 'latest reading')}')).querySelector('button').dataset.grabar = 'lanzar'`);
  await pulsar('[data-grabar="lanzar"]', 1500);
  await pulsar('Sonnet', 300);
  await c.hasta(`document.querySelector('${AGENTES}').innerText.includes('${di('Trabajando', 'Working')}')`, 15000, 'agente en marcha');
  await c.dormir(1200);
  await pulsar(`${AGENTES} [data-foco^="registro-"]`, 500);
  await c.hasta(`document.querySelector('dialog[open]').innerText.includes('${di('está en mi rama', 'is on my branch')}')`, 40000, 'agente acabado');
  await c.dormir(1500);
  await cerrarVentana();
  await c.hasta(`document.querySelector('${AGENTES}').innerText.includes('${di('Ha terminado', 'Finished')}')`, 20000, 'ha terminado');
  await c.dormir(1000);
  await pulsar(`${AGENTES} [data-foco^="informe-"]`, 3000);
  await c.evaluar(`(() => { const v = document.querySelector('dialog[open]'); [v, ...v.querySelectorAll('*')].find((n) => n.scrollHeight > n.clientHeight + 40 && getComputedStyle(n).overflowY !== 'visible').dataset.grabar = 'informe'; })()`);
  for (let i = 0; i < 3; i += 1) {
    await bajar('[data-grabar="informe"]', 330);
    await c.dormir(2600);
  }
  await cerrarVentana();
  await pulsar(`${AGENTES} [data-foco^="conservar-"]`, 1500);
  await c.evaluar(`document.querySelector('${AGENTES} li').scrollIntoView({ block: 'end', behavior: 'smooth' })`);
  await c.dormir(2500);
});
if (c.consola.length) console.log(c.consola.join('\n'));
process.exit(0);
