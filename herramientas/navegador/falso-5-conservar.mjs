import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { conectar } from './cdp.mjs';

// Conservar el informe de un agente, abrir los guardados con su registro y borrar una conversación
// y el agente. Con el `claude` de mentira y su agente de mentira (ya acabado), sin gastar nada:
//   AGENTE_DE_MENTIRA=1 RUTA_DEL_PROYECTO=<repo de juguete> python3 lanzar.py falso 8791 <carpeta>/datos-falso \
//     > <carpeta>/managents-falso.log
// Uso: node falso-5-conservar.mjs <carpeta>
const P = process.argv[2];
if (!P) throw new Error('Falta la carpeta de trabajo (ver LEEME.md)');
const PUERTO = 8791;
const DATOS = `${P}/datos-falso`;
const SALIDA = process.env.CAPTURAS || P;
const token = readFileSync(`${P}/managents-falso.log`, 'utf8').match(/#t=([\w-]+)/)[1];
const paso = (texto) => console.log(`· ${texto}`);
const TEXTO = (selector) => `(document.querySelector(${JSON.stringify(selector)})?.innerText || '').replace(/\\s*\\n\\s*/g, ' | ')`;
const AGENTES = '[aria-label="Agentes"]';
const SESIONES = '[aria-label="Sesiones"]';
const VENTANA = 'dialog[open]';
const aviso = `document.getElementById('aviso').hidden ? '' : document.getElementById('aviso').textContent`;
const enLaBoveda = () => {
  const carpeta = `${DATOS}/Boveda/Proyectos/ManAgents/Informes`;
  return existsSync(carpeta) ? readdirSync(carpeta).sort() : [];
};
const comprobar = (cierto, que) => {
  if (!cierto) throw new Error(`No se cumple: ${que}`);
  paso(`✓ ${que}`);
};

const c = await conectar(9333);
await c.tamano(1500, 950);
await c.ir(`http://127.0.0.1:${PUERTO}/?escena=no#t=${token}`);
await c.hasta(`document.querySelector('h1')?.textContent === 'ManAgents'`, 20000, 'cabina pintada');
await c.hasta(`${TEXTO(AGENTES)}.includes('Ha terminado')`, 15000, 'el agente de mentira');
await c.dormir(1500);
paso(`agentes: ${await c.evaluar(TEXTO(AGENTES))}`);
comprobar(!(await c.evaluar(`!!document.querySelector('[data-foco="informes-guardados"]')`)), 'sin informes guardados todavía no sale la entrada');
comprobar(enLaBoveda().length === 0, 'el informe del agente aún no está en la bóveda');
await c.captura(`${SALIDA}/c5-1-cabina.png`);

// 1. La tarea por revisar abre el borrador
await c.clic('Ver el informe');
await c.hasta(`document.querySelector('${VENTANA}')?.innerText.includes('Lo que mide ManAgents')`, 10000, 'borrador abierto');
await c.dormir(800);
const pie = await c.evaluar(`document.querySelector('${VENTANA} p').innerText`);
paso(`pie del borrador: ${pie}`);
comprobar(pie.includes('Sin conservar'), 'el borrador dice que aún no está conservado');
await c.captura(`${SALIDA}/c5-2-borrador.png`);
await c.evaluar(`document.querySelector('${VENTANA}').close()`);

// 2. Conservar
await c.clic('[data-foco="conservar-cb35fa6e"]');
await c.hasta(`${aviso}.includes('conservados en')`, 10000, 'aviso de conservado');
paso(`aviso: ${await c.evaluar(aviso)}`);
await c.hasta(`!!document.querySelector('[data-foco="informes-guardados"]')`, 10000, 'entrada «Informes guardados»');
await c.dormir(800);
paso(`agentes: ${await c.evaluar(TEXTO(AGENTES))}`);
comprobar((await c.evaluar(TEXTO(AGENTES))).includes('Conservado'), 'el agente sale «Conservado»');
paso(`en la bóveda: ${enLaBoveda().join(', ')}`);
comprobar(enLaBoveda().length === 2 && enLaBoveda().some((f) => f.endsWith('.registro.md')), 'informe y registro en Informes/');
comprobar((await c.evaluar(TEXTO('[data-foco="informes-guardados"]'))).includes('1'), '«Informes guardados» cuenta 1');
await c.captura(`${SALIDA}/c5-3-conservado.png`);

// 3. Los informes guardados: lista, informe, registro y vuelta
await c.clic('[data-foco="informes-guardados"]');
await c.hasta(`document.querySelector('${VENTANA}')?.innerText.includes('Conservado el')`, 10000, 'lista de guardados');
await c.dormir(800);
paso(`lista: ${await c.evaluar(TEXTO(VENTANA))}`);
await c.captura(`${SALIDA}/c5-4-lista.png`);
await c.clic(`${VENTANA} li button`);
await c.hasta(`document.querySelector('${VENTANA}')?.innerText.includes('Lo que mide ManAgents')`, 10000, 'informe guardado');
await c.dormir(800);
comprobar((await c.evaluar(`document.querySelector('${VENTANA} p').innerText`)).includes('Conservado en Informes/'), 'el informe dice dónde está conservado');
await c.captura(`${SALIDA}/c5-5-informe.png`);
// Por su `data-foco`: detrás de la ventana está el «Registro» del agente, que abre el de ahora.
await c.clic('[data-foco="nav-registro"]');
await c.hasta(`document.querySelector('${VENTANA} .registro')?.innerText.includes('Hecho: la cola tiene su prueba.')`, 10000, 'registro conservado');
await c.dormir(800);
comprobar((await c.evaluar(`document.getElementById('titulo-registro').textContent`)).startsWith('Registro · '), 'el título es el del registro conservado');
comprobar((await c.evaluar(`document.querySelector('${VENTANA} p').innerText`)).includes('tal como estaba al conservarlo'), 'el pie dice que es el de cuando se conservó');
comprobar(await c.evaluar(`!!document.querySelector('[data-foco="nav-informe"]')`), 'desde el registro se vuelve al informe');
paso(`registro: ${(await c.evaluar(`document.querySelector('${VENTANA} .registro').innerText`)).replace(/\n/g, ' ¦ ')}`);
await c.captura(`${SALIDA}/c5-6-registro.png`);
await c.clic('[data-foco="nav-guardados"]');
await c.hasta(`document.querySelector('${VENTANA}')?.innerText.includes('Conservado el')`, 10000, 'vuelta a la lista');
paso('✓ de vuelta en la lista');
await c.dormir(600);
await c.evaluar(`document.querySelector('${VENTANA}').close()`);

// 4. Borrar una conversación: cancelar y después borrar
const otra = '44444444-4444-4444-8444-444444444444';
const fichero = `${DATOS}/sesiones/${process.env.CARPETA_DE_SESIONES}/${otra}.jsonl`;
await c.clic(`[data-foco="pedir-borrar-${otra}"]`);
await c.hasta(`${TEXTO(SESIONES)}.includes('¿Borrar esta conversación?')`, 5000, 'confirmación');
await c.dormir(600);
await c.captura(`${SALIDA}/c5-7-confirmar.png`);
await c.clic('Cancelar');
await c.hasta(`!${TEXTO(SESIONES)}.includes('¿Borrar esta conversación?')`, 5000, 'cancelado');
comprobar((await c.evaluar(TEXTO(SESIONES))).includes('Conversación que se borra'), 'cancelar no borra nada');
await c.clic(`[data-foco="pedir-borrar-${otra}"]`);
await c.hasta(`!!document.querySelector('[data-foco="borrar-${otra}"]')`, 5000, 'confirmación otra vez');
await c.clic(`[data-foco="borrar-${otra}"]`);
await c.hasta(`${aviso}.includes('Conversación borrada')`, 10000, 'aviso de borrado');
await c.hasta(`!${TEXTO(SESIONES)}.includes('Conversación que se borra')`, 10000, 'fuera de la lista');
paso(`sesiones: ${await c.evaluar(TEXTO(SESIONES))}`);
if (process.env.CARPETA_DE_SESIONES) comprobar(!existsSync(fichero), 'su fichero ya no está');
await c.dormir(800);
await c.captura(`${SALIDA}/c5-8-borrada.png`);

// 5. Borrar el agente, ya conservado
await c.clic('[data-foco="pedir-borrar-cb35fa6e"]');
await c.hasta(`${TEXTO(AGENTES)}.includes('¿Borrar el agente?')`, 5000, 'confirmación del agente');
await c.dormir(600);
const pregunta = await c.evaluar(TEXTO(AGENTES));
paso(`pregunta: ${pregunta}`);
comprobar(pregunta.includes('siguen en Informes/'), 'avisa de que lo conservado se queda');
await c.captura(`${SALIDA}/c5-9-borrar-agente.png`);
await c.clic('[data-foco="borrar-cb35fa6e"]');
await c.hasta(`${aviso}.includes('Agente borrado')`, 10000, 'aviso de agente borrado');
await c.hasta(`document.querySelector('${AGENTES}').hidden`, 10000, 'sin agentes');
await c.dormir(800);
comprobar(await c.evaluar(`!!document.querySelector('[data-foco="informes-guardados"]')`), '«Informes guardados» sigue aunque no queden agentes');
comprobar(enLaBoveda().length === 2, 'lo conservado sigue en la bóveda');
await c.captura(`${SALIDA}/c5-10-sin-agente.png`);
paso(`errores de la consola: ${c.consola.filter((linea) => linea.startsWith('[error]')).join(' ¦ ') || 'ninguno'}`);
process.exit(0);
