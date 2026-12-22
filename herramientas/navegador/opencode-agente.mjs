import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { conectar } from './cdp.mjs';

// El agente autónomo con el `opencode` de verdad: lanza desde el panel tres tareas `#auto` con OpenCode
// (una que acaba sola, una que corta el tope y una que se para a mano), espera, mira su informe, conserva
// el de la primera, abre su registro y su sesión, y borra los agentes. Gasta lo que cueste el modelo de
// OpenCode configurado (con uno gratuito, nada; pero sus encargos y el repo de juguete van a quien lo sirve).
// Uso: node opencode-agente.mjs <carpeta> [minutos de espera], con ManAgents lanzado como dice LEEME.md
// («El agente autónomo con OpenCode»): el `claude` de mentira, un `HOME` nuevo y TOPE_AGENTE=3.
const P = process.argv[2];
if (!P) throw new Error('Falta la carpeta de trabajo (ver LEEME.md)');
const PUERTO = 8791;
const ESPERA = Number(process.argv[3] || 8) * 60_000;
const DATOS = `${P}/datos-falso`;
const SALIDA = process.env.CAPTURAS || P;
const token = readFileSync(`${P}/managents-falso.log`, 'utf8').match(/#t=([\w-]+)/)[1];
const paso = (texto) => console.log(`· ${new Date().toLocaleTimeString()} ${texto}`);
const TEXTO = (selector) => `(document.querySelector(${JSON.stringify(selector)})?.innerText || '').replace(/\\s*\\n\\s*/g, ' | ')`;
const AGENTES = '[aria-label="Agentes"]';
const VENTANA = 'dialog[open]';
const aviso = `document.getElementById('aviso').hidden ? '' : document.getElementById('aviso').textContent`;
const comprobar = (cierto, que) => {
  if (!cierto) throw new Error(`No se cumple: ${que}`);
  paso(`✓ ${que}`);
};
const enLaBoveda = () => {
  const carpeta = `${DATOS}/Boveda/Proyectos/ManAgents/Informes`;
  return existsSync(carpeta) ? readdirSync(carpeta).sort() : [];
};
// La tarjeta de un agente, por un trozo de su tarea: su identificador y lo que dice.
const tarjeta = (trozo) => `(() => {
  const li = [...document.querySelectorAll('${AGENTES} li')].find((l) => l.innerText.includes(${JSON.stringify(trozo)}));
  return li ? { id: li.querySelector('[data-foco^="registro-"]').dataset.foco.slice(9), texto: li.innerText.replace(/\\s*\\n\\s*/g, ' | ') } : null;
})()`;
const informeDe = async (id) => {
  await c.clic(`[data-foco="informe-${id}"]`);
  await c.hasta(`document.querySelector('${VENTANA}')?.innerText.includes('Lo que mide ManAgents')`, 15000, `informe de ${id}`);
  await c.dormir(1200);
  const texto = await c.evaluar(`document.querySelector('${VENTANA}').innerText`);
  return texto;
};
const cerrar = () => c.evaluar(`document.querySelector('${VENTANA}')?.close()`);

const c = await conectar(9333);
await c.tamano(1500, 950);
await c.ir(`http://127.0.0.1:${PUERTO}/?escena=no#t=${token}`);
await c.hasta(`document.querySelector('h1')?.textContent === 'ManAgents'`, 20000, 'cabina pintada');
await c.dormir(1500);

// 1. Lanzar cada tarea #auto con OpenCode
const focos = await c.evaluar(`[...new Set([...document.querySelectorAll('[data-foco^="agente-"]')].map((b) => b.dataset.foco))]`);
paso(`tareas para el agente: ${focos.join(', ')}`);
for (const [n, foco] of focos.entries()) {
  await c.clic(`[data-foco="${foco}"]`);
  await c.hasta(`document.querySelector('[aria-label="Modelo del agente"] [data-herramienta="opencode"]')`, 5000, 'OpenCode entre las opciones');
  await c.dormir(800);
  if (n === 0) {
    paso(`opciones: ${await c.evaluar(`[...document.querySelectorAll('[aria-label="Modelo del agente"] button')].map((b) => b.innerText.replace(/\\s+/g, ' ')).join(' ¦ ')`)}`);
    await c.captura(`${SALIDA}/oa-1-opciones.png`);
  }
  await c.clic('[aria-label="Modelo del agente"] [data-herramienta="opencode"]');
  await c.hasta(`${aviso}.includes('Agente lanzado con OpenCode')`, 40000, 'aviso de lanzado');
  paso(`aviso: ${await c.evaluar(aviso)}`);
  await c.dormir(1500);
}
await c.hasta(`(${TEXTO(AGENTES)}.match(/Trabajando/g) || []).length === ${focos.length}`, 20000, 'todos trabajando');
const lista = await c.evaluar(TEXTO(AGENTES));
paso(`agentes: ${lista}`);
comprobar((lista.match(/OpenCode/g) || []).length === focos.length, 'cada tarjeta lleva la etiqueta OpenCode');
comprobar(!(await c.evaluar(`!!document.querySelector('${AGENTES} [data-foco^="adjuntar-"]')`)), 'mientras trabajan no se ofrece «Adjuntar»');
await c.captura(`${SALIDA}/oa-2-trabajando.png`);

// 2. Mientras trabaja, su informe se calcula al vuelo
const doble = await c.evaluar(tarjeta('doble'));
const alVuelo = await informeDe(doble.id);
paso(`informe al vuelo: ${alVuelo.split('\n').slice(0, 4).join(' ¦ ')}`);
await c.captura(`${SALIDA}/oa-3-al-vuelo.png`);
await cerrar();

// 3. Parar a mano el que duerme dos veces
await c.dormir(15000);
const aMano = await c.evaluar(tarjeta('dos veces'));
await c.clic(`[data-foco="parar-${aMano.id}"]`);
await c.hasta(`${TEXTO(AGENTES)}.includes('Parado sin acabar')`, 20000, 'parado a mano');
paso(`tras parar: ${(await c.evaluar(tarjeta('dos veces'))).texto}`);
await c.captura(`${SALIDA}/oa-4-parado.png`);

// 4. Esperar a que acaben los otros dos (uno solo, otro por el tope)
const fin = Date.now() + ESPERA;
while (await c.evaluar(`${TEXTO(AGENTES)}.includes('Trabajando')`)) {
  if (Date.now() > fin) throw new Error('Los agentes no acabaron a tiempo');
  await c.dormir(5000);
}
await c.dormir(4000);
paso(`acabados: ${await c.evaluar(TEXTO(AGENTES))}`);
comprobar((await c.evaluar(tarjeta('doble'))).texto.includes('Ha terminado'), 'el de doble(n) ha terminado solo');
comprobar(await c.evaluar(`!!document.querySelector('${AGENTES} [data-foco="adjuntar-${doble.id}"]')`), 'ya acabado, se ofrece «Adjuntar»');
await c.captura(`${SALIDA}/oa-5-acabados.png`);

// 5. Sus informes
const delDoble = await informeDe(doble.id);
paso(`informe de doble(n):\n${delDoble}`);
comprobar(delDoble.includes('Terminó su turno solo'), 'el informe dice que terminó su turno solo');
await c.captura(`${SALIDA}/oa-6-informe-doble.png`);
await c.evaluar(`(() => { const d = document.querySelector('${VENTANA} [tabindex]:not([hidden])'); d.scrollTop = d.scrollHeight; })()`);
await c.dormir(1000);
await c.captura(`${SALIDA}/oa-6-informe-doble-final.png`);
await cerrar();
const delTope = await informeDe((await c.evaluar(tarjeta('tres veces'))).id);
paso(`informe del tope: ${delTope.split('\n').filter((l) => /Cómo acabó|tope|Órdenes|sin resultado/.test(l)).join(' ¦ ')}`);
comprobar(delTope.includes('la paró el tope de 3 min'), 'el del tope dice que lo paró el tope');
await c.captura(`${SALIDA}/oa-7-informe-tope.png`);
await cerrar();
const delParado = await informeDe(aMano.id);
comprobar(delParado.includes('la pararon desde el panel'), 'el parado a mano dice que lo pararon desde el panel');
await cerrar();

// 6. Conservar el de doble(n), su registro y su sesión
await c.clic(`[data-foco="conservar-${doble.id}"]`);
await c.hasta(`${aviso}.includes('conservados en')`, 10000, 'aviso de conservado');
await c.dormir(800);
paso(`en la bóveda: ${enLaBoveda().join(', ')}`);
comprobar(enLaBoveda().length === 2, 'su informe y su registro en Informes/');
await c.clic(`[data-foco="registro-${doble.id}"]`);
await c.hasta(`document.querySelector('${VENTANA} pre')?.innerText.includes('▸ bash')`, 10000, 'registro con sus órdenes');
await c.dormir(1000);
paso(`registro: ${(await c.evaluar(`document.querySelector('${VENTANA} pre').innerText`)).split('\n').slice(0, 8).join(' ¦ ')}`);
await c.captura(`${SALIDA}/oa-8-registro.png`);
await cerrar();
await c.clic(`[data-foco="adjuntar-${doble.id}"]`);
await c.dormir(2500);
const fuera = (() => { try { return readFileSync(`${DATOS}/fuera.log`, 'utf8').trim(); } catch { return ''; } })();
paso(`fuera.log: ${fuera}`);
comprobar(/"-s", "ses_/.test(fuera), '«Adjuntar» abre su sesión con opencode -s');

// 7. Borrar: el del tope (sin commits) se va; el de doble(n), con commits solo en su rama, no
for (const trozo of ['tres veces', 'doble']) {
  const { id } = await c.evaluar(tarjeta(trozo));
  await c.clic(`[data-foco="pedir-borrar-${id}"]`);
  await c.hasta(`!!document.querySelector('[data-foco="borrar-${id}"]')`, 5000, 'confirmación');
  await c.clic(`[data-foco="borrar-${id}"]`);
  await c.dormir(4000);
  paso(`borrar «${trozo}»: ${await c.evaluar(aviso)}`);
  await c.captura(`${SALIDA}/oa-9-borrar-${trozo.replace(/\W+/g, '-')}.png`);
}
paso(`agentes al final: ${await c.evaluar(TEXTO(AGENTES))}`);
comprobar(!(await c.evaluar(tarjeta('tres veces'))), 'el del tope ya no está');
comprobar(!!(await c.evaluar(tarjeta('doble'))), 'el de doble(n) sigue: su rama tiene commits que no están en otra');
paso(`errores de la consola: ${c.consola.filter((linea) => linea.startsWith('[error]')).join(' ¦ ') || 'ninguno'}`);
process.exit(0);
