// Pasar de un proyecto a otro: que se vea el elegido aunque sus datos lleguen antes que los del anterior, que el sistema
// de antes no siga girando mientras tanto, que los planetas salgan igual de deprisa sean pocos o muchos, y que se puedan
// apuntar. Acaba con código 1 si algo va mal.
// node cambio-de-proyecto.mjs <carpeta de trabajo>   (con la demostración, y un Chrome que use la gráfica; ver LEEME.md)
import { readFileSync } from 'node:fs';
import { conectar } from './cdp.mjs';

const P = process.argv[2];
if (!P) throw new Error('Falta la carpeta de trabajo (ver LEEME.md)');
const direccion = readFileSync(`${P}/demo.log`, 'utf8').match(/http:\/\/127\.0\.0\.1:\d+\/\S*#t=[\w-]+/)[0];
const c = await conectar(Number(process.env.PUERTO_CHROME || 9333));
await c.enviar('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'no-preference' }] });
await c.tamano(1440, 900);
await c.ir(direccion);
await c.hasta(`document.querySelectorAll('.cifra-cuerpo').length > 0`, 20000, 'planetas');

let mal = 0;
const mira = (que, bien, dato = '') => { if (!bien) mal += 1; console.log(`${bien ? '✓' : '✗'} ${que}${dato === '' ? '' : ` · ${dato}`}`); };
const pulsar = (nombre) => c.evaluar(`[...document.querySelectorAll('#proyectos button')].find((b) => b.textContent.trim().startsWith('${nombre}')).click()`);
const titulo = () => c.evaluar(`document.querySelector('h1').textContent`);
const rotulos = (cuales = '') => c.evaluar(`document.querySelectorAll('.cifra-cuerpo${cuales}').length`);
// `tarda`: lo que se retrasa la respuesta de cada proyecto, en ms. `muchas`: el que pasa a tener 50 sesiones. `falla`: el que da error.
await c.evaluar(`(() => {
  window.montaje = { tarda: {}, muchas: null, falla: null };
  const deVerdad = window.fetch;
  window.fetch = async (ruta, ...resto) => {
    const nombre = String(ruta).match(/api\\/proyecto\\?nombre=([^&]+)/)?.[1];
    const respuesta = await deVerdad(ruta, ...resto);
    if (!nombre) return respuesta;
    await new Promise((r) => setTimeout(r, window.montaje.tarda[nombre] || 0));
    if (nombre === window.montaje.falla) throw new TypeError('sin red');
    if (nombre !== window.montaje.muchas) return respuesta;
    const datos = await respuesta.json();
    datos.sesiones = Array.from({ length: 50 }, (_, i) => ({ ...datos.sesiones[i % datos.sesiones.length], id: 'de-mas-' + i, contexto: 20000 + 5000 * i }));
    return new Response(JSON.stringify(datos), { headers: { 'Content-Type': 'application/json' } });
  };
})()`);
const montar = (cambios) => c.evaluar(`Object.assign(window.montaje, { tarda: {}, muchas: null, falla: null }, ${JSON.stringify(cambios)})`);

// Dos proyectos seguidos, y el primero contesta el último.
await montar({ tarda: { Marea: 900 } });
await pulsar('Marea');
await c.dormir(100);
await pulsar('Faro');
await c.dormir(1800);
mira('se queda el último elegido, aunque el anterior conteste después', await titulo() === 'Faro', await titulo());

await montar({ tarda: { Marea: 900 } });
await pulsar('Marea');
await c.dormir(500);
mira('al elegir otro, el sistema de antes se va sin esperar a los datos', await rotulos() === 0, await rotulos());
await c.hasta(`document.querySelector('h1').textContent === 'Marea'`, 5000, 'Marea');

await montar({ muchas: 'Faro' });
await pulsar('Faro');
await c.hasta(`document.querySelectorAll('.cifra-cuerpo').length === 50`, 5000, '50 planetas');
await c.dormir(1500);
const pronto = await rotulos(':not([hidden])');
await c.captura(`${P}/cambio-muchas.png`);
await c.dormir(3500);
const alFinal = await rotulos(':not([hidden])');
mira('50 planetas han salido en segundo y medio', alFinal > 30 && pronto > 0.85 * alFinal, `${pronto} de ${alFinal}`);

let apuntados = 0;
for (let i = 0; i < 6; i += 1) {
  const [x, y] = await c.evaluar(`(() => { const l = [...document.querySelectorAll('.cifra-cuerpo:not([hidden])')], r = l[Math.floor(l.length * ${i} / 6)].getBoundingClientRect(); return [r.left - 10, r.top + 8]; })()`);
  await c.enviar('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y });
  await c.dormir(150);
  if (await c.evaluar(`!document.querySelector('.ficha-cuerpo').hidden && document.querySelectorAll('li[data-sobre="true"]').length === 1`)) apuntados += 1;
}
mira('al apuntar a un planeta sale su ficha y se marca su sesión', apuntados >= 5, `${apuntados} de 6`);

await montar({ falla: 'Marea' });
await pulsar('Marea');
await c.dormir(1500);
mira('si el otro no se puede leer, vuelve el de antes', await titulo() === 'Faro' && await rotulos() > 0, `${await titulo()}, ${await rotulos()} planetas`);
await montar({});
await pulsar('Marea');
await c.dormir(1200);
mira('y se puede volver a pulsar', await titulo() === 'Marea', await titulo());
if (c.consola.length) console.log(c.consola.join('\n'));
c.cerrar();
process.exit(mal ? 1 : 0);
