// Envoltorio de xterm.js para el panel: los colores y la letra de la cabina, el ajuste al hueco,
// el pintado por WebGL y copiar la selección. No sabe nada del servidor: lo que se teclea y los
// cambios de tamaño salen por las dos funciones que recibe.

import { Terminal } from '/vendor/xterm/xterm.js';
import { FitAddon } from '/vendor/xterm/addon-fit.js';
import { WebglAddon } from '/vendor/xterm/addon-webgl.js';
import { UnicodeGraphemesAddon } from '/vendor/xterm/addon-unicode-graphemes.js';

export const TEMA = {
  background: '#030511', foreground: '#eef1ff', cursor: '#f2c14e', cursorAccent: '#030511',
  selectionBackground: 'rgba(168, 184, 255, 0.3)',
  scrollbarSliderBackground: 'rgba(168, 184, 255, 0.18)',
  scrollbarSliderHoverBackground: 'rgba(168, 184, 255, 0.32)',
  scrollbarSliderActiveBackground: 'rgba(242, 193, 78, 0.45)',
  black: '#0b1026', red: '#ff6b4a', green: '#5cc8b8', yellow: '#f2c14e',
  blue: '#a9c4ff', magenta: '#9b8cff', cyan: '#7fd6e8', white: '#cdd4ee',
  brightBlack: '#a3adcf', brightRed: '#ff8f75', brightGreen: '#8fe0d3', brightYellow: '#ffd873',
  brightBlue: '#c4d6ff', brightMagenta: '#bbb0ff', brightCyan: '#a8e6f2', brightWhite: '#ffffff',
};

const OPCIONES = {
  fontFamily: '"JetBrains Mono", "JetBrainsMono Nerd Font", "Noto Sans Mono", Hack, monospace',
  fontSize: 15,
  fontWeight: 500,
  fontWeightBold: 800,
  lineHeight: 1.2,
  // Aclara lo que no llega a este contraste con su fondo (el mínimo AAA). Al texto atenuado, que es
  // con lo que Claude Code escribe sus avisos, xterm le pide la mitad: sigue viéndose más flojo.
  minimumContrastRatio: 7,
  cursorBlink: true,
  scrollback: 10000,
  allowProposedApi: true, // lo pide el complemento de anchos (`terminal.unicode`)
  theme: TEMA,
};

const ES_FIREFOX = /firefox/i.test(navigator.userAgent);

// WebGL en Firefox (159, Intel, Wayland) pinta la terminal con el rojo y el azul cambiados (la
// mascota de Claude Code sale azul) y parpadea con esos tonos hasta que se mueve la ventana; el
// pintado normal de xterm sale bien. Por eso en Firefox empieza apagado.
// `?sinwebgl=1` en la dirección lo apaga, `?sinwebgl=0` lo enciende, y se recuerda en este navegador.
// Aplica a las terminales que se muestran a partir de ahí.
function sinWebgl() {
  try {
    const pedido = new URLSearchParams(location.search).get('sinwebgl');
    if (pedido === '1' || pedido === '0') localStorage.setItem('managents.sinwebgl', pedido);
    const guardado = localStorage.getItem('managents.sinwebgl');
    if (guardado) return guardado === '1';
  } catch {
    // sin almacenamiento: se decide por el navegador
  }
  return ES_FIREFOX;
}

// Los caracteres de bloque (█ ▛ ▝ ▎…) dibujados como rectángulos cuando xterm pinta sin WebGL.
//
// Sin WebGL, xterm los escribe con la letra. La terminal rara vez empieza en un píxel entero y el
// bloque de la letra es algo más bajo que la celda: cada borde queda a medio píxel y entre celda y
// celda se ve el fondo (la mascota de Claude Code salía cuadriculada). El navegador sí lleva a
// píxeles enteros los bordes de un fondo, así que ahí no quedan juntas.

// De cada carácter, sus rectángulos en octavos de celda: [izquierda, arriba, derecha, abajo].
const FORMAS = {
  '█': [[0, 0, 8, 8]],
  '▀': [[0, 0, 8, 4]], '▔': [[0, 0, 8, 1]], '▐': [[4, 0, 8, 8]], '▕': [[7, 0, 8, 8]],
  '▖': [[0, 4, 4, 8]], '▗': [[4, 4, 8, 8]], '▘': [[0, 0, 4, 4]], '▝': [[4, 0, 8, 4]],
  '▙': [[0, 0, 4, 8], [4, 4, 8, 8]], '▟': [[4, 0, 8, 8], [0, 4, 4, 8]],
  '▛': [[0, 0, 8, 4], [0, 4, 4, 8]], '▜': [[0, 0, 8, 4], [4, 4, 8, 8]],
  '▚': [[0, 0, 4, 4], [4, 4, 8, 8]], '▞': [[4, 0, 8, 4], [0, 4, 4, 8]],
};
[...'▁▂▃▄▅▆▇'].forEach((c, i) => { FORMAS[c] = [[0, 7 - i, 8, 8]]; });
[...'▏▎▍▌▋▊▉'].forEach((c, i) => { FORMAS[c] = [[0, 0, i + 1, 8]]; });

const BLOQUES = `[${Object.keys(FORMAS).join('')}]`;
const HAY_BLOQUES = new RegExp(BLOQUES);
const TROZOS = new RegExp(`${BLOQUES}+|[^${BLOQUES.slice(1)}+`, 'g');

// El color que pidió el programa. El del tramo puede no serlo: xterm no aplica el contraste mínimo a
// los bloques, pero decide por el primer carácter, y si es un espacio los aclara con él (las patas
// de la mascota salían de otro tono que el cuerpo).
function colorPedido(celda) {
  if (!celda || !celda.isFgRGB() || celda.isInverse() || celda.isDim()) return '';
  return `#${celda.getFgColor().toString(16).padStart(6, '0')}`;
}

function dibujar(tramo, linea, izquierda, ancho, alto) {
  const caja = tramo.getBoundingClientRect();
  const celda = linea?.getCell(Math.round((caja.left - izquierda) / ancho));
  const color = colorPedido(celda) || getComputedStyle(tramo).color;
  const capas = [...tramo.textContent].flatMap((c, i) => FORMAS[c].map(([x0, y0, x1, y1]) =>
    `linear-gradient(${color}, ${color}) ${(i + x0 / 8) * ancho}px ${(y0 / 8) * alto}px`
    + ` / ${((x1 - x0) / 8) * ancho}px ${((y1 - y0) / 8) * alto}px no-repeat`));
  const fondo = getComputedStyle(tramo).backgroundColor;
  tramo.style.background = capas.join(', ');
  tramo.style.backgroundColor = fondo;
  tramo.style.color = 'transparent';
}

function repasarFila(terminal, fila) {
  if (!fila.isConnected || !HAY_BLOQUES.test(fila.textContent)) return;
  const tramos = [];
  for (const tramo of [...fila.children]) {
    if (!HAY_BLOQUES.test(tramo.textContent)) continue;
    const trozos = tramo.textContent.match(TROZOS).map((texto) => {
      const trozo = tramo.cloneNode(false);
      trozo.textContent = texto;
      if (HAY_BLOQUES.test(texto)) tramos.push(trozo);
      return trozo;
    });
    tramo.replaceWith(...trozos);
  }
  const caja = fila.getBoundingClientRect();
  const ancho = caja.width / terminal.cols;
  const { active } = terminal.buffer;
  const linea = active.getLine(active.viewportY + [...fila.parentNode.children].indexOf(fila));
  for (const tramo of tramos) dibujar(tramo, linea, caja.left, ancho, caja.height);
}

// Repasa cada fila que xterm repinta, antes de que se vea. Devuelve con qué dejar de hacerlo.
// Mira el DOM y no `onRender`, que no avisa al repintar por una selección.
function dibujarBloques(terminal) {
  const filas = terminal.element?.querySelector('.xterm-rows');
  if (!filas) return () => {};
  const vigia = new MutationObserver((cambios) => {
    for (const fila of new Set(cambios.map((c) => c.target))) {
      if (fila.parentNode === filas) repasarFila(terminal, fila);
    }
    vigia.takeRecords(); // los cambios de aquí mismo
  });
  vigia.observe(filas, { childList: true, subtree: true });
  return () => vigia.disconnect();
}

// Lo último que midió el hueco (`filas,columnas`), también entre recargas: el panel lo manda en sus
// peticiones para que la sesión que se abra nazca ya con ese tamaño y no se ajuste a mitad de
// su primera pantalla.
const CLAVE_TAMANO = 'managents.tamano';

export function tamanoDelHueco() {
  try { return localStorage.getItem(CLAVE_TAMANO) || ''; } catch { return ''; }
}

function recordarTamano(filas, columnas) {
  try { localStorage.setItem(CLAVE_TAMANO, `${filas},${columnas}`); } catch { /* sin almacenamiento */ }
}

// filas, columnas: el tamaño que tiene la sesión en el servidor. Lo ya pintado se repinta con
//   ese mismo tamaño, o las líneas no caerían donde cayeron.
// alTeclear(texto): lo que la persona escribe o pega, tal como debe llegar a la sesión.
// alCambiarTamano(filas, columnas): el hueco pide otro tamaño que el que tiene la sesión.
export function crearTerminal({ filas, columnas, alTeclear, alCambiarTamano }) {
  const nodo = document.createElement('div');
  nodo.className = 'size-full min-h-0 overflow-hidden';

  // Sin WebGL, si las líneas no se tocan, los dibujos hechos con bloques (la mascota de Claude Code) salen a
  // franjas. Las juntas entre celdas las quita `dibujarBloques`.
  const lineHeight = sinWebgl() ? 1 : OPCIONES.lineHeight;
  const terminal = new Terminal({ ...OPCIONES, lineHeight, rows: filas, cols: columnas });
  const ajuste = new FitAddon();
  terminal.loadAddon(ajuste);
  // Los anchos de xterm son de Unicode 6: a un emoji le da una columna y Claude Code cuenta dos. Al repintar
  // solo lo que cambia, el resto de la línea caía descolocado y quedaban letras de más.
  terminal.loadAddon(new UnicodeGraphemesAddon());
  // Para diagnosticar un pintado raro desde la consola del navegador (ver `docs/`): `__terminales`
  // lista las terminales abiertas; no lo usa nada del panel.
  (window.__terminales ||= []).push(terminal);

  let abierta = false;
  let webgl = null;
  let dejarBloques = null;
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
      recordarTamano(terminal.rows, terminal.cols);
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

  // Tildes en Firefox. Las teclas de una composición (´ y luego la letra) llegan con su código de siempre y no
  // con el 229 que espera xterm, que las tomaba por sueltas: «á» se escribía « aá». Aquí no pasan, y su
  // resultado, que llega después en un `input` tras una tecla 229, se manda tal cual. Se vacía el campo para
  // que xterm, que también lo mira al acabar la composición, no lo mande otra vez.
  let compuesta = false;
  function alComponer(evento) {
    if (!compuesta || evento.isComposing || evento.inputType !== 'insertText' || !evento.data) return;
    compuesta = false;
    terminal.textarea.value = '';
    terminal.input(evento.data);
  }

  // Ctrl+Mayús+C copia la selección y no llega a la sesión. Pegar lo hace el navegador.
  terminal.attachCustomKeyEventHandler((evento) => {
    if (ES_FIREFOX && evento.type === 'keydown') {
      compuesta = evento.keyCode === 229 && !evento.isComposing;
      if (compuesta || evento.isComposing || evento.key === 'Dead') return false;
    }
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
      if (ES_FIREFOX) terminal.textarea.addEventListener('input', alComponer);
      if (sinWebgl()) dejarBloques = dibujarBloques(terminal);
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
      dejarBloques?.();
      terminal.dispose();
      nodo.remove();
    },
  };
}
