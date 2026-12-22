import { existsSync, readFileSync } from 'node:fs';
import { basename, dirname } from 'node:path';
import { conectar } from './cdp.mjs';

// Borrar un proyecto con sus dos confirmaciones, con la demostración (su papelera es también la suya):
//   managents --demo --no-abrir > <carpeta>/demo.log
// Vale en los dos idiomas. Uso: [PUERTO_CHROME=9333] node borrar-proyecto.mjs <carpeta>
const P = process.argv[2];
if (!P) throw new Error('Falta la carpeta de trabajo (ver LEEME.md)');
const direccion = readFileSync(`${P}/demo.log`, 'utf8').match(/http:\/\/\S+/)[0].replace('/#', '/?escena=no#');
const comprobar = (cierto, que) => {
  if (!cierto) throw new Error(`No se cumple: ${que}`);
  console.log(`· ✓ ${que}`);
};
const c = await conectar(Number(process.env.PUERTO_CHROME || 9333));
const VENTANA = 'dialog[open]';
const NOMBRE = 'Marea';
const hay = (selector) => c.evaluar(`!!document.querySelector(${JSON.stringify(selector)})`);
const titulo = () => c.evaluar(`document.querySelector('h1')?.textContent`);
const enLaBarra = () => c.evaluar(`[...document.querySelectorAll('#proyectos button')].some((b) => b.innerText.includes('${NOMBRE}'))`);
const escribir = (texto) => c.evaluar(`(() => { const n = document.querySelector('${VENTANA} [name=confirmacion]'); n.value = ${JSON.stringify(texto)}; n.dispatchEvent(new Event('input')); })()`);
const apagado = () => c.evaluar(`document.querySelector('${VENTANA} button[type=submit]').disabled`);
const abrir = async () => {
  await c.clic('[data-foco="borrar-proyecto"]');
  await c.hasta(`!!document.querySelector('${VENTANA}')`, 15000, 'la ventana de borrar');
};
const ir = async (nombre) => {
  await c.evaluar(`[...document.querySelectorAll('#proyectos button')].find((b) => b.innerText.includes('${nombre}')).click()`);
  await c.hasta(`document.querySelector('h1')?.textContent === '${nombre}'`, 10000, `${nombre} elegido`);
};

await c.tamano(1280, 850);
await c.ir(direccion);
await c.hasta(`!!document.querySelector('[data-foco="borrar-proyecto"]')`, 15000, 'el botón de borrar');
await c.dormir(800);

// Con una sesión abierta dice por qué no y no deja seguir
await ir(NOMBRE);
const token = new URL(direccion).hash.slice(1).replace(/^.*=/, '');
const pedir = (ruta, cuerpo) => c.evaluar(`fetch('${ruta}', { method: 'POST', headers: { 'X-ManAgents-Token': ${JSON.stringify(token)}, 'Content-Type': 'application/json' }, body: ${JSON.stringify(JSON.stringify(cuerpo))} }).then((r) => r.json())`);
const { terminal } = await pedir('/api/sesion', { proyecto: NOMBRE });
comprobar(terminal?.id, 'hay una sesión abierta');
await abrir();
comprobar(!(await hay('[data-foco="seguir-baja"]')), 'con una sesión abierta no se puede seguir');
await c.captura(`${P}/1-impedido.png`);
await c.clic('[data-foco="cancelar-baja"]');
await pedir('/api/terminal', { id: terminal.id, accion: 'cerrar' });

// Primera confirmación
await abrir();
const [carpeta, notas] = await c.evaluar(`[...document.querySelectorAll('${VENTANA} li code')].map((n) => n.textContent)`);
comprobar(basename(carpeta) === NOMBRE && existsSync(notas), 'dice qué carpeta y qué notas');
comprobar(await c.evaluar(`document.activeElement.dataset.foco === 'cancelar-baja'`), 'Intro cancela: el foco está en «Cancelar»');
await c.captura(`${P}/2-primera.png`);
await c.clic('[data-foco="cancelar-baja"]');
comprobar(!(await hay(VENTANA)) && existsSync(carpeta), 'cancelar no borra nada');

// Segunda: el nombre
await abrir();
await c.clic('[data-foco="seguir-baja"]');
comprobar(await c.evaluar(`document.activeElement.name === 'confirmacion'`), 'se puede escribir el nombre sin pulsar nada');
comprobar(await apagado(), 'sin nombre, el botón está apagado');
await escribir('marea');
comprobar(await apagado(), 'con otro nombre, también');
await escribir(NOMBRE);
comprobar(!(await apagado()), 'con el nombre exacto se enciende');
await c.captura(`${P}/3-segunda.png`);
await c.clic(`${VENTANA} button[type=submit]`);
await c.hasta(`!document.querySelector('${VENTANA}') && document.querySelector('h1')?.textContent !== '${NOMBRE}'`, 10000, 'otro proyecto elegido');
await c.dormir(500);
comprobar(!(await enLaBarra()) && (await titulo()), `ya no está en la barra; se ve ${await titulo()}`);
const papelera = `${dirname(dirname(carpeta))}/papelera`;
comprobar(!existsSync(carpeta) && !existsSync(notas), 'ni su carpeta ni sus notas siguen en su sitio');
comprobar(existsSync(`${papelera}/files/${NOMBRE}`) && existsSync(`${papelera}/info/${NOMBRE}.2.trashinfo`), 'están en la papelera de la demostración');
await c.captura(`${P}/4-borrado.png`);

// Hasta quedarse sin ninguno
while (await hay('[data-foco="borrar-proyecto"]')) {
  const cual = await titulo();
  await abrir();
  await c.clic('[data-foco="seguir-baja"]');
  await escribir(cual);
  await c.clic(`${VENTANA} button[type=submit]`);
  await c.hasta(`document.querySelector('h1')?.textContent !== ${JSON.stringify(cual)}`, 10000, `${cual} borrado`);
  await c.dormir(500);
}
comprobar(await hay('main [data-foco="proyecto-nuevo"]'), 'sin proyectos, ofrece crear el primero');
await c.captura(`${P}/5-ninguno.png`);
process.exit(0);
