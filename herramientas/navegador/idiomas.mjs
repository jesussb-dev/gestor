import { readFileSync } from 'node:fs';
import { conectar } from './cdp.mjs';

// La página en los dos idiomas y el cambio con una sesión abierta, con la demostración (no toca nada de nadie):
//   LC_ALL=en_US.UTF-8 LANGUAGE= managents --demo --no-abrir > <carpeta>/demo.log
// Uso: [PUERTO_CHROME=9333] node idiomas.mjs <carpeta>
const P = process.argv[2];
if (!P) throw new Error('Falta la carpeta de trabajo (ver LEEME.md)');
const direccion = readFileSync(`${P}/demo.log`, 'utf8').match(/http:\/\/\S+/)[0].replace('/#', '/?escena=no#');
const comprobar = (cierto, que) => {
  if (!cierto) throw new Error(`No se cumple: ${que}`);
  console.log(`· ✓ ${que}`);
};
const c = await conectar(Number(process.env.PUERTO_CHROME || 9333));
const VENTANA = 'dialog[open]';

// Lo que se lee en la página (y en los títulos y rótulos) que está en español habiendo traducción.
const EN_ESPANOL = `import('/textos.js').then(({ TEXTOS }) => {
  const visto = [document.body.innerText, ...[...document.querySelectorAll('[title],[aria-label],[placeholder]')]
    .flatMap((n) => ['title', 'aria-label', 'placeholder'].map((a) => n.getAttribute(a) || ''))].join('\\n');
  return Object.entries(TEXTOS).filter(([de, a]) => de !== a && !de.includes('{') && de.trim().length > 4
    && new RegExp('(^|[^\\\\p{L}])' + de.trim().replace(/[.*+?^$()|[\\]\\\\]/g, '\\\\$&') + '($|[^\\\\p{L}])', 'u').test(visto)).map(([de]) => de);
})`;
const sinEspanol = async (donde) => {
  const quedan = await c.evaluar(EN_ESPANOL);
  comprobar(quedan.length === 0, `${donde}: nada en español${quedan.length ? ` (${quedan.join(' | ')})` : ''}`);
};
const cambiar = async (codigo) => {
  await c.evaluar(`(() => { const n = document.getElementById('idioma'); n.value = '${codigo}'; n.dispatchEvent(new Event('change')); })()`);
  await c.hasta(`document.documentElement?.lang === '${codigo}' && !!document.querySelector('#proyectos button')`, 10000, `la página en ${codigo}`);
  await c.dormir(1200);
};

await c.tamano(1500, 950);
await c.ir(direccion);
await c.hasta(`!!document.querySelector('[data-foco="proyecto-nuevo"]')`, 15000, 'la cabina');
await c.dormir(1500);
comprobar(await c.evaluar(`document.documentElement.lang === 'en'`), 'con el sistema en inglés sale en inglés');
await sinEspanol('cabina');
await c.captura(`${P}/1-cabina-en.png`);
for (const texto of ['Journal', 'Overview', 'Tasks']) {
  await c.evaluar(`[...document.querySelectorAll('[role=tab]')].find((n) => n.offsetParent && n.textContent.startsWith('${texto}')).click()`);
  await c.dormir(300);
  await sinEspanol(`pestaña ${texto}`);
  if (texto === 'Journal') await c.captura(`${P}/2-bitacora-en.png`);
}
await c.clic('[data-foco="proyecto-nuevo"]');
await c.hasta(`!!document.querySelector('${VENTANA}')`, 5000, 'la ventana');
await sinEspanol('proyecto nuevo');
await c.captura(`${P}/3-nuevo-en.png`);
await c.clic(`${VENTANA} button[type=button]`);

for (const ancho of [1920, 1280, 1000, 700, 400]) {
  await c.tamano(ancho, 850);
  await c.dormir(350);
  comprobar(await c.evaluar(`document.documentElement.scrollWidth <= innerWidth`), `a ${ancho} px no se sale de lado`);
  if (ancho === 1280 || ancho === 400) await c.captura(`${P}/4-ancho-${ancho}.png`);
}
await c.tamano(1500, 950);

await c.clic('New session');
await c.hasta(`document.body.innerText.includes('Cockpit')`, 10000, 'el modo sesión');
await c.dormir(2500);
await sinEspanol('sesión');
await c.captura(`${P}/5-sesion-en.png`);

const abiertas = () => c.evaluar(`document.querySelectorAll('#sesiones-abiertas [data-foco^="elegir-"]').length`);
comprobar(await abiertas() === 1, 'hay una sesión abierta');
await cambiar('es');
comprobar(await abiertas() === 1 && await c.evaluar(`document.body.innerText.includes('Cabina')`), 'en español, con la misma sesión abierta y sin salir de ella');
await c.captura(`${P}/6-sesion-es.png`);
await c.clic('[data-foco="volver"]');
await c.dormir(800);
await c.captura(`${P}/7-cabina-es.png`);
await c.enviar('Page.reload');
await c.dormir(1500);
comprobar(await c.evaluar(`document.documentElement.lang === 'es'`), 'al recargar sigue en español');
await cambiar('en');
const errores = c.consola.filter((linea) => /excepci|error/i.test(linea));
comprobar(errores.length === 0, `sin errores en la consola${errores.length ? `: ${errores.join(' | ')}` : ''}`);
c.cerrar();
