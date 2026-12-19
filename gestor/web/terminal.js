// Envoltorio de xterm.js para el panel: los colores y la letra de la cabina, el ajuste al hueco,
// el pintado por WebGL y copiar la selección. No sabe nada del servidor: lo que se teclea y los
// cambios de tamaño salen por las dos funciones que recibe.

import { Terminal } from '/vendor/xterm/xterm.js';
import { FitAddon } from '/vendor/xterm/addon-fit.js';
import { WebglAddon } from '/vendor/xterm/addon-webgl.js';

export const TEMA = {
  background: '#030511', foreground: '#dfe4fb', cursor: '#f2c14e', cursorAccent: '#030511',
  selectionBackground: 'rgba(168, 184, 255, 0.3)',
  scrollbarSliderBackground: 'rgba(168, 184, 255, 0.18)',
  scrollbarSliderHoverBackground: 'rgba(168, 184, 255, 0.32)',
  scrollbarSliderActiveBackground: 'rgba(242, 193, 78, 0.45)',
  black: '#0b1026', red: '#ff6b4a', green: '#5cc8b8', yellow: '#f2c14e',
  blue: '#a9c4ff', magenta: '#9b8cff', cyan: '#7fd6e8', white: '#b6bfe0',
  brightBlack: '#7f8ab2', brightRed: '#ff8f75', brightGreen: '#8fe0d3', brightYellow: '#ffd873',
  brightBlue: '#c4d6ff', brightMagenta: '#bbb0ff', brightCyan: '#a8e6f2', brightWhite: '#eef1ff',
};

const OPCIONES = {
  fontFamily: '"JetBrains Mono", "JetBrainsMono Nerd Font", "Noto Sans Mono", Hack, monospace',
  fontSize: 13,
  lineHeight: 1.15,
  cursorBlink: true,
  scrollback: 10000,
  theme: TEMA,
};

// Para descartar a la GPU como causa de un pintado raro: `?sinwebgl=1` en la dirección lo apaga
// (y se recuerda en este navegador), `?sinwebgl=0` lo vuelve a encender. Aplica a las terminales
// que se muestran a partir de ahí.
function sinWebgl() {
  try {
    const pedido = new URLSearchParams(location.search).get('sinwebgl');
    if (pedido === '1') localStorage.setItem('gestor.sinwebgl', '1');
    else if (pedido === '0') localStorage.removeItem('gestor.sinwebgl');
    return localStorage.getItem('gestor.sinwebgl') === '1';
  } catch {
    return false;
  }
}

// filas, columnas: el tamaño que tiene la sesión en el servidor. Lo ya pintado se repinta con
//   ese mismo tamaño, o las líneas no caerían donde cayeron.
// alTeclear(texto): lo que la persona escribe o pega, tal como debe llegar a la sesión.
// alCambiarTamano(filas, columnas): el hueco pide otro tamaño que el que tiene la sesión.
export function crearTerminal({ filas, columnas, alTeclear, alCambiarTamano }) {
  const nodo = document.createElement('div');
  nodo.className = 'size-full min-h-0 overflow-hidden';

  const terminal = new Terminal({ ...OPCIONES, rows: filas, cols: columnas });
  const ajuste = new FitAddon();
  terminal.loadAddon(ajuste);
  // Para diagnosticar un pintado raro desde la consola del navegador (ver `docs/`): `__terminales`
  // lista las terminales abiertas; no lo usa nada del panel.
  (window.__terminales ||= []).push(terminal);

  let abierta = false;
  let webgl = null;
  let vigia = null;
  let cuadro = 0;
  let avisado = `${filas}x${columnas}`; // el tamaño que se sabe que tiene la sesión

  function avisarTamano() {
    const tamano = `${terminal.rows}x${terminal.cols}`;
    if (tamano === avisado) return;
    avisado = tamano;
    alCambiarTamano(terminal.rows, terminal.cols);
  }

  function ajustar() {
    if (cuadro) return;
    cuadro = requestAnimationFrame(() => {
      cuadro = 0;
      if (!nodo.isConnected || nodo.clientWidth === 0 || nodo.clientHeight === 0) return;
      ajuste.fit();
      avisarTamano();
    });
  }

  function soltarWebgl() {
    if (!webgl) return;
    const pintor = webgl;
    webgl = null;
    try { pintor.dispose(); } catch { /* ya estaba suelto */ }
  }

  // Con WebGL la terminal pinta mucho más deprisa. Si no lo hay, o si el contexto se pierde,
  // xterm sigue con su pintado normal.
  function cargarWebgl() {
    if (webgl || sinWebgl()) return;
    try {
      const pintor = new WebglAddon();
      pintor.onContextLoss(soltarWebgl);
      terminal.loadAddon(pintor);
      webgl = pintor;
    } catch {
      webgl = null;
    }
  }

  terminal.onData((texto) => alTeclear(texto));
  terminal.onResize(() => { if (abierta) avisarTamano(); });

  // Ctrl+Mayús+C copia la selección y no llega a la sesión. Pegar lo hace el navegador.
  terminal.attachCustomKeyEventHandler((evento) => {
    if (!(evento.ctrlKey && evento.shiftKey && evento.code === 'KeyC')) return true;
    if (evento.type === 'keydown') {
      evento.preventDefault();
      const seleccion = terminal.getSelection();
      if (seleccion) navigator.clipboard?.writeText(seleccion).catch(() => {});
    }
    return false;
  });

  function mostrar() {
    if (!abierta) {
      terminal.open(nodo);
      abierta = true;
    }
    cargarWebgl();
    if (!vigia) {
      vigia = new ResizeObserver(ajustar);
      vigia.observe(nodo);
    }
    ajustar();
  }

  // Solo la terminal que está a la vista gasta un contexto WebGL y vigila su tamaño.
  function ocultar() {
    soltarWebgl();
    vigia?.disconnect();
    vigia = null;
    if (cuadro) cancelAnimationFrame(cuadro);
    cuadro = 0;
  }

  return {
    nodo,
    // Vale antes de `mostrar`: xterm guarda lo escrito y lo pinta al abrirse.
    escribir(bytes) { terminal.write(bytes); },
    // Borra lo pintado y se pone al tamaño que tiene ahora la sesión: lo siguiente que llega es
    // su salida guardada. Si el hueco pide otro tamaño, el próximo ajuste lo avisa.
    reiniciar(filasAhora, columnasAhora) {
      terminal.reset();
      avisado = `${filasAhora}x${columnasAhora}`;
      terminal.resize(columnasAhora, filasAhora);
      if (vigia) ajustar();
    },
    mostrar,
    ocultar,
    enfocar() { terminal.focus(); },
    destruir() {
      ocultar();
      terminal.dispose();
      nodo.remove();
    },
  };
}
