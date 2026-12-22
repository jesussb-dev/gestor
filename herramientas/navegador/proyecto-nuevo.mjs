import { existsSync, readFileSync } from 'node:fs';
import { conectar } from './cdp.mjs';

// Crear un proyecto desde «+», con la demostración (no toca nada de nadie):
//   managents --demo --no-abrir > <carpeta>/demo.log
// Uso: [PUERTO_CHROME=9333] node proyecto-nuevo.mjs <carpeta>
const P = process.argv[2];
if (!P) throw new Error('Falta la carpeta de trabajo (ver LEEME.md)');
const direccion = readFileSync(`${P}/demo.log`, 'utf8').match(/http:\/\/\S+/)[0].replace('/#', '/?escena=no#');
const comprobar = (cierto, que) => {
  if (!cierto) throw new Error(`No se cumple: ${que}`);
  console.log(`· ✓ ${que}`);
};
const c = await conectar(Number(process.env.PUERTO_CHROME || 9333));
const VENTANA = 'dialog[open]';
const ver = (selector) => c.evaluar(`document.querySelector(${JSON.stringify(selector)})?.innerText || ''`);
const escribir = (campo, texto) => c.evaluar(`(() => { const n = document.querySelector('${VENTANA} [name=${campo}]'); n.value = ${JSON.stringify(texto)}; n.dispatchEvent(new Event('input')); })()`);
const crear = () => c.clic(`${VENTANA} button[type=submit]`);
const hayBarra = (nombre) => c.evaluar(`[...document.querySelectorAll('#proyectos button')].some((b) => b.innerText.includes('${nombre}'))`);
const abrir = async () => { await c.clic('[data-foco="proyecto-nuevo"]'); await c.hasta(`!!document.querySelector('${VENTANA}')`, 5000, 'ventana abierta'); };

await c.tamano(1280, 800);
await c.ir(direccion);
await c.hasta(`!!document.querySelector('[data-foco="proyecto-nuevo"]')`, 15000, 'el «+»');
await c.dormir(1200);

await abrir();
comprobar(await c.evaluar(`document.activeElement.name === 'nombre'`), 'se puede escribir el nombre sin pulsar nada');
comprobar(await c.evaluar(`document.querySelector('${VENTANA} [name=definir]').checked`), 'la entrevista sale marcada');
await crear();
comprobar(await c.evaluar(`!!document.querySelector('${VENTANA}')`), 'sin rellenar no se envía');

await escribir('nombre', 'faro');
await escribir('resumen', 'Avisa de la marea a los barcos');
await crear();
await c.hasta(`document.querySelector('${VENTANA} [role=alert]')?.innerText.includes('Ya hay')`, 5000, 'aviso de repetido');
comprobar((await c.evaluar(`document.querySelector('${VENTANA} [name=resumen]').value`)) !== '', 'con el nombre repetido avisa en la ventana y no borra lo escrito');
await c.captura(`${P}/1-repetido.png`);

// Sin la entrevista: queda elegido, con su tarea y su ficha
await escribir('nombre', 'Mareógrafo');
await escribir('tarea', 'Leer la tabla de mareas');
const ruta = (await ver(`${VENTANA} form p`)).replace('Se creará en ', '');
await c.captura(`${P}/2-ventana.png`);
await c.evaluar(`document.querySelector('${VENTANA} [name=definir]').click()`);
await crear();
await c.hasta(`document.querySelector('h1')?.textContent === 'Mareógrafo'`, 10000, 'el proyecto nuevo elegido');
await c.dormir(1000);
comprobar(!(await c.evaluar(`!!document.querySelector('${VENTANA}')`)), 'la ventana se cierra');
comprobar((await ver('main')).includes('Leer la tabla de mareas'), 'su primera tarea está en el panel');
comprobar(existsSync(`${ruta}/.git`) && existsSync(`${ruta}/README.md`), `la carpeta existe con git: ${ruta}`);
await c.captura(`${P}/3-creado.png`);

// Con la entrevista: además pasa a la sesión
await abrir();
comprobar((await c.evaluar(`document.querySelector('${VENTANA} [name=nombre]').value`)) === '', 'la ventana vuelve vacía');
await escribir('nombre', 'Bitácora del puerto');
await escribir('resumen', 'Apunta entradas y salidas');
await crear();
await c.hasta(`document.body.innerText.includes('Definir · Bitácora del puerto')`, 10000, 'la sesión de definirlo');
await c.dormir(1500);
await c.captura(`${P}/4-definir.png`);
comprobar(await hayBarra('Bitácora del puerto'), 'el segundo proyecto también está en la barra');
await c.clic('Cabina');
await c.dormir(800);

// En una ventana estrecha, el «+» sigue a la vista con la barra desplazada
await c.tamano(800, 800);
await c.dormir(500);
comprobar(await c.evaluar(`(() => { const b = document.querySelector('#proyectos [data-foco="proyecto-nuevo"]').getBoundingClientRect(); return b.left >= 0 && b.right <= innerWidth; })()`), 'el «+» no se sale en una ventana estrecha');
await c.captura(`${P}/5-estrecha.png`);
process.exit(0);
