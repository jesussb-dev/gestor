// Graba las dos animaciones del README sobre `gestor --demo` (ver LEEME.md): todo lo que sale es inventado.
//   node grabar-readme.mjs <carpeta con demo.log>   → cabina.webm y sesion.webm en esa carpeta
import { readFileSync } from 'node:fs';
import { conectar } from './cdp.mjs';

const P = process.argv[2];
const [, direccion] = readFileSync(`${P}/demo.log`, 'utf8').match(/(http:\/\/\S+)/);
const c = await conectar(9333);
await c.enviar('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'no-preference' }] });
await c.tamano(1280, 800);
await c.ir(direccion);
await c.hasta(`document.querySelector('h1')?.textContent === 'Faro'`, 40000);
await c.dormir(4000);

const parte = async (nombre, pasos) => {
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
  await c.clic('Contexto');
  await c.dormir(1500);
  await proyecto('Marea');
  await c.dormir(3000);
  await proyecto('Faro');
  await c.dormir(2500);
});

await parte('sesion', async () => {
  await c.dormir(500);
  await c.clic('Nueva sesión');
  await c.hasta(`[...document.querySelectorAll('.xterm')].some((x) => x.offsetParent)`);
  await c.dormir(2000);
  for (const letra of 'guarda un umbral de viento para cada puerto') {
    await c.teclear(letra);
    await c.dormir(35);
  }
  await c.tecla('Enter', 'Enter', 13, { text: '\r' });
  await c.dormir(11000);
});
if (c.consola.length) console.log(c.consola.join('\n'));
process.exit(0);
