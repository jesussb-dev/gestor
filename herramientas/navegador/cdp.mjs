// Cliente mínimo del protocolo de depuración de Chrome para las comprobaciones sin ventana.
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

export async function conectar(puerto, url) {
  let objetivo;
  for (let i = 0; i < 50; i += 1) {
    try {
      const lista = await (await fetch(`http://127.0.0.1:${puerto}/json`)).json();
      objetivo = lista.find((t) => t.type === 'page');
      if (objetivo) break;
    } catch { /* aún no ha arrancado */ }
    await new Promise((r) => setTimeout(r, 200));
  }
  if (!objetivo) throw new Error('Chrome no responde');
  const ws = new WebSocket(objetivo.webSocketDebuggerUrl);
  await new Promise((resolver, rechazar) => { ws.onopen = resolver; ws.onerror = rechazar; });
  let numero = 0;
  const pendientes = new Map();
  const consola = [];
  let alLlegarUnCuadro = null;
  ws.onmessage = (mensaje) => {
    const datos = JSON.parse(mensaje.data);
    if (datos.method === 'Page.screencastFrame') { alLlegarUnCuadro?.(datos.params); return; }
    if (datos.id && pendientes.has(datos.id)) {
      const { resolver, rechazar } = pendientes.get(datos.id);
      pendientes.delete(datos.id);
      if (datos.error) rechazar(new Error(JSON.stringify(datos.error)));
      else resolver(datos.result);
    } else if (datos.method === 'Runtime.consoleAPICalled') {
      consola.push(`[${datos.params.type}] ${datos.params.args.map((a) => a.value ?? a.description ?? '').join(' ')}`);
    } else if (datos.method === 'Runtime.exceptionThrown') {
      consola.push(`[excepción] ${datos.params.exceptionDetails.text} ${datos.params.exceptionDetails.exception?.description ?? ''}`);
    } else if (datos.method === 'Log.entryAdded') {
      consola.push(`[${datos.params.entry.level}/${datos.params.entry.source}] ${datos.params.entry.text} ${datos.params.entry.url ?? ''}`);
    }
  };
  const enviar = (method, params = {}) => new Promise((resolver, rechazar) => {
    numero += 1;
    pendientes.set(numero, { resolver, rechazar });
    ws.send(JSON.stringify({ id: numero, method, params }));
  });
  await enviar('Runtime.enable');
  await enviar('Log.enable');
  await enviar('Page.enable');
  await enviar('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });

  const evaluar = async (expresion) => {
    const r = await enviar('Runtime.evaluate', { expression: expresion, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(`${r.exceptionDetails.text} ${r.exceptionDetails.exception?.description ?? ''}`);
    return r.result.value;
  };
  const dormir = (ms) => new Promise((r) => setTimeout(r, ms));
  const hasta = async (expresion, plazo = 15000, que = expresion) => {
    const fin = Date.now() + plazo;
    for (;;) {
      const valor = await evaluar(expresion);
      if (valor) return valor;
      if (Date.now() > fin) throw new Error(`No se cumplió a tiempo: ${que}`);
      await dormir(150);
    }
  };
  const captura = async (ruta) => {
    const r = await enviar('Page.captureScreenshot', { format: 'png' });
    writeFileSync(ruta, Buffer.from(r.data, 'base64'));
  };
  const tamano = (ancho, alto) => enviar('Emulation.setDeviceMetricsOverride', { width: ancho, height: alto, deviceScaleFactor: 1, mobile: false });
  const teclear = (texto) => enviar('Input.insertText', { text: texto });
  const tecla = async (key, code, keyCode, extra = {}) => {
    const base = { key, code, windowsVirtualKeyCode: keyCode, nativeVirtualKeyCode: keyCode, ...extra };
    await enviar('Input.dispatchKeyEvent', { type: 'rawKeyDown', ...base });
    if (extra.text) await enviar('Input.dispatchKeyEvent', { type: 'char', ...base });
    await enviar('Input.dispatchKeyEvent', { type: 'keyUp', ...base });
  };
  const clic = async (selectorOTexto) => {
    const hecho = await evaluar(`(() => {
      const q = ${JSON.stringify(selectorOTexto)};
      let nodo = null;
      try { nodo = document.querySelector(q); } catch { nodo = null; }
      if (!nodo) nodo = [...document.querySelectorAll('button, a')].find((b) => b.offsetParent !== null && b.textContent.trim() === q);
      if (!nodo) return false;
      nodo.click();
      return true;
    })()`);
    if (!hecho) throw new Error(`No hay nada que pulsar: ${selectorOTexto}`);
  };
  // Ir a una dirección. Si la página ya estaba en ese sitio con otra llave (un ManAgents anterior),
  // cambiar solo la llave no la recarga: se sale antes a una página en blanco.
  const ir = async (direccion) => {
    await enviar('Page.navigate', { url: 'about:blank' });
    await evaluar('1');
    await enviar('Page.navigate', { url: direccion });
  };
  // Vídeo de lo que ocurre en la página: `GRABAR=<ruta>.webm node falso-1-abrir.mjs <carpeta>` o `grabar(ruta)`.
  // Chrome solo manda un cuadro cuando la página cambia; cada uno dura hasta el siguiente.
  let parar = null;
  const grabar = async (ruta) => {
    const carpeta = mkdtempSync(join(tmpdir(), 'grabacion-'));
    const cuadros = [];
    alLlegarUnCuadro = (cuadro) => {
      const fichero = join(carpeta, `${String(cuadros.length).padStart(6, '0')}.jpg`);
      writeFileSync(fichero, Buffer.from(cuadro.data, 'base64'));
      cuadros.push({ fichero, t: cuadro.metadata.timestamp });
      ws.send(JSON.stringify({ id: ++numero, method: 'Page.screencastFrameAck', params: { sessionId: cuadro.sessionId } }));
    };
    await enviar('Page.startScreencast', { format: 'jpeg', quality: 80, everyNthFrame: 1 });
    parar = () => {
      alLlegarUnCuadro = null;
      parar = null;
      ws.send(JSON.stringify({ id: ++numero, method: 'Page.stopScreencast' })); // para poder grabar otro después
      if (cuadros.length < 2) { rmSync(carpeta, { recursive: true, force: true }); return null; }
      const lista = cuadros.map((c, i) => `file '${c.fichero}'\nduration ${Math.max(0.02, (cuadros[i + 1]?.t ?? c.t + 1) - c.t).toFixed(3)}`);
      lista.push(`file '${cuadros.at(-1).fichero}'`);
      writeFileSync(join(carpeta, 'lista.txt'), lista.join('\n'));
      // `fps` va el último: suelta de golpe todas las copias de un cuadro largo, y si `pad` o el paso a yuv420p van
      // detrás, cada copia lleva su propio búfer. Un cuadro de 102 s eran 2500 copias y 4,7 GB, y el sistema mataba a
      // `ffmpeg` (2026-12-21); así comparten búfer. Los ajustes de tiempo real de VP9 tardan 11 s donde los de por
      // defecto tardan 291 (3,6 min de vídeo).
      const vp9 = ['-b:v', '0', '-crf', '38', '-deadline', 'realtime', '-cpu-used', '8', '-row-mt', '1'];
      const salida = spawnSync('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', join(carpeta, 'lista.txt'),
        '-vf', 'pad=ceil(iw/2)*2:ceil(ih/2)*2,format=yuv420p,fps=25', '-c:v', ruta.endsWith('.mp4') ? 'libx264' : 'libvpx-vp9', ...(ruta.endsWith('.mp4') ? [] : vp9), ruta]);
      if (salida.status !== 0) {
        // Los cuadros se quedan: con su lista.txt se puede volver a sacar el vídeo a mano.
        throw new Error(`ffmpeg falló (código ${salida.status}, señal ${salida.signal}${salida.error ? `, ${salida.error.message}` : ''}): ${salida.stderr}. Los cuadros siguen en ${carpeta}`);
      }
      rmSync(carpeta, { recursive: true, force: true });
      return ruta;
    };
  };
  // El vídeo se cierra al salir el guion, termine bien o mal: así queda también el de una prueba que falla.
  process.on('exit', () => { const hecho = parar?.(); if (hecho) console.log(`· vídeo: ${hecho}`); });
  if (process.env.GRABAR) await grabar(process.env.GRABAR);
  if (url) await ir(url);
  return { grabar, parar: () => parar?.(), enviar, evaluar, hasta, captura, tamano, teclear, tecla, clic, dormir, ir, consola, cerrar: () => ws.close() };
}

// Lo que pinta la terminal que está a la vista, leyendo las filas de xterm (capa de accesibilidad no hace falta).
export const TEXTO_TERMINAL = `(() => {
  const nodo = [...document.querySelectorAll('.xterm')].find((x) => x.offsetParent !== null);
  if (!nodo) return '';
  const filas = nodo.querySelector('.xterm-rows');
  return filas ? filas.innerText : '';
})()`;

// Escucha el flujo de las terminales desde fuera del navegador: lo que cada terminal ha pintado.
export function escucharFlujo(puerto, token) {
  const salidas = new Map(); // id → texto
  const terminales = new Map(); // id → descripción
  const sucesos = [];
  const control = new AbortController();
  (async () => {
    const respuesta = await fetch(`http://127.0.0.1:${puerto}/api/terminales/flujo`, { headers: { 'X-ManAgents-Token': token }, signal: control.signal });
    const lector = respuesta.body.getReader();
    const descodificador = new TextDecoder();
    const textos = new Map();
    let resto = '';
    for (;;) {
      const { value, done } = await lector.read();
      if (done) break;
      resto += descodificador.decode(value, { stream: true });
      let salto = resto.indexOf('\n');
      while (salto >= 0) {
        const linea = resto.slice(0, salto);
        resto = resto.slice(salto + 1);
        salto = resto.indexOf('\n');
        if (!linea) continue;
        const suceso = JSON.parse(linea);
        sucesos.push(suceso.t === 'salida' ? { t: 'salida', id: suceso.id } : suceso);
        if (suceso.t === 'alta') terminales.set(suceso.terminal.id, suceso.terminal);
        if (suceso.t === 'fin' && terminales.has(suceso.id)) Object.assign(terminales.get(suceso.id), { viva: false, codigo: suceso.codigo });
        if (suceso.t === 'baja') terminales.delete(suceso.id);
        if (suceso.t === 'salida') {
          if (!textos.has(suceso.id)) textos.set(suceso.id, new TextDecoder());
          salidas.set(suceso.id, (salidas.get(suceso.id) || '') + textos.get(suceso.id).decode(Buffer.from(suceso.d, 'base64'), { stream: true }));
        }
      }
    }
  })().catch(() => {});
  const texto = (id) => (id ? salidas.get(id) || '' : [...salidas.values()].join('\n'));
  const hasta = async (prueba, plazo = 20000, que = String(prueba)) => {
    const fin = Date.now() + plazo;
    for (;;) {
      const valor = prueba();
      if (valor) return valor;
      if (Date.now() > fin) throw new Error(`El flujo no llegó a tiempo: ${que}`);
      await new Promise((r) => setTimeout(r, 100));
    }
  };
  return { salidas, terminales, sucesos, texto, hasta, cerrar: () => control.abort() };
}

// La foto de las terminales abiertas: una conexión corta al flujo hasta `al_dia`.
export async function fotoDeTerminales(puerto, token) {
  const flujo = escucharFlujo(puerto, token);
  await flujo.hasta(() => flujo.sucesos.some((s) => s.t === 'al_dia'), 5000, 'al_dia');
  const lista = [...flujo.terminales.values()];
  flujo.cerrar();
  return lista;
}
