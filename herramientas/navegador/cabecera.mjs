// La cabecera a varios anchos, con las pestañas que se pidan y la cuota: qué va en cada fila. Acaba con código 1 si
// desborda, si la pestaña activa no se ve entera, si hay más de 3 filas (2 en la cabina) o si el logo o un botón se
// quedan solos en la suya.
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
  const $ = (id) => document.getElementById(id), reparto = [];
  const piezas = { logo: document.querySelector('header p'), proyectos: $('proyectos'), pestañas: $('sesiones-abiertas'), abiertas: $('ir-a-sesiones'), buscar: $('buscar').closest('label'), idioma: $('idioma').closest('label'), actualizar: $('actualizar') };
  document.querySelectorAll('#cuota > span > *').forEach((x, i) => { piezas['cuota' + i] = x; });
  for (const [nombre, x] of Object.entries(piezas)) {
    if (!x.offsetParent) continue;
    const b = x.getBoundingClientRect(), y = (b.top + b.bottom) / 2, fila = reparto.find((f) => Math.abs(f.y - y) < 12);
    if (fila) fila.q.push(nombre); else reparto.push({ y, q: [nombre] });
  }
  reparto.sort((a, b) => a.y - b.y);
  const h = document.querySelector('header'), n = [...h.querySelectorAll('nav')].find((x) => !x.hidden);
  const a = n.querySelector('[data-activa="true"]'), r = a?.getBoundingClientRect(), v = n.getBoundingClientRect();
  const [volver, otra] = ['volver', 'otra'].map((f) => n.querySelector(\`[data-foco="\${f}"]\`)?.getBoundingClientRect());
  return { alto: h.offsetHeight, filas: reparto.map((f) => f.q.join(' ')), barra: n.clientWidth, contenido: n.scrollWidth, activaALaVista: r ? r.left >= volver.right - 1 && r.right <= otra.left + 1 : null, botones: volver ? volver.left >= v.left - 1 && otra.right <= v.right + 1 : null, desborda: document.documentElement.scrollWidth > innerWidth };
})()`;
let mal = 0;
for (const donde of ['sesion', 'cabina']) {
  if (donde === 'cabina') { await c.clic('Cabina'); await c.dormir(400); }
  for (const ancho of [1920, 1500, 1366, 1280, 1024, 840, 831, 800, 768, 744, 640, 536, 430, 400, 360]) {
    await c.tamano(ancho, 950);
    await c.dormir(250);
    const m = await c.evaluar(medida);
    const motivos = [m.desborda && 'desborda', m.activaALaVista === false && 'pestaña activa cortada', m.botones === false && 'botones de la barra fuera',
      m.filas.length > (donde === 'sesion' ? 3 : 2) && 'demasiadas filas', m.filas.some((f) => ['logo', 'idioma', 'actualizar', 'abiertas', 'cuota2'].includes(f)) && 'una pieza sola'].filter(Boolean);
    mal += motivos.length ? 1 : 0;
    console.log(motivos.length ? `MAL (${motivos.join(', ')})` : 'bien', donde, ancho, JSON.stringify(m));
    if ([1500, 1024, 744, 536, 360].includes(ancho)) await c.captura(`${P}/cabecera-${donde}-${ancho}.png`);
  }
}
console.log(mal ? `${mal} anchos mal` : 'todos los anchos bien');
process.exit(mal ? 1 : 0);
