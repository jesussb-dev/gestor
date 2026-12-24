// Construcción de nodos y Markdown de la bóveda convertido a nodos de texto.
// Nada de lo que viene de las notas se interpreta como HTML.

export function h(etiqueta, atributos = {}, ...hijos) {
  const nodo = document.createElement(etiqueta);
  for (const [clave, valor] of Object.entries(atributos)) {
    if (valor == null || valor === false) continue;
    if (clave === 'clase') nodo.className = valor;
    else if (clave === 'on') for (const [suceso, funcion] of Object.entries(valor)) nodo.addEventListener(suceso, funcion);
    else nodo.setAttribute(clave, valor === true ? '' : valor);
  }
  for (const hijo of hijos.flat()) {
    if (hijo == null || hijo === false) continue;
    nodo.append(hijo instanceof Node ? hijo : document.createTextNode(String(hijo)));
  }
  return nodo;
}

const SVG = 'http://www.w3.org/2000/svg';

// Nodo SVG. Los atributos son de presentación, no estilos en línea.
export function svg(etiqueta, atributos = {}, ...hijos) {
  const nodo = document.createElementNS(SVG, etiqueta);
  for (const [clave, valor] of Object.entries(atributos)) {
    if (valor != null && valor !== false) nodo.setAttribute(clave, valor);
  }
  nodo.append(...hijos.flat().filter(Boolean));
  return nodo;
}

// Icono de trazo: `trazos` es una lista de atributos `d` sobre una cuadrícula de 24.
export function icono(trazos, lado = 16, clase = '') {
  return svg('svg', {
    viewBox: '0 0 24 24', width: lado, height: lado, 'aria-hidden': 'true', class: `shrink-0 ${clase}`,
    fill: 'none', stroke: 'currentColor', 'stroke-width': 1.9, 'stroke-linecap': 'round', 'stroke-linejoin': 'round',
  }, trazos.map((d) => svg('path', { d })));
}

const EN_LINEA = /(`[^`\n]+`|\*\*[^*\n]+\*\*|\*[^*\s][^*\n]*\*|\[\[[^\]\n]+\]\]|\[[^\]\n]+\]\([^)\n]+\))/;

export function enLinea(texto) {
  const trozos = document.createDocumentFragment();
  texto.split(EN_LINEA).forEach((parte, indice) => {
    if (!parte) return;
    if (indice % 2 === 0) trozos.append(parte);
    else if (parte.startsWith('`')) trozos.append(h('code', {}, parte.slice(1, -1)));
    else if (parte.startsWith('**')) trozos.append(h('strong', {}, parte.slice(2, -2)));
    else if (parte.startsWith('*')) trozos.append(h('em', {}, parte.slice(1, -1)));
    else if (parte.startsWith('[[')) {
      const [destino, alias] = parte.slice(2, -2).split('|');
      trozos.append(alias || destino.split('/').pop());
    } else trozos.append(parte.slice(1, parte.indexOf('](')));
  });
  return trozos;
}

const ITEM = /^(\s*)([-*]|\d+\.)\s+(.*)$/;

// Elementos de primer nivel de una lista de Markdown, con sus líneas de continuación unidas.
// Devuelve null si el texto no es solo una lista.
export function elementosDeLista(texto) {
  const elementos = [];
  for (const linea of texto.split('\n')) {
    if (!linea.trim()) continue;
    const item = linea.match(ITEM);
    if (item && item[1].length === 0) elementos.push(item[3]);
    else if (elementos.length && /^\s+\S/.test(linea)) elementos[elementos.length - 1] += ` ${linea.trim()}`;
    else return null;
  }
  return elementos.length ? elementos : null;
}

function tabla(filas) {
  const celdas = (fila) => fila.trim().replace(/^\||\|$/g, '').split('|').map((celda) => celda.trim());
  const conCabecera = filas.length > 1 && /^[\s|:-]+$/.test(filas[1]);
  const cuerpo = (conCabecera ? filas.slice(2) : filas).map((fila) =>
    h('tr', {}, celdas(fila).map((celda) => h('td', {}, enLinea(celda)))));
  // En una columna estrecha se desplaza la tabla, no la página.
  return h('div', { clase: 'overflow-x-auto' }, h('table', {},
    conCabecera && h('thead', {}, h('tr', {}, celdas(filas[0]).map((celda) => h('th', { scope: 'col' }, enLinea(celda))))),
    h('tbody', {}, cuerpo)));
}

export function markdown(texto, { sinTitulo = false } = {}) {
  const raiz = h('div', { clase: 'texto-md' });
  const lineas = texto.replace(/<!--[\s\S]*?-->/g, '').split('\n');
  let parrafo = [];
  const cerrarParrafo = () => {
    if (parrafo.length) raiz.append(h('p', {}, enLinea(parrafo.join(' '))));
    parrafo = [];
  };

  let i = 0;
  while (i < lineas.length) {
    const linea = lineas[i];

    if (/^\s*```/.test(linea)) {
      cerrarParrafo();
      const codigo = [];
      i += 1;
      while (i < lineas.length && !/^\s*```/.test(lineas[i])) codigo.push(lineas[i++]);
      i += 1;
      raiz.append(h('pre', {}, h('code', {}, codigo.join('\n'))));
      continue;
    }

    const titulo = linea.match(/^(#{1,6})\s+(.*)$/);
    if (titulo) {
      cerrarParrafo();
      i += 1;
      const nivel = titulo[1].length;
      if (sinTitulo && nivel === 1 && !raiz.childNodes.length) continue;
      raiz.append(h(nivel <= 2 ? 'h3' : nivel === 3 ? 'h4' : 'h5', {}, enLinea(titulo[2])));
      continue;
    }

    if (/^\s*\|/.test(linea)) {
      cerrarParrafo();
      const filas = [];
      while (i < lineas.length && /^\s*\|/.test(lineas[i])) filas.push(lineas[i++]);
      raiz.append(tabla(filas));
      continue;
    }

    if (ITEM.test(linea)) {
      cerrarParrafo();
      const nodoLista = h(/^\s*\d/.test(linea) ? 'ol' : 'ul');
      while (i < lineas.length && ITEM.test(lineas[i])) {
        const [, sangria, , inicio] = lineas[i].match(ITEM);
        let contenido = inicio;
        i += 1;
        while (i < lineas.length && /^\s+\S/.test(lineas[i]) && !ITEM.test(lineas[i])) contenido += ` ${lineas[i++].trim()}`;
        const nivel = Math.min(2, Math.floor(sangria.length / 2));
        nodoLista.append(h('li', { clase: nivel ? `nivel-${nivel}` : null }, enLinea(contenido)));
      }
      raiz.append(nodoLista);
      continue;
    }

    if (linea.trim()) parrafo.push(linea.trim());
    else cerrarParrafo();
    i += 1;
  }
  cerrarParrafo();
  return raiz;
}

const TITULO_MINIMO = 12; // «Informe: …» no deja un título que diga algo

// Las tareas son frases largas: su título llega hasta donde empieza el detalle (dos puntos, punto y coma,
// punto o un paréntesis que cierra la frase), sin cortar dentro de código, comillas u otro paréntesis.
// Devuelve [título, detalle].
export function separarTitulo(texto) {
  let codigo = false;
  let negrita = false;
  let hondo = 0;
  let parentesis = 0; // dónde se abrió el último que podría empezar el detalle
  for (let i = 0; i < texto.length; i += 1) {
    const c = texto[i];
    if (c === '`') codigo = !codigo;
    if (codigo || c === '`') continue;
    if (c === '*' && texto[i + 1] === '*') {
      negrita = !negrita;
      i += 1;
      continue;
    }
    const suelto = !hondo && !negrita && i >= TITULO_MINIMO;
    if ('(«['.includes(c)) {
      if (!hondo) parentesis = c === '(' && suelto && texto[i - 1] === ' ' ? i : 0;
      hondo += 1;
    } else if (')»]'.includes(c)) {
      hondo = Math.max(0, hondo - 1);
      if (!hondo && parentesis && /^$|^[,;:.]( |$)/.test(texto.slice(i + 1, i + 3))) return [texto.slice(0, parentesis - 1), texto.slice(parentesis)];
    }
    if (suelto && (/^[:;] \S/.test(texto.slice(i, i + 3)) || /^\. \p{Lu}/u.test(texto.slice(i, i + 4)))) {
      return [texto.slice(0, i), texto.slice(i + 2)];
    }
  }
  return [texto, ''];
}

// El registro de un agente (`agentes._lineas`), en entradas: lo que se le encargó, lo que dijo, las
// herramientas que usó y sus errores. Lo que dice puede ocupar varias líneas: solo la primera lleva hora.
export function entradasDeRegistro(texto, encargos) {
  const lineas = texto.replace(/\n+$/, '').split('\n');
  const conHoras = lineas.some((linea) => /^\[\d\d:\d\d:\d\d\] /.test(linea));
  const entradas = [];
  for (const linea of lineas) {
    const [, hora = '', resto] = linea.match(/^(?:\[(\d\d:\d\d:\d\d)\] )?(.*)$/);
    if (conHoras && !hora && entradas.length) {
      entradas[entradas.length - 1].texto += `\n${linea}`;
      continue;
    }
    const encargo = encargos.find((marca) => resto.startsWith(`${marca} `));
    const herramienta = resto.match(/^▸ ([^:]+): ?(.*)$/);
    if (encargo) entradas.push({ clase: 'encargo', hora, nombre: encargo.replace(/:$/, ''), texto: resto.slice(encargo.length + 1) });
    else if (herramienta) entradas.push({ clase: 'herramienta', hora, nombre: herramienta[1], texto: herramienta[2] });
    else if (resto.startsWith('✗ ')) entradas.push({ clase: 'error', hora, texto: resto.slice(2) });
    else entradas.push({ clase: 'texto', hora, texto: resto });
  }
  return entradas;
}
