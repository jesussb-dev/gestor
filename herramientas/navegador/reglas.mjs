import { execFileSync } from 'node:child_process';
import { chmodSync, existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname } from 'node:path';
import { conectar } from './cdp.mjs';

// La ventana «Reglas…»: mirar, un fallo al activar, activar y volver a mirar, con la demostración:
//   managents --demo --no-abrir > <carpeta>/demo.log
// Vale en los dos idiomas. Uso: [PUERTO_CHROME=9333] node reglas.mjs <carpeta>
const P = process.argv[2];
if (!P) throw new Error('Falta la carpeta de trabajo (ver LEEME.md)');
const direccion = readFileSync(`${P}/demo.log`, 'utf8').match(/http:\/\/\S+/)[0].replace('/#', '/?escena=no#');
const comprobar = (cierto, que) => {
  if (!cierto) throw new Error(`No se cumple: ${que}`);
  console.log(`· ✓ ${que}`);
};
const c = await conectar(Number(process.env.PUERTO_CHROME || 9333));
const VENTANA = 'dialog[open]';
const hay = (selector) => c.evaluar(`!!document.querySelector(${JSON.stringify(selector)})`);
const marcas = () => c.evaluar(`[...document.querySelectorAll('${VENTANA} li [role=img]')].map((n) => n.textContent).join('')`);
const abrir = async () => {
  await c.clic('[data-foco="reglas"]');
  await c.hasta(`!!document.querySelector('${VENTANA}')`, 15000, 'la ventana de las reglas');
};
const activar = async (que, condicion) => {
  await c.clic('[data-foco="activar-reglas"]');
  await c.hasta(`!!document.querySelector('${VENTANA} ${condicion}')`, 15000, que);
};

await c.tamano(1280, 850);
await c.ir(direccion);
await c.hasta(`!!document.querySelector('[data-foco="reglas"]')`, 15000, 'el botón de las reglas');
await c.dormir(800);
await c.evaluar(`document.querySelector('[data-foco="reglas"]').scrollIntoView()`);
await c.captura(`${P}/1-boton.png`);

// Un repo con una regla y un `claude` que dice su versión: primero, una que no sirve
const token = new URL(direccion).hash.slice(1).replace(/^.*=/, '');
const nombre = await c.evaluar(`document.querySelector('h1').textContent`);
const { carpeta, notas } = await c.evaluar(`fetch('/api/baja?nombre=' + encodeURIComponent(${JSON.stringify(nombre)}), { headers: { 'X-ManAgents-Token': ${JSON.stringify(token)} } }).then((r) => r.json())`);
const raiz = dirname(dirname(carpeta));
execFileSync('git', ['init', '-q', '-b', 'main', carpeta]);
const skill = `${dirname(dirname(notas))}/Agente/Skills/una`;
mkdirSync(skill, { recursive: true });
writeFileSync(`${skill}/reglas.json`, JSON.stringify({ lectura: ['*.sql'] }));
const version = (cual) => {
  writeFileSync(`${raiz}/claude-de-mentira`, `#!/bin/sh\necho '${cual} (Claude Code)'\n`);
  chmodSync(`${raiz}/claude-de-mentira`, 0o755);
};
const ajustes = `${carpeta}/.claude/settings.local.json`;

await abrir();
comprobar((await marcas()) === '✗✗✗–', 'dice que no hay nada puesto y que sin GitHub no se exige nada');
comprobar(await c.evaluar(`document.activeElement.dataset.foco === 'cerrar-reglas'`), 'el foco está en «Cerrar»');
comprobar(!existsSync(ajustes), 'mirar no pone nada');
comprobar(await c.evaluar(`new Set([...document.querySelectorAll('${VENTANA} li > div')].map((n) => n.getBoundingClientRect().left)).size === 1`), 'los nombres están alineados');
await c.captura(`${P}/2-sin-poner.png`);

version('2.1.200');
await activar('el motivo del fallo', '[role=alert]');
comprobar((await c.evaluar(`document.querySelector('${VENTANA} [role=alert]').textContent`)).includes('2.1.295'), 'si no se puede, dice por qué');
comprobar((await marcas()) === '✗✗✗–' && (await hay('[data-foco="activar-reglas"]')), 'sigue sin poner y se puede repetir');
await c.captura(`${P}/3-fallo.png`);

version('2.1.357');
await activar('lo que ha puesto', '[role=status]');
comprobar((await marcas()) === '✓✓✓–', 'quedan puestos los tres controles');
comprobar(existsSync(ajustes), 'y sus ajustes, en el proyecto');
comprobar(!(await hay('[data-foco="activar-reglas"]')), 'ya no ofrece activar');
comprobar(await c.evaluar(`document.querySelector('${VENTANA} code').textContent === 'managents reglas desactivar ${nombre}'`), 'para quitarlos da la orden de la terminal');
await c.captura(`${P}/4-puestos.png`);
await c.clic('[data-foco="cerrar-reglas"]');
comprobar(!(await hay(VENTANA)), '«Cerrar» la cierra');

// Lo que se pone o se quita fuera se ve al volver a abrir
execFileSync('git', ['-C', carpeta, 'config', '--local', '--remove-section', 'hook.managents']);
await abrir();
comprobar((await marcas()) === '✓✓✗–' && (await hay('[data-foco="activar-reglas"]')), 'si alguien quita el de git, se ve y se puede reponer');
await c.captura(`${P}/5-falta-git.png`);
await c.tamano(400, 800);
await c.dormir(300);
comprobar(await c.evaluar(`(() => { const n = document.querySelector('${VENTANA}'); return n.scrollWidth <= n.clientWidth && n.getBoundingClientRect().right <= innerWidth; })()`), 'cabe en 400 px');
await c.captura(`${P}/6-estrecha.png`);
process.exit(0);
