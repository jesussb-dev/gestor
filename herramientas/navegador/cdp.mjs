// Cliente mínimo del protocolo de depuración de Chrome para las comprobaciones sin ventana.
import { writeFileSync } from 'node:fs';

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
  ws.onmessage = (mensaje) => {
    const datos = JSON.parse(mensaje.data);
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
  // Ir a una dirección. Si la página ya estaba en ese sitio con otra llave (un gestor anterior),
  // cambiar solo la llave no la recarga: se sale antes a una página en blanco.
  const ir = async (direccion) => {
    await enviar('Page.navigate', { url: 'about:blank' });
    await evaluar('1');
    await enviar('Page.navigate', { url: direccion });
  };
  if (url) await ir(url);
  return { enviar, evaluar, hasta, captura, tamano, teclear, tecla, clic, dormir, ir, consola, cerrar: () => ws.close() };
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
    const respuesta = await fetch(`http://127.0.0.1:${puerto}/api/terminales/flujo`, { headers: { 'X-Gestor-Token': token }, signal: control.signal });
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
