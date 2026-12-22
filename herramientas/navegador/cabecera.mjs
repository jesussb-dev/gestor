// La cabecera cabe en una fila: mide su alto a varios anchos, con las pestañas que se pidan y la cuota.
// node cabecera.mjs <carpeta de trabajo> [pestañas]   (con `lanzar.py falso`; ver LEEME.md)
import { readFileSync } from 'node:fs';
import { conectar } from './cdp.mjs';

const P = process.argv[2];
if (!P) throw new Error('Falta la carpeta de trabajo (ver LEEME.md)');
const cuantas = Number(process.argv[3] || 2);
const token = readFileSync(`${P}/managents-falso.log`, 'utf8').match(/#t=([\w-]+)/)[1];
const c = await conectar(9333);
await c.tamano(1500, 950);
await c.ir('about:blank');
await c.ir(`http://127.0.0.1:8791/?escena=no#t=${token}`);
const pestanas = `document.querySelectorAll('#sesiones-abiertas > div').length`;
await c.hasta(`!!document.querySelector('h1')?.textContent`, 15000, 'página pintada');
await c.dormir(500);
while (await c.evaluar(pestanas) < cuantas) {
  const antes = await c.evaluar(pestanas);
  if (!await c.evaluar(`document.getElementById('sesiones-abiertas').hidden`)) await c.clic('Cabina');
  await c.dormir(1700); // el botón queda desactivado 1,5 s tras pulsarlo
  await c.clic('Nueva sesión');
  await c.hasta(`${pestanas} > ${antes}`, 8000, 'otra pestaña');
}
if (await c.evaluar(`document.getElementById('sesiones-abiertas').hidden`)) await c.clic('#ir-a-sesiones');
await c.hasta(`!document.getElementById('cuota').hidden`, 5000, 'cuota a la vista');
const medida = `(() => {
  const h = document.querySelector('header'), n = [...h.querySelectorAll('nav')].find((x) => !x.hidden);
  const filas = new Set([...h.children].filter((x) => x.offsetParent).map((x) => { const r = x.getBoundingClientRect(); return Math.round((r.top + r.bottom) / 2 / 10); })).size;
  const a = n.querySelector('[data-activa="true"]'), r = a?.getBoundingClientRect(), v = n.getBoundingClientRect();
  const [volver, otra] = ['volver', 'otra'].map((f) => n.querySelector(\`[data-foco="\${f}"]\`)?.getBoundingClientRect());
  return { alto: h.offsetHeight, filas, barra: n.clientWidth, contenido: n.scrollWidth, activaALaVista: r ? r.left >= volver.right - 1 && r.right <= otra.left + 1 : null, botones: volver ? volver.left >= v.left - 1 && otra.right <= v.right + 1 : null, desborda: document.documentElement.scrollWidth > innerWidth };
})()`;
for (const donde of ['sesion', 'cabina']) {
  if (donde === 'cabina') { await c.clic('Cabina'); await c.dormir(400); }
  for (const ancho of [1920, 1500, 1366, 1280, 1024, 800, 400]) {
    await c.tamano(ancho, 950);
    await c.dormir(250);
    console.log(donde, ancho, JSON.stringify(await c.evaluar(medida)));
    if (ancho === 1500 || ancho === 1024) await c.captura(`${P}/cabecera-${donde}-${ancho}.png`);
  }
}
process.exit(0);
