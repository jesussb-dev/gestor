// Con `/clear` la sesión es otra y el planeta sigue siendo el mismo: ni sale uno nuevo en la cabina ni la órbita de «En
// vivo» vuelve a empezar. Y el número que acompaña al proyecto es el de sus planetas. Acaba con código 1 si algo va mal.
// node un-planeta.mjs <carpeta de trabajo>   (con el `claude` de mentira recién arrancado; ver LEEME.md)
import { readFileSync } from 'node:fs';
import { conectar } from './cdp.mjs';

const P = process.argv[2];
if (!P) throw new Error('Falta la carpeta de trabajo (ver LEEME.md)');
const direccion = readFileSync(`${P}/managents-falso.log`, 'utf8').match(/http:\/\/127\.0\.0\.1:\d+\/\S*#t=[\w-]+/)[0];
const c = await conectar(Number(process.env.PUERTO_CHROME || 9333));
let mal = 0;
const mira = (que, bien, dato) => { if (!bien) mal += 1; console.log(`${bien ? '✓' : '✗'} ${que} · ${dato}`); };
const cabina = () => c.evaluar(`({
  planetas: document.querySelectorAll('.cifra-cuerpo').length,
  numero: Number(document.querySelector('#proyectos button[aria-current=true] span:last-child').textContent),
  sesiones: document.querySelectorAll('li[data-id]').length,
  abiertos: [...document.querySelectorAll('.cifra-cuerpo.abierta')].map((n) => n.textContent),
})`);
const enSesion = `!document.getElementById('sesiones-abiertas').hidden`;
const sesionViva = `document.querySelector('.rotulo-contexto strong')?.textContent`;

await c.enviar('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'no-preference' }] });
await c.tamano(1500, 950);
await c.ir(direccion);
await c.hasta(`document.querySelectorAll('.cifra-cuerpo').length > 0`, 20000, 'planetas');
const antes = await cabina();
mira('el número del proyecto es el de planetas', antes.numero === antes.planetas, JSON.stringify(antes));

await c.clic('Nueva sesión');
await c.hasta(`${enSesion} && [...document.querySelectorAll('.xterm')].some((x) => x.offsetParent)`, 10000, 'modo sesión');
await c.dormir(1500);
await c.teclear('v');
await c.hasta(`/8/.test(${sesionViva} || '')`, 10000, 'contexto en la órbita');
await c.dormir(2500);
const lleno = await c.evaluar(sesionViva);
// Si la órbita empieza de nuevo, sus rótulos se esconden mientras llega la cámara.
await c.evaluar(`(() => {
  window.llegadas = 0;
  const capa = document.querySelector('.rotulo-contexto').parentElement;
  new MutationObserver(() => { if (capa.classList.contains('llegando')) window.llegadas += 1; }).observe(capa, { attributes: true, attributeFilter: ['class'] });
})()`);
await c.teclear('wc');
await c.hasta(`${sesionViva} !== ${JSON.stringify(lleno)} && !/8/.test(${sesionViva} || '')`, 10000, 'contexto vacío tras /clear');
await c.dormir(1500);
mira('tras /clear la órbita no vuelve a empezar', await c.evaluar('window.llegadas') === 0, `${lleno} → ${await c.evaluar(sesionViva)}, ${await c.evaluar('window.llegadas')} llegadas`);
await c.captura(`${P}/un-planeta-orbita.png`);

const volver = async () => { await c.clic('Cabina'); await c.dormir(2500); return cabina(); };
const recien = await volver();
mira('antes del primer turno, el planeta de siempre sigue abierto', recien.planetas === antes.planetas + 1 && recien.abiertos.length === 1, JSON.stringify(recien));
// La sesión nueva aún no está en la lista: su fila es la de antes, y «Volver» lleva a la terminal que hay.
await c.clic('Volver');
await c.hasta(enSesion, 5000, 'modo sesión');
await c.dormir(800);
await c.teclear('v');
await c.hasta(`/8/.test(${sesionViva} || '')`, 10000, 'contexto de la sesión nueva');
const despues = await volver();
mira('con la sesión nueva escrita no hay ni una fila ni un planeta más',
  despues.sesiones === recien.sesiones && despues.sesiones === despues.planetas && despues.planetas === recien.planetas && despues.numero === recien.planetas && despues.abiertos.length === 1, JSON.stringify(despues));

const pestanas = await c.evaluar(`document.querySelectorAll('#sesiones-abiertas > div').length`);
mira('«Volver» no ha abierto otra terminal', pestanas === 1, `${pestanas} pestañas`);

// La fila señala su planeta.
const fichaDe = async (fila) => {
  const [x, y] = await c.evaluar(`(() => { const r = document.querySelectorAll('li[data-id]')[${fila}].getBoundingClientRect(); return [r.left + 60, r.top + 12]; })()`);
  await c.enviar('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y });
  await c.dormir(400);
  return c.evaluar(`(() => { const f = document.querySelector('.ficha-cuerpo'); return f.hidden ? null : f.textContent; })()`);
};
const ficha = await fichaDe(0);
mira('la fila señala su planeta, con las dos sesiones', /2 sesiones/.test(ficha || ''), ficha);
await c.captura(`${P}/un-planeta-cabina.png`);
if (c.consola.length) console.log(c.consola.join('\n'));
c.cerrar();
process.exit(mal ? 1 : 0);
